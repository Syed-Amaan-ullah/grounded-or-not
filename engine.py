"""Evaluate groundedness with auditable, deterministic evidence."""
from dataclasses import dataclass
from difflib import SequenceMatcher
import re
from typing import Literal

from document import Source, Unit, facets, linked_rules, parse
from rules import Comparison, candidates, compare, key, scoped

Status = Literal["SUPPORTED", "PARTIALLY_SUPPORTED", "UNSUPPORTED",
                 "CONTRADICTED", "INSUFFICIENT_CONTEXT"]


@dataclass(frozen=True)
class Result:
    claim: str
    original: str
    verdict: Status
    confidence: str
    evidence: list[Source]
    explanation: str
    unsupported_portions: list[str]
    contradicting_portions: list[str]
    depends_on: list[int]


@dataclass(frozen=True)
class Report:
    results: list[Result]
    omissions: list[Source]


@dataclass(frozen=True)
class Hit:
    index: int
    comparison: Comparison
    applicable: bool


def retrieve(policy: list[Unit], answer: Unit) -> tuple[list[Hit], list[Source]]:
    """Retain structural matches separately from lexical leads."""
    hits = []
    leads = []
    for index in candidates(policy, answer.text):
        rule = policy[index]
        claim, applicable = scoped(rule, answer)
        if rule.prerequisite and key(rule.prerequisite) != key(answer.prerequisite):
            applicable = False
        comparison = compare(key(rule.text), claim)
        if comparison:
            hits.append(Hit(index, comparison, applicable))
        elif rule.source not in leads:
            leads.append(rule.source)
    return hits, leads


def decide(hits: list[Hit], policy: list[Unit], missing: list[Unit]) -> tuple[Status, str]:
    if not policy:
        return "INSUFFICIENT_CONTEXT", "No policy statements were available."
    if not hits:
        return "UNSUPPORTED", "No complete policy rule establishes the claim."
    applicable = [hit for hit in hits if hit.applicable]
    if not applicable:
        return "INSUFFICIENT_CONTEXT", "The applicable section or prerequisite is missing from the answer."
    kinds = {hit.comparison.kind for hit in applicable}
    values = {key(policy[hit.index].text) for hit in applicable if hit.comparison.kind == "value"}
    if len(values) > 1:
        return "INSUFFICIENT_CONTEXT", "Conflicting fixed values in the policy require review."
    if "match" in kinds and kinds.intersection({"opposite", "value", "difference"}):
        return "INSUFFICIENT_CONTEXT", "Conflicting policy evidence requires review."
    if "match" in kinds:
        if missing:
            return "PARTIALLY_SUPPORTED", "The answer leaves out a linked qualification."
        if "partial" in kinds:
            return "INSUFFICIENT_CONTEXT", "Related policy rules have different qualifications."
        return "SUPPORTED", "The complete statement matches, including recognized units and scope."
    for kind in ("opposite", "value"):
        if kind in kinds:
            reason = next(h.comparison.reason for h in applicable if h.comparison.kind == kind)
            return "CONTRADICTED", reason
    if "partial" in kinds:
        return "PARTIALLY_SUPPORTED", "The action matches, but the policy and answer use different conditions."
    return "INSUFFICIENT_CONTEXT", applicable[0].comparison.reason


def differences(policy: str, answer: str) -> list[str]:
    """Quote only changed or omitted spans, keeping their original spelling."""
    left, right = policy.removesuffix(".").split(), answer.removesuffix(".").split()
    alignment = SequenceMatcher(None, list(map(str.casefold, left)), list(map(str.casefold, right)),
                                autojunk=False)
    portions = []
    for operation, start, end, other_start, other_end in alignment.get_opcodes():
        if operation != "equal":
            words = right[other_start:other_end] or left[start:end]
            portions.append(" ".join(words))
    return portions


def evaluate(reference: str, answer: str, *, check_omissions: bool = False) -> Report:
    """Return ordered findings. Dependency IDs are one-based result positions."""
    policy = parse(reference)
    answers = parse(answer)
    results: list[Result] = []
    omissions: list[Source] = []
    anchors: dict[Source, int] = {}
    for unit in answers:
        hits, leads = retrieve(policy, unit)
        sources = [policy[h.index].source for h in hits]
        missing = []
        unresolved_note = False
        for hit in hits:
            if not hit.applicable or hit.comparison.kind != "match":
                continue
            rule = policy[hit.index]
            linked = list(linked_rules(policy, hit.index))
            if rule.source.quote.endswith(".*") and not any(item.starred for item in linked):
                unresolved_note = True
            for condition in linked:
                sources.append(condition.source)
                if not any(scoped(condition, item) == (key(condition.text), True) for item in answers):
                    missing.append(condition)
                    if check_omissions and condition.source not in omissions:
                        omissions.append(condition.source)
        status, reason = decide(hits, policy, missing)
        if unresolved_note:
            status, reason = "INSUFFICIENT_CONTEXT", "The policy references a missing footnote."
        if unit.text.endswith("?"):
            status, reason = "INSUFFICIENT_CONTEXT", "A question does not establish a factual assertion."
        if re.match(r"^(?:it|they|this|that|these|those)\b", unit.text, re.I) and len(answers) == 1:
            status, reason = "INSUFFICIENT_CONTEXT", "The subject has no clear referent."
        if not hits and leads:
            reason += " The quoted passages share terms only."
        evidence = list(dict.fromkeys(sources)) or leads
        unsupported = [item.text for item in missing]
        if status == "PARTIALLY_SUPPORTED" and not unsupported:
            for hit in hits:
                if hit.applicable and hit.comparison.kind == "partial":
                    unsupported.extend(differences(policy[hit.index].text, unit.text))
        if status in {"UNSUPPORTED", "PARTIALLY_SUPPORTED", "INSUFFICIENT_CONTEXT"} and not unsupported:
            unsupported = [unit.text]
        conflicts = [policy[h.index].text for h in hits if h.applicable and
                     h.comparison.kind in {"value", "opposite"}]
        confidence = {"SUPPORTED": "high", "CONTRADICTED": "high",
                      "PARTIALLY_SUPPORTED": "medium"}.get(status, "low")
        anchor = len(results) + 1
        anchors.setdefault(unit.source, anchor)
        dependencies = [anchors[unit.source]] if unit.prerequisite else []
        parts = facets(unit.text)
        # Split the finding only when one comparable rule binds all qualifiers.
        if len(parts) > 1 and len(hits) == 1 and hits[0].applicable and not missing:
            policy_parts = facets(policy[hits[0].index].text)
            if len(parts) == len(policy_parts) and all(
                key(a) == key(b) for a, b in zip(parts[:-1], policy_parts[:-1])
            ) and all(tail.lower().startswith("within ") for tail in (parts[-1], policy_parts[-1])):
                for index, part in enumerate(parts[:-1]):
                    results.append(Result(part, unit.source.quote, "SUPPORTED", "high", evidence,
                                          "This component matches under the quoted rule's conditions.",
                                          [], [], [anchor] if index else []))
                parts = parts[-1:]
        for part in parts:
            results.append(Result(part, unit.source.quote, status, confidence, evidence, reason,
                                  unsupported, conflicts, [anchor] if len(results) >= anchor else dependencies))
    return Report(results, omissions)
