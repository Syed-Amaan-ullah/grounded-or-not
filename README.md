# Grounded or Not

A deterministic Python checker for customer support answers. It compares claims with a policy, quotes the passages a reviewer should inspect, and highlights lost qualifications. A correct number can still produce a misleading answer when the assistant drops who qualifies.

## Run locally

Install Python 3.10 or later. The checker uses the standard library and works offline.

```sh
git clone https://github.com/Syed-Amaan-ullah/grounded-or-not.git
cd grounded-or-not
python checker.py
```

The default command prints JSON for the original four examples covering a membership freeze, an invented shipping promise, a partially grounded loan answer and a conflicting exchange window.

## Try a policy

Save this as `policy.txt` in UTF-8.

```text
## Returns
Unopened kits can be exchanged within 14 days.
```

Save this as `answer.txt`.

```text
Kits can be exchanged within 14 days.
```

Run `python checker.py policy.txt answer.txt --format text --verbose`.

```text
1. PARTIALLY_SUPPORTED (medium)  Kits can be exchanged within 14 days.
   The action matches, but the policy and answer use different conditions.
   Returns / line 2 - Unopened kits can be exchanged within 14 days.
   Original answer passage - Kits can be exchanged within 14 days.
   Unsupported or omitted - Unopened
```

The answer preserves the deadline and drops the restriction on opened kits. The checker highlights the missing word. A reviewer can use the quote to correct the answer.

## CLI and Python API

```sh
python checker.py policy.txt answer.txt
python checker.py policy.txt answer.txt --format json --check-omissions
python checker.py policy.txt answer.txt --format text --verbose --strict
```

- JSON returns an ordered array. The demo groups arrays by example. Each record includes the extracted claim, original passage, verdict, confidence, explanation, evidence, unsupported and contradicting portions, and dependencies. Evidence includes a verbatim quote, one-based starting line and heading path. An empty evidence array means no candidate was found.
- Text mode shows findings and citations. `--verbose` adds original wording, dependencies and changed spans. JSON always includes these details.
- `--check-omissions` adds a separate list of possible omissions. In JSON each array becomes an object with `results` and `omissions`.
- Exit 0 means evaluation completed. With `--strict`, any verdict other than `SUPPORTED` yields exit 1. Exit 2 signals a usage or input error, including missing, blank, NUL-containing or invalid UTF-8 files.

```python
from checker import evaluate

report = evaluate(
    "Returns are allowed within 30 days. Products must be unused. Original packaging is required.",
    "Returns are allowed within 30 days.",
    check_omissions=True,
)
print(report.results[0].verdict)  # PARTIALLY_SUPPORTED
print([source.quote for source in report.omissions])
# ['Products must be unused.', 'Original packaging is required.']
```

A linked condition affects support even when the optional omission list is off. Omission detection follows local requirements and exceptions around matched statements. A missing fact alone does not establish a contradiction.

The original `check(reference, answer)` function keeps its compact lowercase labels and first quote. It maps unresolved results and most new contradiction types to `unsupported`. Use `evaluate` for the five verdicts and full evidence. CLI verdicts now use uppercase labels and evidence arrays.

## Reading a decision

| Verdict | Interpretation |
| --- | --- |
| SUPPORTED | An applicable statement matches after conservative normalization, or a component matches under the quoted conditions. |
| PARTIALLY_SUPPORTED | The action matches and a qualifier differs or is missing. |
| UNSUPPORTED | The rules found no sufficient match. Any quoted lexical leads are for review only. |
| CONTRADICTED | A recognized reversal or incompatible fixed value occurs in matching context. |
| INSUFFICIENT_CONTEXT | Scope, a prerequisite, a bound, a referent or competing policy passages prevent a reliable choice. |

Confidence describes the strength of a rule match. High denotes a direct match or recognized contradiction, medium a partial match and low an unresolved result. These labels have no calibrated probability interpretation. Read related components together using the one-based positions in `depends_on`.

## How it works

1. **Parse** — `document.py` tracks Markdown heading ancestry, colon headings, paragraphs, bullets, numbered lists and simple pipe tables. A table uses the first column as the subject and later headers as attributes. The original row supplies the quote.
2. **Extract** — Sentence boundaries, semicolons and selected conjunctions identify claims. Simple return and exchange patterns expose the action, product condition and deadline. Guarded clauses stay together to avoid losing restrictions.
3. **Retrieve** — `rules.py` ranks candidates by shared terms. An ordered, normalized comparison and a scope check decide whether evidence applies. Swapping the payer and recipient preserves the words but fails the comparison.
4. **Compare** — Whole weeks, days and hours in recognized phrases use fixed elapsed hours. Business and working days retain their labels. Months and years retain their units. The checker never assumes a year has 365 days. It compares selected negations, inequalities, eligibility patterns, monetary amounts, percentages, ISO dates and quantities. A changed upper bound can be compatible with an existing promise, so it can trigger review.
5. **Decide** — `engine.py` collects matching rules, checks nearby requirements and surfaces recognized conflicts even when one passage matches exactly. Audience and geographic labels require explicit context. Common topic headings such as Returns are descriptive. `checker.py` handles files, output and exit codes.

## Testing

```sh
python -m unittest -v
```

`test_checker.py` preserves the original examples and compatibility checks. `test_engine.py` exercises the detailed API and starts real CLI subprocesses with temporary files. Adversarial cases include mixed calendars, changed roles, opposing rules, parent geography, dropped restrictions, unrelated adjacent requirements and conflicting values where the answer gives a third value.

## Limitations

- These English patterns can miss synonyms, indirect contradictions, definitions referenced elsewhere, complex dates, tables with merged cells and long-distance exceptions. Unrecognized paraphrases can produce false negatives.
- Nearby sentences can be linked incorrectly. A missing heading, an unfamiliar audience label or an exception in a separate paragraph can cause false positives or unwarranted uncertainty. Matching words in quoted hypotheticals may be mistaken for an active rule.
- The splitter handles selected compound actions. Other sentences may stay together. Verify component findings against their parent quote before using them independently.
- Fixed elapsed hours cannot capture daylight-saving transitions or local business calendars. Monetary formatting assumes English separators. The checker does not compute exchange rates, resolve competing policy versions or prove all logical implications.

## What I would improve next

Build a labeled set of near-identical policy and answer pairs, changing just one condition at a time. Measure false support separately from missed support and review disagreements by rule. A semantic retriever could surface paraphrases for human review where lexical retrieval misses them. The evidence and scope checks would still need independent evaluation.
