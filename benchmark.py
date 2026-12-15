"""Measure false and missed support on reproducible policy-answer pairs."""
import argparse
from dataclasses import asdict, dataclass
import json
from pathlib import Path
from typing import Iterable

from dataset import Pair, pairs
from engine import evaluate


@dataclass
class Counts:
    pairs: int = 0
    false_support: int = 0
    missed_support: int = 0

    def summary(self) -> dict[str, int | float]:
        return {**asdict(self), "false_support_rate": self.false_support / self.pairs,
                "missed_support_rate": self.missed_support / self.pairs}


def score(dataset: Iterable[Pair]) -> dict:
    """An answer passes only when all its claims have supported verdicts."""
    total = Counts()
    groups: dict[str, Counts] = {}
    errors = []
    seen = set()
    for pair in dataset:
        group = groups.setdefault(pair.group, Counts())
        group.pairs += 1
        total.pairs += 1
        for expected, answer in [(True, pair.supported), (False, pair.unsafe)]:
            identity = (pair.policy, answer)
            if identity in seen or not all(field.strip() for field in (*identity, pair.group)):
                raise ValueError(f"Duplicate or empty example in {pair.group}")
            seen.add(identity)
            results = evaluate(pair.policy, answer).results
            if not results:
                raise ValueError(f"No claims extracted in {pair.group}")
            accepted = all(result.verdict == "SUPPORTED" for result in results)
            if accepted == expected:
                continue
            for counter in (group, total):
                if accepted:
                    counter.false_support += 1
                else:
                    counter.missed_support += 1
            errors.append({"case": f"{pair.group}-{group.pairs}", "expected_support": expected,
                           "policy": pair.policy, "answer": answer,
                           "results": [asdict(result) for result in results]})
    if not total.pairs:
        raise ValueError("Empty benchmark")
    return {"overall": total.summary(), "groups": {k: v.summary() for k, v in groups.items()},
            "errors": errors}


def load_pairs(path: Path) -> Iterable[Pair]:
    """Validate line records before they reach the evaluator."""
    fields = {"group", "policy", "supported", "unsafe"}
    with path.open(encoding="utf-8-sig") as stream:
        for number, line in enumerate(stream, 1):
            try:
                data = json.loads(line)
            except ValueError as exc:
                raise ValueError(f"{path} line {number} has invalid JSON") from exc
            if (not isinstance(data, dict) or set(data) != fields
                    or not all(isinstance(value, str) and value.strip() for value in data.values())):
                raise ValueError(f"{path} line {number} requires four nonempty string fields")
            yield Pair(**data)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, help="score an external UTF-8 JSON Lines file")
    parser.add_argument("--json", action="store_true", help="include full error traces")
    parser.add_argument("--gate", action="store_true", help="fail on any incorrect answer decision")
    parser.add_argument("--export", action="store_true", help="print the labeled pairs as JSON Lines")
    args = parser.parse_args()
    if args.export:
        if args.json or args.gate or args.dataset:
            parser.error("--export runs without scoring")
        for pair in pairs():
            print(json.dumps(asdict(pair)))
        return 0
    try:
        report = score(load_pairs(args.dataset) if args.dataset else pairs())
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print("Category          Pairs    False support    Missed support")
        for name, row in {**report["groups"], "overall": report["overall"]}.items():
            print(f"{name:17} {row['pairs']:5}    {row['false_support']:3} "
                  f"({row['false_support_rate']:6.2%})    {row['missed_support']:3} "
                  f"({row['missed_support_rate']:6.2%})")
    return int(args.gate and bool(report["errors"]))


if __name__ == "__main__":
    raise SystemExit(main())
