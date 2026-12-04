# Generated print-day pages

## Purpose

Two pages carry a print day. The **Print Day Sheet** lists what to print, in what order, with each plate's time, filament and G-code; the
**Fixture Fit Trials** checklist takes each print's answers, which `record-print-day.py` records. Both are written by hand. Each time a part
goes on print day, both are edited by hand, its figures copied from a slice summary and its checks from a trial template; three times on
2026-10-09 alone. A copied figure can drift from the evidence, and a part built but never copied onto the pages is never printed.

The [z-cadalog](z-cadalog.md) solved the same problem for the catalogue: a script reads the build records and the page is regenerated, never
edited. This design does the same for print day: **every part whose trial is open and whose slice is ready is on the pages, with its figures
and its checks read from its records**, and the only hand-written content is what a person knows that no record does.

**Status (2026-12-03): phase 1 is built; phases 2 to 4 are replaced.** `python scripts/build-print-day.py` writes
`print-day/print-day.json`, and cad-automation's `zcad print-day` draws the one print-day page from it, beside that repository's own trials.
See [Phase 1, as built](#phase-1-as-built) and [the pages are cad-automation's](#decision-the-pages-are-cad-automations).

## What a print is

A print is a design the z-cadalog calls **on print day**: a build record with an open trial and a slice. The generator finds them the way the
catalogue does, by record name, and reads, for each:

| On the pages | From |
| --- | --- |
| Name, kind, what it is, the commit it was built at | The build record (`candidate.json`, `enclosure.json`, `coupon.json`, `gridfinity.json`, `joint-coupon.json`, ...) |
| Minutes, grams, G-code path, slicer warning | The slice's `slice-summary.json`, a plate per part where a build slices more than one |
| The checks and what each asks | The open trial's `observations.json` |
| The measurements, their nominals and how to take each | The open trial's `measurements.json` |
| A joint coupon's rungs and what each is read for | The open trial's `observations.json` |
| What it was fitted with (Gridfinity) | The open trial's `fit.json` |
| The disposition choices | The kind: a fixture's pass, revise or reject; an enclosure's or a Gridfinity part's pass, revise or fail; a coupon's measured or fail |

A part whose slice or trial is missing is left off, and the generator says why, so a part built and not sliced is visible as such rather than
silently absent.

## Decision: what is written by hand, and where it lives

A record cannot say that the XIAO's back-right ledge is 0.261 mm from a part, that the Pi 5 group lid is worth printing only if the base passes,
or which plates are optional. That knowledge stays hand-written, in **`print-notes.json` beside each build record** under `evidence/`, so it is
versioned and backed up with the build it describes:

```json
{
  "watch": ["The back-right ledge is 0.261 mm from the small part beside USB-C."],
  "have": ["A USB-C cable"],
  "optional": false,
  "after": "pi5-group-2bay base passes"
}
```

Every field is optional. A print with no notes is shown with its records alone, and the generator lists the prints that have none.

## Decision: the order is a rule

Coupons first, since they tell every later plate how the printer fits; then the rest shortest first, so a capture that is too tight shows up
before a long print is committed; then, on a second side, anything over an hour. Optional prints follow the required ones on their side. A
print whose notes name an `after` follows the one it names.

## Decision: the pages are cad-automation's

*Decided 2026-12-03, after phase 1; it replaces the two decisions this design first made here, templates in this repository and pages
published as the z-cadalog is.*

One print day puts both repositories' parts on the same printer, so one page carries it. cad-automation's `zcad print-day` already drew a page
for that repository's own trials; it now also runs `scripts/build-print-day.py` against this checkout's evidence and puts every print in its
`print-day.json` on the same sheet, in the order by rule, coupons and boats first. A print sliced for another printer than the page's is left
off, with why. Each card is drawn from the data: a print's checks, measurements, a joint coupon's rungs, a Gridfinity part's fit, its
disposition choices and its notes.

Recording stays here. cad-automation's `zcad record-trial` writes one answer document per print answered, in the form `record-print-day.py`
reads, shows that script's `--dry-run` plan, and prints the command that records them, to run in this checkout. cad-automation never writes
into this repository.

What this repository keeps, then, is the data and the recorder, and what cad-automation reads from them is a contract: the fields of
`print-day.json` as phase 1 built them, and the answer form `record-print-day.py` reads. A change to either is a change to that page.

The hand-written Print Day Sheet and Fixture Fit Trials pages are superseded by cad-automation's published Print day page.

## Not covered

- **Recording.** `record-print-day.py` records as before, from the answer documents cad-automation writes.
- **Which prints happen.** The pages list every print that is ready; the operator still chooses what goes on the bed, and an answer left
  unfinished is skipped as now.
- **Sweeps.** A [sweep plate](sweep-plates.md) is one plate of several candidates; it joins the pages when sweeps are built.

## Phases

1. **The data.** The catalogue's record reading moved where both scripts can use it; `build-print-day.py` writing `print-day.json`, with each
   print's figures, checks, measurements, rungs and notes, and the prints left off with why; `print-notes.json` read where present. Tests from
   a fixture evidence tree.

Phases 2 to 4 (the sheet, the checklist, and `--mark-published` with its line in `backup-evidence.sh`) are not built: cad-automation's page
replaces them. See [the pages are cad-automation's](#decision-the-pages-are-cad-automations).

### Phase 1, as built

- **Record reading is shared.** What the catalogue read from a build record (the kinds, finding the records, slices, trials,
  lineage and status) moved from `scripts/build-catalog.py` to `zcad_core.build_records`, which both scripts import. The catalogue
  is unchanged; since it now needs the engine installed, `backup-evidence.sh` runs it, as before, on the main checkout's `.venv`.
- **A print is a current design whose latest trial is open.** Examples, superseded designs and promoted or verified ones are not
  prints; a design whose latest trial is recorded is done. A reprint, a trial opened after one was recorded, is a print. The
  z-cadalog calls that design *trial recorded*, not *on print day*: the one place the two disagree, left for the catalogue to
  settle.
- **Left off, with why:** a current design with no open trial, one not sliced, or one whose slice has no G-code beside its summary.
  On the evidence of 2026-11-11 that is 16 prints (609 minutes) and two left off, the Dexcom G7 and Tandem Mobi snap shells, which
  have no trial.
- **What a print carries.** Each plate's minutes, grams, G-code path and hash, part and slicer warning, summed over the plates; the
  open trial's checks with their guidance; its measurements with nominal and guidance (a fixture's template gives the guidance as
  its `notes`); a joint coupon's rungs, each with what it is read as (one word of its choices for a fit rung, the named readings
  for a snap rung); a Gridfinity part's `fit.json` as written; and the disposition choices, from the kind's own enums.
- **Notes are checked.** `print-notes.json` takes only `watch` and `have` (lists of text), `optional` (true or false) and `after`
  (text). Anything else is refused with the file and the field, before anything is written. No build has notes yet, so all 16 are
  listed as having none.
- **Not in this phase:** the order, which belongs to the sheet; an enclosure trial's `thermal.json`, which the checklist does not
  take today either.

## Open questions

- **Whether the published page should say which evidence it went up with.** Phase 4 would have recorded it and had `backup-evidence.sh`
  report a published page that no longer matches the evidence. cad-automation's page states the commit it was built at, but not the
  evidence's.
- **Whether `print-notes.json` belongs in the repository instead.** Notes describe a particular build, so they sit with it in `evidence/`; a
  note that should outlive a rebuild is copied forward by the next build's author.
