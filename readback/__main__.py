"""python -m readback AUTOMATION INPUTS RECORD_MAP --url http://localhost:8000"""
import argparse
import json
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

from .automation import run
from .check import check, record_links


def load(path):
    return json.loads(Path(path).read_text())


def run_and_check(page, automation, inputs, record_map, base_url):
    before = record_links(page, record_map, inputs, base_url)
    error, log = None, None
    try:
        log = run(page, automation, inputs, base_url)
    except Exception as e:                      # still check: it may have saved first
        error = str(e).splitlines()[0]
    result = check(page, automation, record_map, inputs, before, base_url)
    if error:
        result["verdict"] = "needs a person"
        result["problems"].insert(0, f"A step failed: {error}")
    return result, log


def main():
    parser = argparse.ArgumentParser(prog="readback", description=__doc__)
    for name in ("automation", "inputs", "record_map"):
        parser.add_argument(name)
    parser.add_argument("--url", required=True, help="address of the system")
    args = parser.parse_args()
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("READBACK_CHROMIUM"))
        result, _ = run_and_check(browser.new_page(), load(args.automation),
                                  load(args.inputs), load(args.record_map), args.url)
        browser.close()
    for row in result["fields"]:
        print(f"{row['field']:<18}{row['sent'] or '-':<24}{row['saved'] or '-':<24}"
              f"{row['result']}{': ' + row['reason'] if row['reason'] else ''}")
    print("\n" + result["verdict"].upper())
    for problem in result["problems"]:
        print(" -", problem)
    sys.exit(result["verdict"] != "saved as sent")


if __name__ == "__main__":
    main()
