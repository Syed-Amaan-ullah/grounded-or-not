"""Check whether a policy contains each sentence or list item in an answer."""

import argparse
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import re
from typing import Iterator, Literal

from examples import EXAMPLES


BLOCK_BREAK = re.compile(r"\n[^\S\n]*\n|^[ \t]*(?:[-*+•]|\d+[.)])[ \t]+", re.MULTILINE)
SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class Verdict:
    claim: str
    verdict: Literal["supported", "unsupported"]
    evidence: str | None


def claims(text: str) -> Iterator[str]:
    for block in BLOCK_BREAK.split("\n".join(text.splitlines())):
        for sentence in SENTENCE_BREAK.split(block):
            sentence = " ".join(sentence.split())
            if sentence:
                yield sentence


def match_key(claim: str) -> str:
    return claim.removesuffix(".").casefold()


def check(reference: str, answer: str) -> list[Verdict]:
    evidence_by_key: dict[str, str] = {}
    for passage in claims(reference):
        evidence_by_key.setdefault(match_key(passage), passage)

    results = []
    for claim in claims(answer):
        evidence = evidence_by_key.get(match_key(claim))
        verdict = "supported" if evidence is not None else "unsupported"
        results.append(Verdict(claim, verdict, evidence))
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
