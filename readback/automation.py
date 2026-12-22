"""Read an automation written in Optexity's JSON format and run its steps with
plain Playwright. This covers the four steps a form needs (go to a page, type,
pick from a list, click). It is not Optexity's own runner."""
import re

from .locate import locate

VARIABLE = re.compile(r"\{(\w+)\[(\d+)\]\}")
WAIT_MS = 3000


def fill_in(text, inputs):
    """Replace {name[0]} with its value. Leaves it alone if there is no value."""
    def value(match):
        values = inputs.get(match[1], [])
        index = int(match[2])
        return str(values[index]) if index < len(values) else match[0]
    return VARIABLE.sub(value, text)


def steps(automation):
    for node in automation["nodes"]:
        action = node.get("interaction_action")
        if not action:
            raise ValueError(f"Only interaction_action steps are supported: {node}")
        kind, details = next((k, v) for k, v in action.items() if v is not None)
        yield kind, details


def typed_variables(automation):
    """The variables this automation types or picks, in order."""
    names = []
    for kind, step in steps(automation):
        if kind == "input_text":
            names += [m[0] for m in VARIABLE.findall(step["input_text"])]
        elif kind == "select_option":
            names += [m[0] for v in step["select_values"] for m in VARIABLE.findall(v)]
    return list(dict.fromkeys(names))


def closest_option(options, wanted):
    """Exact label first, then one that starts with it, then one that contains it."""
    want = wanted.lower().strip()
    tests = (str.__eq__, str.startswith, str.__contains__)
    for test in tests:
        for option in options:
            if test(option.lower().strip(), want):
                return option
    raise ValueError(f"No option like {wanted!r}")


def run(page, automation, inputs, base_url):
    """Run every step. Returns what was skipped and what each box held just after
    it was filled, so the benchmark can compare that weaker check with ours."""
    log = {"skipped": [], "boxes": []}
    page.goto(base_url + automation["url"])
    for kind, step in steps(automation):
        if kind == "go_to_url":
            page.goto(base_url + fill_in(step["url"], inputs))
            continue
        box = locate(page, fill_in(step["command"], inputs))
        if kind == "click_element":
            box.click(timeout=WAIT_MS)
        elif kind == "input_text":
            text = fill_in(step["input_text"], inputs)
            if VARIABLE.search(text):
                log["skipped"].append(step["input_text"])
                continue
            box.fill(text, timeout=WAIT_MS)
            box.blur()
            log["boxes"].append((text, box.input_value()))
        elif kind == "select_option":
            wanted = fill_in(step["select_values"][0], inputs)
            if VARIABLE.search(wanted):
                log["skipped"].append(step["select_values"][0])
                continue
            label = closest_option(box.locator("option").all_inner_texts(), wanted)
            box.select_option(label=label, timeout=WAIT_MS)
            log["boxes"].append((wanted, label))
        else:
            raise ValueError(f"Unsupported step: {kind}")
    page.wait_for_load_state()
    log["last_page"] = page.inner_text("body")
    return log
