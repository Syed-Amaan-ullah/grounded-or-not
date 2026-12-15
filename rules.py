"""Conservative comparisons. Retrieval terms never determine support."""
import re
from dataclasses import dataclass
from datetime import date

from document import Unit

WORDS = "zero one two three four five six seven eight nine ten eleven twelve".split()
NUMBERS = {word: number for number, word in enumerate(WORDS)}
NUMBERS["a"] = 1
DURATION = re.compile(
    r"(?P<prefix>^|\b(?:after|before|by|every|for|in|is|of|within|lasts|take|takes|exactly|"
    r"at most|at least|more than|less than|up to) )"
    rf"(?P<number>[0-9]{{1,9}}|{'|'.join(NUMBERS)}) (?P<unit>hours?|days?|weeks?)\b(?!-)"
)
VALUE = re.compile(
    r"(?<![\w.,])(?:\d{4}-\d\d-\d\d|[$£€₹]?\d+(?:,\d{3})*(?:\.\d+)?%?)(?!\w)"
)
CONDITION = re.compile(
    r"\s+(?=(?:only|if|unless|except|excluding|when|provided|subject to|before|after|"
    r"within|for (?:unopened|opened|sealed|unused|defective|premium|standard))\b)"
)
ADJECTIVE = re.compile(r"\b(?:unopened|unused|sealed|defective|premium|standard|all) (?=\w)")
OPPOSITES = (
    ("can", "cannot"), ("required", "optional"), ("allowed", "prohibited"),
    ("eligible", "ineligible"), ("before", "after"), ("within", "after"),
    ("more than", "less than"), ("at least", "less than"), ("at most", "more than"),
    ("must", "must not"), ("may", "may not"), ("will", "will not"),
    ("is", "is not"), ("are", "are not"), ("do", "do not"), ("does", "does not"),
)
CLOCK = re.compile(r"\b\d+ (?:(?:business|working|calendar) )?(?:days?|hours?|weeks?|months?|years?)\b")
BOUND = re.compile(r"\b(?:at least|at most|up to|more than|less than|within|before|after|under|over|from|between)\b")
STOP = set("a the of and or for are is can cannot be in to within after on by it if has must may".split())


def duration(match: re.Match[str]) -> str:
    raw = match["number"]
    count = int(raw) if raw.isdecimal() else NUMBERS[raw]
    unit = match["unit"].rstrip("s")
    hours = count * {"week": 168, "day": 24, "hour": 1}[unit]
    return f"{match['prefix']}{hours} hours"


def amount(match: re.Match[str]) -> str:
    """Strip English thousands separators and trailing fractional zeros in money."""
    value = match[0]
    if value[0] not in "$£€₹":
        return value
    value = value.replace(",", "")
    return value.rstrip("0").rstrip(".") if "." in value else value


MONTHS = "january february march april may june july august september october november december".split()
MONTH = "|".join(MONTHS)
WRITTEN_DATE = re.compile(
    rf"\b(?:(\d{{1,2}}) ({MONTH})|({MONTH}) (\d{{1,2}}),?) (\d{{4}})\b"
)


def iso_date(match: re.Match[str]) -> str:
    """Validate English dates without depending on the machine locale."""
    day, month, month_first, day_second, year = match.groups()
    try:
        return date(int(year), MONTHS.index(month or month_first) + 1, int(day or day_second)).isoformat()
    except ValueError:
        return match[0]


def key(text: str) -> str:
    """Preserve comparators, decimal points, currencies and business-day labels."""
    text = " ".join(text.split()).removesuffix(".").casefold().replace("’", "'")
    text = re.sub(r"\b(?:can't|can not)\b", "cannot", text)
    text = re.sub(r"\b(is|are|do|does|must)n't\b", r"\1 not", text)
    text = WRITTEN_DATE.sub(iso_date, text)
    text = re.sub(r"\b(?:are|is) permitted to\b", "can", text)
    text = re.sub(r"\bneeds? to\b", "must", text)
    text = re.sub(r"\bmust show (?=(?:(?:a|an|their|your) )?(?:photo )?id\b)", "must present ", text)
    text = re.sub(r"\bbe (\d+) years old or older\b", r"be at least \1 years old", text)
    return VALUE.sub(amount, DURATION.sub(duration, text))


def terms(text: str) -> set[str]:
    return set(re.findall(r"[^\W\d_]+", text.casefold())) - STOP


def candidates(units: list[Unit], claim: str) -> list[int]:
    """Rank by shared terms, preserving document order for ties."""
    wanted = terms(claim)
    scores = {}
    for index, unit in enumerate(units):
        overlap = wanted & terms(unit.text)
        if overlap or key(unit.text) == key(claim) or not wanted:
            scores[index] = len(overlap)
    return sorted(scores, key=scores.__getitem__, reverse=True)


def scoped(unit: Unit, answer: Unit) -> tuple[str, bool]:
    """Require explicit audience labels, or an identical heading path."""
    text = key(answer.text)
    path = tuple(map(key, unit.scope))
    if not path:
        return text, not answer.scope
    if answer.scope:
        return text, path == tuple(map(key, answer.scope))
    for title in reversed(path):
        prefix = f"for {title}, "
        if text.startswith(prefix):
            text = text[len(prefix):]
    topical = {"membership", "policy", "policies", "returns", "shipping", "refunds",
               "fees", "exchanges", "delivery", "definitions", "rules"}
    for title in path:
        if title not in topical and not re.search(rf"(?<!\w){re.escape(title)}(?!\w)", key(answer.text)):
            return text, False
    return text, True


def opposite(left: str, right: str) -> bool:
    """Require identical surrounding words for a polarity change."""
    for first, second in OPPOSITES:
        for positive, negative in ((left, right), (right, left)):
            for match in re.finditer(rf"\b{first}\b", positive):
                if positive[:match.start()] + second + positive[match.end():] == negative:
                    return True
    return False


def core(text: str) -> str:
    base = CONDITION.split(text, maxsplit=1)[0]
    return ADJECTIVE.sub("", base)


@dataclass(frozen=True)
class Comparison:
    kind: str
    reason: str


def compare(left: str, right: str) -> Comparison | None:
    """Compare normalized policy and claim, without borrowing adjacent facts."""
    if left == right:
        return Comparison("match", "The complete wording matches after normalization.")
    if opposite(left, right):
        return Comparison("opposite", "The policy reverses the claim's polarity or comparison.")
    restriction = re.fullmatch(r"(\w+) are available only for (?:defective|unopened|unused) (\w+)", left)
    if restriction and right == f"all {restriction[2]} are eligible for {restriction[1]}":
        return Comparison("opposite", "The policy explicitly limits eligibility to a subset.")
    if CLOCK.sub("#", left) == CLOCK.sub("#", right) and CLOCK.search(left) and CLOCK.search(right):
        if VALUE.sub("#", left) != VALUE.sub("#", right):
            return Comparison("difference", "The policy and claim use different time units or calendars.")
    if core(left) != core(right) and opposite(core(left), core(right)):
        return Comparison("partial", "A qualified exception reverses the general rule.")
    if VALUE.sub("#", left) == VALUE.sub("#", right) and VALUE.search(left) and VALUE.search(right):
        if (BOUND.search(left) or len(VALUE.findall(left)) != 1
                or re.search(r"\b(?:if|unless|when|provided)\b", left)):
            return Comparison("difference", "A bound or conditional value differs. Compatibility is uncertain.")
        if re.search(r"\b(?:is|are|lasts|contains|costs|takes|take|equals|cost|expires on|includes)\b", left):
            return Comparison("value", f"Different stated values in the same rule ({left} vs {right}).")
        return Comparison("difference", "The quantities differ.")
    if core(left) == core(right) and core(left):
        return Comparison("partial", "The underlying action matches, but its restrictions differ.")
    return None
