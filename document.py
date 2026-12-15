"""Parse source spans and split only recognized English clause patterns."""
from dataclasses import dataclass
import re
from typing import Iterator


@dataclass(frozen=True)
class Source:
    quote: str
    line: int
    headings: tuple[str, ...]


@dataclass(frozen=True)
class Unit:
    text: str
    source: Source
    group: int
    scope: tuple[str, ...] = ()
    prerequisite: str = ""
    starred: bool = False


BULLET = re.compile(r"^(?:[-*+•]|\d+[.)])\s+")
HEADING = re.compile(r"^(#{1,6})\s+(.+)$")
SENTENCE = re.compile(r"(?<!e\.g\.)(?<!i\.e\.)(?<!Mr\.)(?<!Dr\.)(?<=[.!?])\s+")
COORDINATE = re.compile(
    r",?\s+(?:and|but)\s+(?=(?:[\w'-]+ ){1,4}(?:is|are|can|cannot|must|may|will|has|have)\b)", re.I
)
GUARD = re.compile(r"\b(if|unless|when|except|only|provided|excluding|before|after|subject to)\b", re.I)
SHARED = re.compile(r"(.+? (?:can|may|must|will)) (.+?) and ((?:receive|request|cancel|return|pay|exchange) .+)", re.I)
FOLLOWUP = re.compile(
    r"^(?:except\b|unless\b|only\b|however\b|this (?:excludes|applies|requires)|"
    r"exceptions?\b|provided\b|subject to\b)|\b(?:must|requires?|required|excluded|exempt|ineligible|not eligible|not covered)\b", re.I
)


def clauses(sentence: str) -> list[str]:
    """Carry a shared subject and modal into the second action."""
    text = " ".join(sentence.split())
    if GUARD.search(text):
        return [text]
    parts = COORDINATE.split(text)
    if len(parts) > 1:
        return parts
    shared = SHARED.fullmatch(text)
    if shared:
        subject, first, second = shared.groups()
        return [f"{subject} {first}", f"{subject} {second}"]
    return [text]


def parse(text: str) -> list[Unit]:
    """Keep original quotes, one-based lines, paragraph IDs and heading paths."""
    units: list[Unit] = []
    stack: list[tuple[int, str]] = []
    lines = text.splitlines(keepends=True)
    index = 0
    group = 0
    headers: list[str] = []
    while index < len(lines):
        start = index
        line = lines[index].strip()
        index += 1
        if not line:
            group += 1
            headers = []
            continue
        heading = HEADING.match(line)
        if heading or (line.endswith(":") and not BULLET.match(line)):
            depth, title = (len(heading[1]), heading[2]) if heading else (1, line[:-1])
            stack = [(level, name) for level, name in stack if level < depth]
            stack.append((depth, title.strip()))
            headers = []
            group += 1
            continue
        path = tuple(title for _, title in stack)
        if line.count("|") >= 2:
            cells = [cell.strip() for cell in line.strip("|").split("|")]
            if not headers and index < len(lines) and lines[index].count("|") >= 2:
                headers = cells
            elif not headers or len(cells) != len(headers) or not all(cells):
                units.append(Unit(line, Source(line, index, path), group, path))
            elif not all(re.fullmatch(r":?-+:?", c) for c in cells):
                group += 1
                for label, value in zip(headers[1:], cells[1:]):
                    if cells[0] and label and value:
                        units.append(Unit(f"{cells[0]} {label} is {value}", Source(line, index, path), group, path))
            continue
        headers = []
        # Keep wrapped prose together. Never absorb a new list item or section.
        while index < len(lines):
            following = lines[index].strip()
            if (not following or BULLET.match(following) or HEADING.match(following)
                    or following.endswith(":") or "|" in following or line.endswith((".", "!", "?", ";", ".*"))):
                break
            line += lines[index - 1][len(lines[index - 1].rstrip("\r\n")):] + lines[index].rstrip("\r\n")
            index += 1
        for match in re.finditer(r"[^;]+", BULLET.sub("", line)):
            block = match[0]
            offset = 0
            for sentence in SENTENCE.split(block):
                quote = sentence.strip()
                if not quote:
                    continue
                offset = block.index(quote, offset)
                number = start + 1 + line[:match.start() + offset].count("\n")
                offset += len(quote)
                source = Source(quote, number, path)
                parts = clauses(quote.removesuffix("*") if quote.endswith(".*") else quote)
                for position, part in enumerate(parts):
                    shared = position and SHARED.fullmatch(" ".join(quote.split()))
                    units.append(Unit(part, source, group, path, parts[0] if shared else "",
                                      line.startswith("* ")))
    return units


def distant_rules(units: list[Unit], base: Unit) -> Iterator[Unit]:
    """Follow marked footnotes and exception sections with the same subject."""
    subject = re.split(r"\s+(?:is|are|can|includes?|covers?|allows?|provides?)\s+",
                       base.text.casefold(), maxsplit=1)
    for item in units:
        if item.source.line <= base.source.line:
            continue
        if base.source.quote.endswith(".*") and item.scope == base.scope and item.starred:
            yield item
        if (len(subject) != 2 or item.scope[:-1] != base.scope or not item.scope
                or item.scope[-1].casefold() not in {"exceptions", "exclusions", "restrictions"}):
            continue
        if item.text.casefold().startswith(subject[0] + " "):
            yield item


def linked_rules(units: list[Unit], index: int) -> Iterator[Unit]:
    """Only consecutive qualifications in the same paragraph can attach."""
    base = units[index]
    yield from distant_rules(units, base)
    if index and units[index - 1].group == base.group:
        previous = units[index - 1]
        if re.match(r"^(only for|provided|unless|subject to|if you)\b", previous.text, re.I):
            yield previous
    for pos in range(index + 1, len(units)):
        item = units[pos]
        if item.group != base.group or not FOLLOWUP.search(item.text):
            break
        if re.search(r"\b(?:must|required|requires?)\b", item.text, re.I):
            subject = set(re.findall(r"\w+", item.text.lower()))
            context = set(re.findall(r"\w+", base.text.lower()))
            related = {"products", "items", "kits", "packaging", "receipt", "seal", "unused"}
            if context & {"returns", "return", "refunds", "exchange", "exchanges"}:
                context.update(related)
            if not (subject & context - {"the", "is", "be", "are", "must", "a", "in", "for"}):
                break
        yield item


ACTION = re.compile(
    r"(.+? (?:can|must|may) (?:return|exchange) )"
    r"(?:(unopened|unused|sealed|defective) )?([\w-]+)"
    r"(?: (within .+?))?\.?", re.I
)


def facets(text: str) -> list[str]:
    """Expose the action, product restriction and deadline of simple returns."""
    match = ACTION.fullmatch(text)
    if not match or GUARD.search(text) or not (match[2] or match[4]):
        return [text]
    parts = [match[1] + match[3]]
    if match[2]:
        parts.append(match[2] + " " + match[3])
    if match[4]:
        parts.append(match[4])
    return parts
