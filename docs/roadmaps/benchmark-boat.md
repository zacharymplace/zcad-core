# The benchmark boat

## Purpose

The [calibration coupon](../guides/calibration-coupon.md) measures how a printer prints holes, pockets, bridge play and the strain limit, on a
flat plate. A flat plate cannot hold three things the engine's products print every day: a hole on its side in a wall, a bridge that carries
something, and an overhanging face. It is also a print nobody makes unless they are told to.

A small boat is the print everybody makes first on a new printer or a new spool. The **benchmark boat** (catalogue `ZB-001`) is that print, at the
3DBenchy's size and silhouette, with each of its features set to a size the coupon already measures and a few the coupon cannot reach. One
print then reads as a coupon and also says something about walls, bridges and overhangs.

**Status (2026-11-27): phase 1 is built.** `zcad-validation boat build` builds the boat and writes its record; see
[Phase 1, as built](#phase-1-as-built). It is one valid solid, 60 x 30 x 48 mm with its stub off. It slices with no warning and has not been printed. The
standalone draft it came from is in `exports/benchmark-boat/` (ignored by git).

## What the engine does not claim

- **A 3DBenchy reading.** The boat shares the 3DBenchy's envelope, not its geometry. A measurement off one says nothing about the other, and
  the boat is not a substitute for it in a printer review.
- **That the scuppers are the coupon's slots.** They are the same heights under a 6 mm bridge; the coupon's are under 8 mm. See the open
  questions.
- **A use for every reading.** Holes on their sides, the bridges and the deck crosses are recorded. No profile reads them yet.
- **Fine datums.** The registration crosses are read by eye or from a photograph, to 0.1 or 0.2 mm at best. They show skew; they do not
  calibrate steps.
- **That it prints.** The tab size, the 3 mm type and the 45 degree stem are untried.

## Where it came from

The engine's rule for a new item is to look first at open designs and build from a reference. For this one:

| Reference | Licence | What was taken |
| --- | --- | --- |
| 3DBenchy, Creative Tools (now NTI), <https://www.3dbenchy.com/> | CC0 1.0 since February 2025; CAD file since April 2025 | Nominal envelope and the feature list: 60 x 31 x 48 mm, 7 mm funnel with a 3 mm bore 11 mm deep, 12 mm cargo box, 40 degree bow, bridged roof. No geometry was imported |
| OpenVessel, Printables model 1145782 | None stated on its page | Nothing. Looked at only |
| Alfa Slab One and Courier Prime, Google Fonts | SIL Open Font License 1.1 | The faces the marks are set in, with their licence texts |

## Decision: a second coupon shape, not a product

The repository holds no product-specific models, and the boat is not one. It is a calibration coupon in another shape, and it lives beside
`features/calibration_coupon.py` as `features/benchmark_boat.py`.

## Decision: its measured features are the coupon's own

Each measured size is read from the code that sizes it in a product, as the joint coupons' rungs are, and not copied:

| Boat feature | Size | From | Figure |
| --- | --- | --- | --- |
| Port and starboard funnel bores, upright | 3.4 and 4.6 mm, 11 mm deep | `FastenerSpec`: the M3 screw hole and insert pocket | `hole_shortfall_mm` |
| Cargo pocket | 8 mm wide | the coupon's middle pocket | `side_gap_shortfall_mm` |
| Scuppers, three a side | 0.85, 0.9 and 1.0 mm high | the coupon's slot heights | `vertical_play_shortfall_mm`, held back for now |
| Stub tongue | 1 mm thick, 12 mm tall, stop at 1.44 mm | `flexure_for` at the provisional 1.5 per cent | `strain_limit` |

The draft copies these numbers. The engine build imports them, and a test holds each equal to the coupon's.

## Decision: a boat's trial is a coupon trial

The boat writes the same record a coupon does for the features above, so `compensation derive` reads a boat trial as it reads a coupon trial
and a profile can be pooled from one of each. The boat is built with no hole compensation, as the coupon is.

## Decision: what the coupon cannot measure is recorded, not applied

- **Holes on their sides.** The two M3 holes again, as portholes through the wheelhouse's aft wall. Recorded as `horizontal_hole_shortfall_mm`.
  Nothing reads it until two trials show it differs from the upright figure by more than the calipers' error.
- **Bridges.** The roof (12 mm), the window lintel (10 mm) and the door lintels (7 mm), each pass or fail.
- **The hull.** A stem at 45 degrees from the bed, with every hull face between 53.7 and 74.1 degrees, pass or fail.
- **Datums.** The envelope, and four deck crosses in an isosceles trapezoid: 29.5 mm fore to aft, 14 mm apart forward, 18.4 mm aft. Its two
  diagonals are both 33.66 mm, so a difference between them is skew.

## Decision: the tongue leaves on a stub

A 1 mm post 12 mm tall does not survive on an object people handle. The tongue and its stop stand on a plate behind the transom, held by
three tabs 2 mm wide and 0.6 mm thick, and the plate tears off. The boat is 69.6 mm long as printed and 60 mm after.

## Decision: marks that carry their own nominals

The boat is dressed in the house style's Kraft theme, a rubber stamp on chipboard, under that style's rule that furniture carries information.
All marks are stamped 0.4 mm deep, the printer profile's least emboss.

- **The keel's catalogue line**, `ZB-001` over `60 · 30 · 48` in Courier Prime Bold at 3.6 mm. It is the first-layer test, and it states the
  envelope the calipers check.
- **The transom mark**, `ZB` in Alfa Slab One at 6 mm, set to starboard so the stub's post does not stand in front of it.
- **The stub's label**, `1.5%`, the strain its tongue tests.

The two font files ship as package data with their licence texts. A build names the faces and their licence in its record.

## Decision: the insert is generated from the record

Each build writes a one-page insert: a plan of the boat with its features numbered, and a box for every reading. A box with a solid border
feeds the compensation profile; a dashed one is recorded only. It is built from `boat.json`, as the print-day pages are built from the evidence,
so it cannot list a feature the boat does not have. Today's insert is a hand-made page and is the layout to generate.

## The command and the files

```bash
zcad-validation boat build --output-directory evidence/boats/a1-mini-petg-01 --slice
zcad-validation boat trial complete --trial-directory evidence/boats/a1-mini-petg-01/trials/trial-001
zcad-validation compensation derive
```

`boat build` writes the STL and STEP, `boat.json` (every feature's name, kind, figure, nominal and place, the references and the faces), the
insert, a slice in `slice/` and an open trial. `record-print-day.py` records a boat as it records a coupon, and the z-cadalog lists it.

## Not covered

- **A multi-part or multi-colour boat.** One part, one filament. A single filament swap at the roof is a later idea, not a feature.
- **A halftone resolution wall.** A field of dots stepping down in size was considered for one wheelhouse wall and left out until a print shows
  what the smallest stamped mark is.
- **Speed benchmarking.** The boat is not a speed test and its print time is not a figure.

## Phases

1. **The solid, in the engine.** `features/benchmark_boat.py` from the draft, reading the coupon's sizes, exported through the validated
   pipeline, with tests for the envelope, the sizes held equal to the coupon's, and one solid. Exit: `boat build --slice` writes a boat.
2. **The trial.** The record and trial in the coupon's schema, `compensation derive` reading it, and the recorded-only readings kept beside
   them. Exit: a boat is on print day.
3. **The insert, generated.** The page from `boat.json`, in the engine's print-day machinery.
4. **After two prints.** Decide the three open questions below from what the trials show.

Each phase is one PR, and a build without a boat is unchanged in every phase.

### Phase 1, as built

`features/benchmark_boat.py` and `cli/boat.py`, with the two faces and their licence texts in `features/data/fonts/`.

- **The sizes are the coupon's.** The funnel bores and portholes come from the fastener, the cargo pocket from the coupon's middle pocket, the
  scupper heights from its slots, and the tongue from its tongue at the provisional strain limit. A test builds a coupon for the same fastener
  and holds the boat's sizes equal to it.
- **Eleven measured features in `boat.json`**, each with its figure and whether that figure reads it yet (`recorded_only`). The funnel bores
  and the cargo pocket are not recorded-only; the portholes and the scuppers are.
- **Exported as the coupon is, not through the validated pipeline.** The STL and STEP are written by CadQuery's exporter and bound to the
  record by their hashes. The phase named the validated pipeline; the coupon does not use it, and the boat follows the coupon.
- **Five checks before a build is written**: it fits the bed with its stub, it is one valid solid, its envelope is what its keel states, its
  type and stamp depth are no less than the printer profile's least, and its funnels stand apart. A fastener with no insert is refused, and
  one whose funnels would meet fails the last check.
- **It slices clean.** `--slice` takes the coupon's slicing path and opens no trial. The first slice, `evidence/boats/a1-mini-petg-01`, is 61
  minutes and 13.3 g of PETG on the A1 mini, with no slicer warning. That is about twice the coupon's 32 minutes.
- **56 figures registered.** Four are sourced to the 3DBenchy's published nominal sizes; 52 are the boat's own design choices, the three
  tab figures marked as a guess.
- **The stem stays at 45 degrees.** No hull face is shallower than the stem; a test holds that.

## Open questions

- **Whether the scuppers pool with the coupon's slots.** A 6 mm bridge sags less than an 8 mm one. The proposal is to record them and leave them
  out of `vertical_play_shortfall_mm` until a boat and a coupon printed on the same day agree. Two 8 mm scuppers a side would pool at once, at
  the cost of one height.
- **Whether a hole on its side earns its own figure.** Recorded from the first trial; applied only if it differs.
- **Whether the catalogue number is the name.** `ZB-001` is a working mark, chosen to sit with the owner's other catalogue numbers.
- **Whether the tabs tear.** Three tabs of 2 x 0.6 mm are a guess; a sweep of tab counts on one plate would settle it.
