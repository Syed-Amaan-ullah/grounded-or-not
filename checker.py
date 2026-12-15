"""Check each answer sentence or list item against a reference policy."""

import argparse
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import re
from typing import Iterator, Literal

from examples import EXAMPLES


BLOCK_BREAK = re.compile(r"\n[^\S\n]*\n|^[ \t]*(?:[-*+•]|\d+[.)])[ \t]+", re.MULTILINE)
SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+")
NUMBERS = "zero one two three four five six seven eight nine ten eleven twelve".split()
NUMBER_WORDS = {word: number for number, word in enumerate(NUMBERS)}
NUMBER_WORDS["a"] = 1
DURATION = re.compile(
    r"(?P<prefix>^|\b(?:after|before|by|every|for|in|is|of|within|lasts|exactly|at most|no more than|up to) )"
    rf"(?P<number>[0-9]{{1,9}}|{'|'.join(NUMBER_WORDS)}) (?P<unit>days?|weeks?)\b(?!-)"
)
FIXED_DURATION = re.compile(
    r"(?P<statement>the (?:[\w-]+ )*(?:period|duration|window) (?:is|lasts)(?: exactly)?) "
    r"(?:0|[1-9][0-9]{0,8}) days?(?P<condition> (?:for|if|when) [^.!?]+)?"
)


@dataclass(frozen=True)
class Verdict:
    claim: str
    verdict: Literal["supported", "contradicted", "unsupported"]
    evidence: str | None


def claims(text: str) -> Iterator[str]:
    for block in BLOCK_BREAK.split("\n".join(text.splitlines())):
        for sentence in SENTENCE_BREAK.split(block):
            sentence = " ".join(sentence.split())
            if sentence:
                yield sentence


def duration_in_days(match: re.Match[str]) -> str:
    number = match["number"]
    days = int(number) if number.isdecimal() else NUMBER_WORDS[number]
    if match["unit"].startswith("week"):
        days *= 7
    unit = "day" if days == 1 else "days"
    return f"{match['prefix']}{days} {unit}"


def match_key(claim: str) -> str:
    return DURATION.sub(duration_in_days, claim.removesuffix(".").casefold())


def fixed_duration_key(claim_key: str) -> tuple[str, str] | None:
    match = FIXED_DURATION.fullmatch(claim_key)
    if match is None:
        return None
    return match["statement"], match["condition"] or ""


def check(reference: str, answer: str) -> list[Verdict]:
    evidence_by_key: dict[str, str] = {}
    evidence_by_fixed_duration: dict[tuple[str, str], str] = {}
    for passage in claims(reference):
        key = match_key(passage)
        evidence_by_key.setdefault(key, passage)
        duration_key = fixed_duration_key(key)
        if duration_key is not None:
            evidence_by_fixed_duration.setdefault(duration_key, passage)

    results = []
    for claim in claims(answer):
        key = match_key(claim)
        if key in evidence_by_key:
            results.append(Verdict(claim, "supported", evidence_by_key[key]))
            continue

        duration_key = fixed_duration_key(key)
        if duration_key is not None and duration_key in evidence_by_fixed_duration:
            results.append(Verdict(claim, "contradicted", evidence_by_fixed_duration[duration_key]))
        else:
            results.append(Verdict(claim, "unsupported", None))
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path, nargs="?", help="UTF-8 policy text file")
    parser.add_argument("answer", type=Path, nargs="?", help="UTF-8 answer text file")
    args = parser.parse_args()

    if args.reference is None:
        output = {
            name: [asdict(result) for result in check(reference, answer)]
            for name, (reference, answer) in EXAMPLES.items()
        }
    else:
        if args.answer is None:
            parser.error("provide both the reference and answer files")
        try:
            reference = args.reference.read_text(encoding="utf-8-sig")
            answer = args.answer.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError) as exc:
            parser.error(str(exc))
        output = [asdict(result) for result in check(reference, answer)]
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
