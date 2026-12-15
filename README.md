# Grounded or not

A small policy-grounding checker for customer support answers. It gives each answer sentence or list item a verdict and quotes the policy text behind supported claims and detected contradictions.

## Run it

From the repository root with Python 3.10 or newer, run the fictional examples. The project uses only the standard library.

```sh
python checker.py
```

To check your own two UTF-8 text files, pass the policy first and the answer second.

```sh
python checker.py policy.txt answer.txt
```

The CLI prints JSON. A custom check returns an array of verdicts in answer order. The demo groups the arrays by example name. In Python, call `checker.check(reference, answer)` with two strings to get a list of `Verdict` objects.

| Example | Policy and answer | Expected verdicts |
| --- | --- | --- |
| Supported | A bike-share policy allows one freeze per billing cycle. The answer repeats that rule. | Supported |
| Unsupported | A pottery studio holds unclaimed orders for 14 days. The answer promises free shipping. | Unsupported |
| Mixed | A tool library offers renewals for 7 days. The answer says one week and adds a limit of three renewals. | Supported, unsupported |
| Contradicted | Unopened kits have a 14-day exchange window. The answer says three weeks for the same kits. | Contradicted |

## Run the tests

```sh
python -m unittest -v
```

The tests check every example and its evidence. They also cover changed numbers, negation, dropped conditions, and the distinction between days and business days.

## How matching works

The checker splits the policy and answer at paragraph, list-item, and sentence boundaries. It folds letter case, collapses whitespace, and removes a final period before comparing whole units. It converts whole days and weeks after common cues such as `for`, `within`, and `is` to a common form. The surrounding words stay in the comparison, including limits and conditions.

- `supported` means a policy unit matches after normalization. The checker returns the first matching unit as evidence.
- `contradicted` means the policy gives a different fixed duration for the same period, duration, or window, with the same wording and conditions. The checker returns the policy unit with the competing value.
- `unsupported` means neither rule found evidence. It returns `null`. The claim may still be true or follow from the policy.

## Limitations

The checker can miss paraphrases such as “submit your request through the portal” and “request it online.” A sentence with several assertions gets one verdict. The splitter can misread abbreviations, and a condition in a separate sentence or heading can be missed. If the policy contains conflicting passages, a matching passage takes precedence.

My next change would be to keep each policy heading with its rules. That would help distinguish the same sentence under “Premium members” and “All members.”
