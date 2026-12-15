# Grounded or not

A small policy-grounding checker for customer support answers. It gives each answer sentence or list item a verdict and shows the matching policy text when it finds one.

## Run it

From the repository root with Python 3.10 or newer, run the three fictional examples. The project uses only the standard library.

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
| Mixed | A tool library offers seven-day renewals. The answer repeats the duration and adds a limit of three renewals. | Supported, unsupported |

## Run the tests

```sh
python -m unittest -v
```

One test checks all three examples, including their evidence. The other checks that changing a number, reversing a negation, or dropping a condition loses support.

## How matching works

The checker splits the policy and answer at paragraph, list-item, and sentence boundaries. It compares whole units after folding letter case, collapsing whitespace, and removing a final period. For each `supported` claim, it returns the first matching policy unit as `evidence`. An `unsupported` claim has `null` evidence and may still be true or follow from the policy.

Whole-unit matching keeps a condition attached when it appears in the same sentence. A condition in a separate sentence or heading can still be missed. The sentence splitter can misread abbreviations, and a sentence with several assertions gets one verdict.

I would add a small set of paraphrase rules tested on supported and unsupported pairs. For example, a rule could recognize “one week” and “7 days” as equivalent while preserving the action and any conditions in the sentence.
