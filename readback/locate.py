"""Turn a locator written as text, such as get_by_label("Units"), into a
Playwright locator. Only locator calls are allowed, so a JSON file can point at
things on a page but can't run code."""
import ast

ALLOWED = {
    "locator", "get_by_role", "get_by_label", "get_by_text", "get_by_placeholder",
    "get_by_test_id", "get_by_title", "filter", "nth", "first", "last",
}


def locate(page, command):
    return _build(page, ast.parse(command.strip(), mode="eval").body, command)


def _build(page, node, command):
    if isinstance(node, ast.Call):
        target = _build(page, node.func, command)
        args = [ast.literal_eval(a) for a in node.args]
        named = {k.arg: ast.literal_eval(k.value) for k in node.keywords}
        return target(*args, **named)
    if isinstance(node, ast.Attribute) and node.attr in ALLOWED:
        return getattr(_build(page, node.value, command), node.attr)
    if isinstance(node, ast.Name) and node.id in ALLOWED:
        return getattr(page, node.id)
    raise ValueError(f"Not a plain locator: {command}")
