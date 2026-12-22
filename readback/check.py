"""Open the saved record again and compare it with what the automation was told
to enter. The record map says where each value is shown."""
from .automation import fill_in, typed_variables
from .compare import compare
from .locate import locate

WAIT_MS = 1500


def record_links(page, record_map, inputs, base_url):
    """Links to every record under the right patient, read from a fresh page."""
    page.goto(base_url + fill_in(record_map["patient_page"], inputs))
    links = locate(page, record_map["record_links"])
    return [a.get_attribute("href") for a in links.all()]


def read(page, command):
    found = locate(page, command)
    if found.count() != 1:
        return None
    return found.inner_text(timeout=WAIT_MS)


def check(page, automation, record_map, inputs, before, base_url):
    """Compare the record with the inputs. `before` is record_links() from before
    the run, which is how we know which record is new."""
    result = {"verdict": "needs a person", "problems": [], "fields": [], "record": None}
    problems = result["problems"]

    links = record_links(page, record_map, inputs, base_url)
    new = [link for link in links if link not in before]
    if not new:
        problems.append("No new record under this patient. It was not saved, or it is under someone else")
        return result
    if len(new) > 1:
        problems.append(f"{len(new)} new records under this patient, expected 1")

    result["record"] = new[0]
    page.goto(base_url + new[0])
    typed = typed_variables(automation)
    places = {**record_map["patient"], **record_map["fields"]}
    for name in dict.fromkeys([*record_map["patient"], *typed]):
        row = {"field": name, "sent": None, "saved": None, "result": "not checked", "reason": ""}
        result["fields"].append(row)
        values = inputs.get(name) or []
        row["sent"] = str(values[0]) if values else None
        place = places.get(name)
        row["saved"] = read(page, place["read"]) if place else None
        if row["sent"] is None:
            row["reason"] = "no value was given, so the step was skipped"
        elif row["saved"] is None:
            row["reason"] = "not shown on the record"
        else:
            row["result"], row["reason"] = compare(
                row["sent"], row["saved"], place["kind"], place.get("format", "%m/%d/%Y"))
        if row["result"] in ("different", "not checked"):
            problems.append(f"{name}: {row['reason']}")

    if not problems:
        result["verdict"] = "saved as sent"
    return result
