"""Run the example automation against the made-up portal, once per seed for every
twist, and compare five ways of deciding whether the run worked.

python -m bench.run --seeds 20"""
import argparse
import json
import os
import random
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from playwright.sync_api import sync_playwright

from portal.app import HARMLESS, PLANS, PROBLEMS, SURPRISES, Portal, serve
from readback.__main__ import load
from readback.automation import run
from readback.check import check, record_links

EXAMPLES = Path(__file__).parent.parent / "examples"
METHODS = ["steps finished", "page said Saved", "boxes checked while typing",
           "record, exact but for dates", "readback"]
SIMILAR = [("Ana", "Mariana"), ("Ann", "Joann"), ("Lena", "Helena"), ("Ella", "Gabriella"),
           ("Mary", "Rosemary"), ("Rose", "Ambrose")]
SURNAMES = ["Ruiz", "Park", "Okafor", "Bennett", "Haddad", "Larsen", "Nguyen", "Castillo"]
PROVIDERS = ["Dr. Lena Ortiz", "Dr. Samir Patel", "Dr. Grace Kim", "Dr. Paul Novak"]


def make_case(twist, seed):
    r = random.Random(f"{twist}-{seed}")
    digits = lambda n: "".join(r.choices("0123456789", k=n))
    short, long = r.choice(SIMILAR)
    surname = r.choice(SURNAMES)
    chart = r.sample(range(10000, 99999), 2)
    people = [{"mrn": f"C{number}", "name": f"{first} {surname}",
               "dob": f"{r.randint(1935, 2015)}-{r.randint(1, 12):02}-{r.randint(1, 28):02}"}
              for number, first in zip(chart, (short, long))]
    month, day = r.sample(range(1, 13), 2)
    values = {
        "patient_name": people[0]["name"], "dob": people[0]["dob"], "mrn": people[0]["mrn"],
        "member_id": "0" + r.choice("123456789") + digits(10),
        "provider": "Dr. Renée Müller" if twist == "accents" else r.choice(PROVIDERS),
        "plan": "Harbor Health" if twist == "similar_plan" else r.choice(PLANS),
        "service_date": f"2026-{month:02}-{day:02}", "code": r.choice(["97110", "97140", "99213"]),
        "units": str(r.randint(2, 24)), "mobile": "415555" + digits(4), "home": "628555" + digits(4),
    }
    inputs = {k: [v] for k, v in values.items()}
    if twist == "skipped":
        del inputs["provider"]
    return people, inputs


def run_cases(cases):
    """One browser works through a share of the cases."""
    automation, record_map = load(EXAMPLES / "automation.json"), load(EXAMPLES / "record_map.json")
    places = {**record_map["patient"], **record_map["fields"]}
    rows = []
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("READBACK_CHROMIUM"))
        for twist, seed in cases:
            people, inputs = make_case(twist, seed)
            server, url = serve(Portal(people, twist))
            page = browser.new_page()
            before = record_links(page, record_map, inputs, url)
            log, error = None, None
            try:
                log = run(page, automation, inputs, url)
            except Exception as e:
                error = str(e).splitlines()[0]
            result = check(page, automation, record_map, inputs, before, url)
            said_saved = bool(log) and log["last_page"].startswith("Saved")
            boxes_ok = said_saved and not log["skipped"] and all(a == b for a, b in log["boxes"])
            exact = all(f["result"] == "same" or places[f["field"]]["kind"] == "date"
                        for f in result["fields"])
            rows.append({"twist": twist, "seed": seed, "error": error, "result": result,
                         "flagged": dict(zip(METHODS, [
                             error is not None, not said_saved, not boxes_ok,
                             bool(result["problems"]) or not exact,
                             error is not None or bool(result["problems"])]))})
            page.close()
            server.shutdown()
            server.server_close()
        browser.close()
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=int, default=20)
    parser.add_argument("--out", default="bench/results.json")
    args = parser.parse_args()
    cases = [(t, s) for t in [*PROBLEMS, *HARMLESS, *SURPRISES] for s in range(args.seeds)]
    workers = os.cpu_count() or 1
    with ProcessPoolExecutor(workers) as pool:
        shares = [cases[i::workers] for i in range(workers)]
        rows = [row for part in pool.map(run_cases, shares) for row in part]
    rows.sort(key=lambda r: cases.index((r["twist"], r["seed"])))
    Path(args.out).write_text(json.dumps(rows, ensure_ascii=False))
    print("Runs sent to a person, out of", args.seeds, "per line\n")
    print(f"{'':<16}" + "".join(f"{m:>28}" for m in METHODS))
    for title, group in (("PROBLEMS", PROBLEMS), ("HARMLESS", HARMLESS), ("SURPRISES", SURPRISES)):
        print(title)
        for twist in group:
            mine = [r for r in rows if r["twist"] == twist]
            print(f"{twist:<16}" + "".join(f"{sum(r['flagged'][m] for r in mine):>28}" for m in METHODS))
        mine = [r for r in rows if r["twist"] in group]
        print(f"{'total':<16}" + "".join(f"{sum(r['flagged'][m] for r in mine):>28}" for m in METHODS))
    print("\nRuns where a step failed:", sum(r["error"] is not None for r in rows))


if __name__ == "__main__":
    main()
