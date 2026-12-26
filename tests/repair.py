"""The rules for correcting scrambled typing, checked on a pretend text field: no screen.   <Beluga's python> tests/repair.py"""
import os
import sys
import tempfile

os.environ["BELUGA_STATE"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import beluga_tools as T  # noqa: E402


class Field(dict):
    pass


def attr(el, name):
    if name == "AXSelectedTextRange":
        return "{value = location:%d length:%d type}" % (el["at"], el.get("span", 0))
    return {"AXValue": el["value"], "AXRole": el["role"]}.get(name)


def put(el, name, value):
    if name == "AXValue":
        el["value"], el["at"], el["span"] = value, len(value), 0
    elif name == "AXSelectedTextRange":
        el["at"], el["span"] = value
    elif name == "AXSelectedText":
        el["value"] = el["value"][:el["at"]] + value + el["value"][el["at"] + el["span"]:]
        el["at"], el["span"] = el["at"] + len(value), 0
    return 0


T.R.ax_attr, T.R.text = attr, lambda v, n=0: v
T.AX = type("AX", (), {"AXUIElementSetAttributeValue": staticmethod(put), "AXValueCreate": staticmethod(lambda k, v: v), "kAXValueCFRangeType": 0})
CASES = [  # role, value now, cursor, start, text, before, after, result, value afterwards
    ("AXTextArea", "Hi storefron't", 14, 3, "storefront", "Hi ", "", True, "Hi storefront"),
    ("AXTextArea", "Hi storefron't bye", 14, 3, "storefront", "Hi ", " bye", True, "Hi storefront bye"),
    ("AXTextField", "a.co/b?c=d&ef", 13, 0, "a.co/b?c=d&e=f", "", "", True, "a.co/b?c=d&e=f"),
    ("AXTextArea", "it\u2019s fine", 9, 0, "it's fine", "", "", None, "it\u2019s fine"),
    ("AXTextField", "storefront.com/a", 10, 0, "storefront", "", "", None, "storefront.com/a"),       # the browser's suggestion
    ("AXTextArea", "eggs, milk and 3.5 pounds of 'flour", 35, 14, "eggs, milk and 3.5 pounds of flour", "a.co/b?c=d&e=f", "", True, "eggs, milk and 3.5 pounds of flour"),
    ("AXTextArea", "My diary. Something else entirely here", 38, 14, "eggs, milk and flour", "a.co/b?c=d&e=f", "", None, "My diary. Something else entirely here"),
    ("AXTextArea", "Dear Sam, hello there", 21, 10, "goodbye now", "Dear Sam, ", "", None, "Dear Sam, hello there"),  # the user's words
]
bad = 0
for role, value, at, start, text, before, after, want, left in CASES:
    f = Field(role=role, value=value, at=at)
    got = T.repair(f, start, text, (before, after))
    ok = got is want and f["value"] == left
    bad += not ok
    print("PASS" if ok else "FAIL", repr(value), "->", repr(f["value"]), got)
print("%d of %d right" % (len(CASES) - bad, len(CASES)))
sys.exit(bool(bad))
