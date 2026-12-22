"""Decide whether a saved value still means what was sent.

Systems reformat values all the time, so a plain text comparison would send good
records to a person. Each kind of value has one rule for what may change."""
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation

SENT_DATE = "%Y-%m-%d"


def _text(value):
    return " ".join(value.split()).casefold()


def _id(value):
    return re.sub(r"[\s-]", "", value).upper()      # leading zeros stay


def _phone(value):
    digits = re.sub(r"\D", "", value)
    return digits[1:] if len(digits) == 11 and digits[0] == "1" else digits


def _number(value):
    return Decimal(value.replace(",", "").strip())


MEANING = {"text": _text, "choice": _text, "id": _id, "phone": _phone, "number": _number}


def meaning(value, kind, date_format=SENT_DATE):
    if kind == "date":
        return datetime.strptime(value.strip(), date_format).date()
    return MEANING[kind](value)


def compare(sent, saved, kind, date_format="%m/%d/%Y"):
    """Returns (result, reason). Result is same, reformatted or different."""
    if sent.strip() == saved.strip():
        return "same", ""
    if not saved.strip():
        return "different", "saved blank"
    try:
        want = meaning(sent, kind)
        got = meaning(saved, kind, date_format)
    except (ValueError, InvalidOperation):
        return "different", f"saved value can't be read as a {kind}"
    if want == got:
        return "reformatted", ""
    return "different", _why(want, got, kind)


def _why(want, got, kind):
    if kind == "date":
        if (want.month, want.day, want.year) == (got.day, got.month, got.year):
            return "day and month swapped"
        if (want.month, want.day) == (got.month, got.day):
            return "wrong year"
    if kind == "id":
        if want.startswith(got):
            return "end cut off"
        if want.lstrip("0") == got:
            return "leading zeros lost"
    return "a different value"
