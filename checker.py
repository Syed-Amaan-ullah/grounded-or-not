"""Check each answer claim against a reference policy."""
import argparse
from dataclasses import asdict, dataclass
import json
from pathlib import Path
from typing import Iterator, Literal

from document import Source, parse
from engine import Report, evaluate
from examples import EXAMPLES
from rules import key as match_key


@dataclass(frozen=True)
class Verdict:
    """Compact compatibility result. Use evaluate for the full evidence trail."""
    claim: str
    verdict: Literal["supported", "contradicted", "unsupported"]
    evidence: str | None


def claims(text: str) -> Iterator[str]:
    for unit in parse(text):
        yield unit.text


def check(reference: str, answer: str) -> list[Verdict]:
    """Preserve the three original labels and fixed-duration contradiction rule."""
    results = []
    for result in evaluate(reference, answer).results:
        quote = result.evidence[0].quote if result.evidence else None
        if result.verdict == "SUPPORTED":
            results.append(Verdict(result.claim, "supported", quote))
        elif result.verdict == "CONTRADICTED" and any(
            word in match_key(result.claim) for word in (" period ", " duration ", " window ")
        ):
            results.append(Verdict(result.claim, "contradicted", quote))
        else:
            results.append(Verdict(result.claim, "unsupported", None))
    return results


def citation(source: Source) -> str:
    return " / ".join((*source.headings, f"line {source.line}")) + f" - {source.quote}"


def render(report: Report, verbose: bool) -> str:
    lines = []
    for number, result in enumerate(report.results, 1):
        lines.append(f"{number}. {result.verdict} ({result.confidence})  {result.claim}")
        lines.append(f"   {result.explanation}")
        lines.extend("   " + citation(source) for source in result.evidence)
        if verbose:
            lines.append(f"   Original answer passage - {result.original}")
            if result.depends_on:
                lines.append(f"   Depends on claim {result.depends_on[0]}")
            for portion in result.unsupported_portions:
                lines.append(f"   Unsupported or omitted - {portion}")
            for portion in result.contradicting_portions:
                lines.append(f"   Conflicting rule - {portion}")
    lines.extend("Possible omission - " + citation(source) for source in report.omissions)
    return "\n".join(lines)


def read_input(path: Path) -> str:
    text = path.read_text(encoding="utf-8-sig")
    if not text.strip() or "\0" in text or not parse(text):
        raise ValueError(f"{path} must contain readable policy or answer statements")
    return text


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path, nargs="?", help="UTF-8 policy text file")
    parser.add_argument("answer", type=Path, nargs="?", help="UTF-8 answer text file")
    parser.add_argument("--format", choices=("json", "text"), default="json")
    parser.add_argument("--verbose", action="store_true", help="show details in text mode")
    parser.add_argument("--check-omissions", action="store_true", help="list linked requirements")
    parser.add_argument("--strict", action="store_true", help="exit 1 for any unresolved claim")
    args = parser.parse_args()
    pairs = EXAMPLES
    if args.reference:
        if not args.answer:
            parser.error("provide both the reference and answer files")
        try:
            pairs = {"input": (read_input(args.reference), read_input(args.answer))}
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
    reports = {name: evaluate(*pair, check_omissions=args.check_omissions)
               for name, pair in pairs.items()}
    if args.format == "text":
        for name, report in reports.items():
            if not args.reference:
                print(f"\n{name.upper()}")
            print(render(report, args.verbose))
    else:
        output = {name: asdict(report) if args.check_omissions else asdict(report)["results"]
                  for name, report in reports.items()}
        print(json.dumps(output["input"] if args.reference else output, indent=2))
    failed = any(r.verdict != "SUPPORTED" for report in reports.values() for r in report.results)
    return int(args.strict and failed)


if __name__ == "__main__":
    raise SystemExit(main())
