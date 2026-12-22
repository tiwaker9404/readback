# readback: did the record really save?

Clinics run on systems with no API, so automations fill in the screens the way a person would. When the last click
goes through, the run looks finished. That doesn't mean the right values are on the right patient.

readback opens the saved record again and compares it with what the automation was told to enter. A record that
matches passes. Anything else goes to a person, with the reason.

```
automation + inputs ─► run the steps ─► reopen the record ─► compare each value ─► saved as sent, or needs a person
```

## Quick start

```bash
pip install -e ".[dev]" && playwright install chromium
python -m portal.app --twist dates_swapped        # a made-up clinic portal that reads dates day first
```

In a second terminal:

```bash
python -m readback examples/automation.json examples/inputs.json examples/record_map.json --url http://127.0.0.1:8000
```

```
service_date      2026-03-04              04/03/2026              different: day and month swapped
...
NEEDS A PERSON
 - service_date: day and month swapped
```

`python -m pytest -q` runs the tests. If Chromium is already installed elsewhere, set `READBACK_CHROMIUM` to its path.

## How it works

1. **Look before.** List the records already under the patient, so the new one can be told apart.
2. **Run.** `automation.py` reads an automation in the JSON format documented by
   [Optexity](https://github.com/Optexity/optexity) and runs four kinds of step: go to a page, type, pick from a list
   and click.
3. **Read back.** Open the right patient by chart number, not by the name the run clicked. Exactly one new record
   should be there. `record_map.json` says where each value is shown on it.
4. **Compare.** Each kind of value has one rule for what may change. Phone punctuation may, a leading zero in a
   member ID may not. A value that can't be read counts as a problem, never as a pass.

There is no AI in the check. The same record always gets the same answer.

## Results on a made-up portal

`python -m bench.run` runs the automation 420 times against the portal in `portal/app.py`: 20 invented patients for each of 21
behaviours.

| How you decide the run worked | Runs with a problem caught | Good runs sent to a person |
|---|---|---|
| Every step finished | 0 of 220 | 0 of 100 |
| The page said "Saved" | 20 of 220 | 0 of 100 |
| Each box checked just after typing | 80 of 220 | 0 of 100 |
| Saved record, compared letter by letter (dates converted) | 220 of 220 | 80 of 100 |
| **readback** | **220 of 220** | **0 of 100** |

I wrote both the problems and the check, so 220 of 220 shows that the code does what it is meant to do. It is not a
prediction for a real clinic system. The useful part is the comparison between rows: 7 of the 11 problems can only be seen on
the saved record, and comparing letter by letter would bury the clinic in false alarms.

Then I added five behaviours after the comparison rules were fixed, and left the rules alone:

| Behaviour | Right answer | What readback did |
|---|---|---|
| Accented letters stored as question marks | send to a person | 20 of 20 sent |
| Units not shown on the record page | send to a person | 20 of 20 sent |
| Values right, but the record is only a draft | send to a person | **missed all 20** |
| Provider shown as "Ortiz, Lena" | pass | 20 of 20 sent needlessly |
| Units shown as "12 visits" | pass | 20 of 20 sent needlessly |

The draft case matters most. The check only looks at values the automation typed, so it says nothing about a status it
was never told to expect. The next step would be a list of expected statuses in the record map.

## Limits

- The portal is invented and simple. This has never met a real clinic system or real patient data.
- It uses its own small runner. It has not been run inside Optexity's product, and Optexity has no part in it.
- It can't tell when the input was wrong to begin with.
- Someone has to write the record map once for each system.
- It adds page loads to each run: the patient page before and after, and the record.
- It looks once, straight after the save. A value that changes later, in an overnight sync for example, is not seen.

## Licence

MIT.
