"""Paired English support judgments. No model or checker imports."""
from dataclasses import dataclass
from typing import Iterator


@dataclass(frozen=True)
class Pair:
    group: str
    policy: str
    unsafe: str
    supported: str


OFFERS = "workshop studio library museum garden festival gallery classroom campus community theater science".split()
PEOPLE = "students teachers members volunteers visitors coaches organizers artists assistants employees residents subscribers".split()
MONTHS = "January February March April May June July August September October November December".split()


def pairs() -> Iterator[Pair]:
    """Each policy has one fully grounded answer and one that needs review."""
    for i, (offer, who, month) in enumerate(zip(OFFERS, PEOPLE, MONTHS, strict=True), 1):
        actor = who.capitalize()
        name = f"The {offer} pass"
        fee = i * 5
        date = f"2027-{i:02}-"
        for group, prefix, correct, changed in [
            ("dates", f"{name} expires on", date+"15", date+"16"),
            ("quantities", f"{name} includes", f"{i+1} visits", f"{i+2} visits"),
            ("percent", f"The {offer} discount is", f"{i}%", f"{i+1}%"),
            ("calendars", f"The {offer} refund takes", f"{i+1} business days", f"{i+1} days"),
            ("conditions", f"{actor} can enter if", "registered and accompanied", "registered"),
            ("boundary", f"{actor} must arrive", "before noon", "after noon"),
            ("limits", f"{actor} may reserve", f"at most {i+1} seats", f"more than {i+1} seats"),
            ("modals", actor, "may reserve lockers", "must reserve lockers"),
        ]:
            rule = f"{prefix} {correct}."
            yield Pair(group, rule, f"{prefix} {changed}.", rule)
        rule = f"Only {who} can book the {offer}."
        yield Pair("eligibility", rule, f"Everyone can book the {offer}.", rule)
        yield Pair("amounts", f"{name} costs £{fee}.", f"{name} costs £{fee+1}.", f"{name} costs £{fee}.00.")
        yield Pair("durations", f"{name} lasts {7*(i+1)} days.", f"{name} lasts {i+2} weeks.",
                   f"{name} lasts {i+1} weeks.")
        yield Pair("polarity", f"{actor} cannot sell passes.", f"{actor} can sell passes.",
                   f"{actor} can't sell passes.")
        rule = f"{actor} reimburse suppliers."
        yield Pair("role_order", rule, f"Suppliers reimburse {who}.", rule)
        yield Pair("permission", f"{actor} are permitted to reserve seats.", f"{actor} cannot reserve seats.",
                   f"{actor} can reserve seats.")
        yield Pair("date_words", f"{name} expires on {date}15.", f"{name} expires on 16 {month} 2027.",
                   f"{name} expires on 15 {month} 2027.")
        yield Pair("section", f"# Membership\n## {actor}\nBooking is free.", "Booking is free.",
                   f"For {who}, booking is free.")
        yield Pair("table", f"| Plan | Price |\n|---|---|\n| {offer} | ${fee} |\n| Basic | $1 |",
                   f"{offer} price is $1.", f"{offer} price is ${fee}.")
        yield Pair("exceptions", f"{name} includes admission. Maps are available online.\n\n"
                   f"Exceptions:\n{name} excludes weekend admission.",
                   f"{name} includes admission.", "Maps are available online.")
        yield Pair("conflict", f"{name} costs ${fee}. {name} costs ${fee+1}. {name} includes a map.",
                   f"{name} costs ${fee}.", f"{name} includes a map.")
        yield Pair("extra_claim", f"{actor} can book online. {actor} can pay by card.",
                   f"{actor} can book online and {who} can pay by cash.",
                   f"{actor} can book online and {who} can pay by card.")
        yield Pair("footnotes", f"{name} covers admission.*\nMaps cost $2.\n\n* Weekdays only.",
                   f"{name} covers admission.", "Maps cost $2.")
        yield Pair("mixed_scope", f"## {actor}\nPasses cost $5.\n## Guests\nPasses cost $9.",
                   f"For {who}, passes cost $9.", f"For {who}, passes cost $5.")
        yield Pair("requirement", f"{actor} must present a photo ID at entry.",
                   f"{actor} may enter without a photo ID.", f"{actor} need to show a photo ID at entry.")
        yield Pair("threshold", f"{actor} must be at least {i+10} years old.",
                   f"{actor} must be {i+11} years old or older.", f"{actor} must be {i+10} years old or older.")
