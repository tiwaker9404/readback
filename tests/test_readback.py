import json
import os
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

from bench.run import make_case
from portal.app import HARMLESS, PROBLEMS, Portal, serve
from readback.__main__ import run_and_check
from readback.automation import closest_option, fill_in, typed_variables
from readback.compare import compare
from readback.locate import locate

EXAMPLES = Path(__file__).parent.parent / "examples"
AUTOMATION = json.loads((EXAMPLES / "automation.json").read_text())
RECORD_MAP = json.loads((EXAMPLES / "record_map.json").read_text())


@pytest.mark.parametrize("sent, saved, kind, result, reason", [
    ("0044178", "0044178", "id", "same", ""),
    ("0044178", "0044 178", "id", "reformatted", ""),
    ("0044178", "44178", "id", "different", "leading zeros lost"),
    ("0044178", "00441", "id", "different", "end cut off"),
    ("2026-03-04", "03/04/2026", "date", "reformatted", ""),
    ("2026-03-04", "04/03/2026", "date", "different", "day and month swapped"),
    ("1931-03-04", "03/04/2031", "date", "different", "wrong year"),
    ("2026-03-04", "soon", "date", "different", "saved value can't be read as a date"),
    ("4155550123", "+1 (415) 555-0123", "phone", "reformatted", ""),
    ("4155550123", "(415) 555-0124", "phone", "different", "a different value"),
    ("12", "12.00", "number", "reformatted", ""),
    ("12", "120", "number", "different", "a different value"),
    ("Dr. Kim", "DR.  KIM", "text", "reformatted", ""),
    ("Dr. Kim", "", "text", "different", "saved blank"),
])
def test_compare(sent, saved, kind, result, reason):
    assert compare(sent, saved, kind) == (result, reason)


def test_missing_value_stays_visible():
    assert fill_in("{a[0]} {b[0]}", {"a": ["x"]}) == "x {b[0]}"


def test_every_typed_field_has_a_place_on_the_record():
    places = {**RECORD_MAP["patient"], **RECORD_MAP["fields"]}
    assert set(typed_variables(AUTOMATION)) <= set(places)


def test_closest_option_prefers_exact():
    assert closest_option(["Harbor Health Dual", "Harbor Health"], "harbor health") == "Harbor Health"


@pytest.mark.parametrize("command", ["evaluate('1')", "__import__('os')", "locator('a').click()"])
def test_only_locators_are_allowed(command):
    with pytest.raises(ValueError):
        locate(object.__new__(type("P", (), {"locator": lambda self, s: self})), command)


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.environ.get("READBACK_CHROMIUM"))
        yield b
        b.close()


def outcome(browser, twist, automation=AUTOMATION, record_map=RECORD_MAP):
    people, inputs = make_case(twist, 1000)
    server, url = serve(Portal(people, twist))
    page = browser.new_page()
    try:
        return run_and_check(page, automation, inputs, record_map, url)[0]
    finally:
        page.close()
        server.shutdown()
        server.server_close()


@pytest.mark.parametrize("twist", PROBLEMS)
def test_problem_goes_to_a_person(browser, twist):
    assert outcome(browser, twist)["verdict"] == "needs a person"


@pytest.mark.parametrize("twist", HARMLESS)
def test_harmless_change_passes(browser, twist):
    assert outcome(browser, twist)["problems"] == []


def test_a_field_missing_from_the_map_is_not_called_fine(browser):
    fields = {k: v for k, v in RECORD_MAP["fields"].items() if k != "units"}
    result = outcome(browser, "none", record_map={**RECORD_MAP, "fields": fields})
    assert result["problems"] == ["units: not shown on the record"]


def test_a_failed_step_goes_to_a_person_even_if_the_record_is_right(browser):
    extra = {"type": "action_node", "interaction_action": {
        "click_element": {"command": 'get_by_role("button", name="Print")'}}}
    result = outcome(browser, "none", automation={**AUTOMATION, "nodes": [*AUTOMATION["nodes"], extra]})
    assert result["verdict"] == "needs a person"
    assert len(result["problems"]) == 1 and result["problems"][0].startswith("A step failed")
