"""Build the demo page from bench/results.json.   python demo/build.py page.html"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
LABELS = {"patient_name": "Patient", "dob": "Date of birth", "mrn": "Chart number", "member_id": "Member ID",
          "provider": "Referring provider", "plan": "Plan", "service_date": "Service date",
          "code": "Procedure code", "units": "Units", "mobile": "Mobile phone", "home": "Home phone"}
CASES = [  # twist, button, what the made-up portal did
    ("dates_swapped", "Date read day first", "The portal reads the date as day first, then month."),
    ("wrong_patient", "Similar patient name", "Search only found a patient whose name contains the right one, and the run clicked it."),
    ("overwritten", "Doctor overwritten", "Picking a plan put the last referring provider back into the form."),
    ("zeros_lost", "Zero dropped from ID", "The portal stores the member ID as a number."),
    ("similar_plan", "Similar plan picked", "The plan was missing from the list, so the closest name was picked."),
    ("saved_twice", "Saved twice", "One click stored two records."),
    ("lost", "Never stored", "The portal said Saved and stored nothing."),
    ("phone_style", "Phones reformatted", "The portal shows phone numbers with punctuation. Nothing is wrong."),
    ("draft", "Only a draft", "Every value is right, but the record was left as a draft. readback misses this one."),
]


def main(out):
    rows = {(r["twist"], r["seed"]): r for r in json.loads((HERE.parent / "bench/results.json").read_text())}
    cases = []
    for twist, button, story in CASES:
        result = rows[twist, 0]["result"]
        cases.append({"id": twist.replace("_", "-"), "button": button, "story": story,
                      "ok": result["verdict"] == "saved as sent", "missed": twist == "draft",
                      "why": [w.replace("service_date", "Service date").replace("member_id", "Member ID")
                              .replace("provider:", "Referring provider:").replace("plan:", "Plan:")
                              for w in result["problems"]],
                      "rows": [[LABELS[f["field"]], f["sent"], f["saved"], f["result"]] for f in result["fields"]]})
    page = (HERE / "page.html").read_text().replace("/*CASES*/[]", json.dumps(cases, ensure_ascii=False))
    Path(out).write_text(page)


if __name__ == "__main__":
    main(sys.argv[1])
