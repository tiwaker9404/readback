"""A made-up clinic portal, with no API and a switch for each way it can go
wrong. Every patient, plan and doctor in it is invented."""
import argparse
import html
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

PLANS = ["Harbor Health", "Harbor Health Dual", "Westlake PPO", "Westlake HMO", "Pinecrest Care"]
ROWS = [("member_id", "Member ID"), ("provider", "Referring provider"), ("plan", "Plan"),
        ("service_date", "Service date"), ("code", "Procedure code"), ("units", "Units"),
        ("mobile", "Mobile phone"), ("home", "Home phone")]

PROBLEMS = {
    "wrong_patient": "Only a patient with a similar name is in the search results",
    "similar_plan": "The plan is missing from the list and a similar one is picked",
    "id_cut": "The member ID box keeps 9 characters",
    "zeros_lost": "The member ID is stored as a number",
    "skipped": "The run had no value for the referring provider",
    "dates_swapped": "The date is read as day first",
    "rejected": "The save is refused with a note on the page",
    "lost": "The page says Saved but nothing is stored",
    "saved_twice": "One click stores two records",
    "phones_swapped": "Mobile and home phone are stored the wrong way round",
    "overwritten": "Picking a plan puts the last referring provider back",
}
HARMLESS = {
    "none": "Nothing changes",
    "phone_style": "Phones are shown as (415) 555-0123",
    "capitals": "Text is stored in capitals",
    "number_style": "Units are shown as 12.00",
    "id_style": "The member ID is shown in groups of four",
}
# Written after the comparison rules were fixed, to see what they do with the unexpected.
SURPRISES = {
    "accents": "Accented letters are stored as question marks",
    "hidden": "The record page does not show the units",
    "draft": "Every value is right but the record is only a draft",
    "name_order": "The provider is shown as Ortiz, Lena",
    "unit_word": "Units are shown as 12 visits",
}


def us_date(iso):
    return datetime.strptime(iso, "%Y-%m-%d").strftime("%m/%d/%Y")


class Portal:
    """Holds the data for one run. `twist` is a key of PROBLEMS, HARMLESS or SURPRISES."""

    def __init__(self, patients, twist="none"):
        self.patients = {p["mrn"]: p for p in patients}
        self.twist = twist
        self.records = []
        first = patients[0]["mrn"]
        self.add(first, dict(member_id="OLD0001", provider="Dr. Omar Whitfield", plan=PLANS[2],
                             service_date="2025-02-03", code="97110", units="6",
                             mobile="4155550100", home="4155550101"))

    def add(self, mrn, form):
        self.records.append({"id": len(self.records) + 1, "mrn": mrn, **form})

    def save(self, mrn, form):
        """Returns the message the page shows."""
        t, form = self.twist, dict(form)
        if t == "rejected":
            return "Not saved. Units are over the plan limit."
        if t == "lost":
            return "Saved"
        if t == "zeros_lost":
            form["member_id"] = form["member_id"].lstrip("0")
        if t == "phones_swapped":
            form["mobile"], form["home"] = form["home"], form["mobile"]
        if t == "dates_swapped":
            y, m, d = form["service_date"].split("-")
            form["service_date"] = f"{y}-{d}-{m}"
        self.add(mrn, form)
        if t == "saved_twice":
            self.add(mrn, form)
        return "Saved"

    def shown(self, record):
        r = dict(record, service_date=us_date(record["service_date"]))
        if self.twist == "phone_style":
            for k in ("mobile", "home"):
                r[k] = f"({r[k][:3]}) {r[k][3:6]}-{r[k][6:]}"
        if self.twist == "capitals":
            r["provider"], r["plan"] = r["provider"].upper(), r["plan"].upper()
        if self.twist == "number_style":
            r["units"] += ".00"
        if self.twist == "id_style":
            r["member_id"] = " ".join(r["member_id"][i:i + 4] for i in range(0, len(r["member_id"]), 4))
        if self.twist == "accents":
            r["provider"] = r["provider"].encode("ascii", "replace").decode()
        if self.twist == "name_order":
            _, first, last = r["provider"].split(" ", 2)
            r["provider"] = f"{last}, {first}"
        if self.twist == "unit_word":
            r["units"] += " visits"
        return r

    # pages
    def search(self, q):
        found = [p for p in self.patients.values() if q.lower() in p["name"].lower()]
        if self.twist == "wrong_patient":
            found = [p for p in found if p["name"].lower() != q.lower()]
        links = "".join(f'<li><a href="/new/{p["mrn"]}">{esc(p["name"])}</a></li>' for p in found)
        return f'<form><label>Patient <input name="q" value="{esc(q)}"></label>' \
               f"<button>Search</button></form><ul>{links if q else ''}</ul>"

    def form(self, mrn):
        plans = [p for p in PLANS if not (self.twist == "similar_plan" and p == "Harbor Health")]
        options = "".join(f"<option>{p}</option>" for p in ["Select one", *plans])
        boxes = ""
        for key, label in ROWS:
            if key == "plan":
                boxes += f'<p><label>{label} <select name="plan">{options}</select></label></p>'
            else:
                kind = "date" if key == "service_date" else "text"
                boxes += f'<p><label>{label} <input type="{kind}" name="{key}"></label></p>'
        script = ""
        if self.twist == "id_cut":
            script = "f.member_id.onblur=()=>{f.member_id.value=f.member_id.value.slice(0,9)}"
        if self.twist == "overwritten":
            script = "f.plan.onchange=()=>{f.provider.value='Dr. Omar Whitfield'}"
        return f'<h1>New authorization</h1><p>{esc(self.patients[mrn]["name"])}</p>' \
               f'<form method="post">{boxes}<button>Save</button></form>' \
               f"<script>const f=document.forms[0];{script}</script>"

    def patient(self, mrn):
        links = "".join(f'<li><a class="record" href="/record/{r["id"]}">Authorization {r["id"]}</a></li>'
                        for r in self.records if r["mrn"] == mrn)
        return f'<h1>{esc(self.patients[mrn]["name"])}</h1><ul>{links}</ul>'

    def record(self, number):
        record = next(r for r in self.records if r["id"] == number)
        patient, r = self.patients[record["mrn"]], self.shown(record)
        rows = [("Patient", patient["name"]), ("Date of birth", us_date(patient["dob"])),
                ("Chart number", patient["mrn"])] + [(label, r.get(key, "")) for key, label in ROWS
                                                 if not (self.twist == "hidden" and key == "units")]
        rows.append(("Status", "Draft" if self.twist == "draft" else "Submitted"))
        return "<h1>Authorization</h1><table>" + "".join(
            f"<tr><th>{a}</th><td>{esc(b)}</td></tr>" for a, b in rows) + "</table>"


def esc(value):
    return html.escape(str(value))


def serve(portal, port=0):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            url = urlparse(self.path)
            parts = url.path.strip("/").split("/")
            if parts == [""]:
                body = portal.search(parse_qs(url.query).get("q", [""])[0])
            elif parts[0] == "new":
                body = portal.form(parts[1])
            elif parts[0] == "patient":
                body = portal.patient(parts[1])
            elif parts[0] == "record":
                body = portal.record(int(parts[1]))
            else:
                return self.send_error(404)
            self.reply(body)

        def do_POST(self):
            raw = self.rfile.read(int(self.headers["Content-Length"])).decode()
            form = {k: parse_qs(raw).get(k, [""])[0] for k, _ in ROWS}
            message = portal.save(self.path.split("/")[-1], form)
            self.reply(f'<p role="status">{message}</p><a href="/">Search</a>')

        def reply(self, body):
            data = f"<!doctype html><title>Made-up clinic portal</title>{body}".encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_port}"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--twist", default="none", choices=[*PROBLEMS, *HARMLESS, *SURPRISES])
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    people = [{"mrn": "C10482", "name": "Ana Ruiz", "dob": "1984-06-09"},
              {"mrn": "C10977", "name": "Mariana Ruiz", "dob": "1991-02-17"}]
    _, url = serve(Portal(people, args.twist), args.port)
    print(f"Made-up portal at {url} ({args.twist}). Ctrl+C to stop.")
    threading.Event().wait()
