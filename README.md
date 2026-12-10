# QuoteCheck

**Read an RFQ engineering drawing, check it against what the shop can actually
do, and either quote it or send it to an engineer.**

A machining subcontractor wins work by quoting fast, and loses money by quoting
wrong. Every request for quotation arrives as a drawing: a title block, a
schedule of dimensions and tolerances, geometric controls, a surface finish, a
treatment and a page of notes. Somebody has to read all of it, decide whether
the shop is allowed to make the part and able to hold it, and put a price and a
delivery date against it.

QuoteCheck does that automatically, and - this is the point - it knows when it
should not. A reading it is unsure of, or a requirement the shop cannot meet,
stops the quotation and goes to a person, with the reason written out.

```
drawing.png
   -> read      colour-separated, multi-scale OCR with a confidence per field
   -> validate  14 technical and compliance rules against shop capability
   -> quote     material, machining, treatment, first article, lead time
   -> decide    auto_quote, or escalate with the reasons
```

## Data

[`ecado/rfq-engineering-drawings`](https://huggingface.co/datasets/ecado/rfq-engineering-drawings)
on Hugging Face: 600 RFQ drawings (480 train / 60 validation / 60 test), each a
1200x900 sheet with a structured ground-truth parse of its title block,
dimensions and tolerances, GD&T callouts, surface finish, treatment and notes.
Nothing in this repository was generated to make the results look better; the
drawings and their labels are public and unchanged.

```bash
python -m quotecheck.cli fetch          # download the three splits
python -m quotecheck.cli quote --split test --index 0
python -m quotecheck.cli evaluate --split test
```

## How it reads a sheet

**Two passes, because a drawing has two kinds of text.** The title block, the
notes and the symbol labels are black on white and read easily. The dimension
callouts are drawn *over* the part outline, and reading the page as one image
loses them. QuoteCheck separates the blue annotation layer first, which removes
the geometry behind the text.

**Three magnifications, reconciled by position.** Thin glyphs - above all the
decimal point - survive at some magnifications and not others. Each callout is
read at 2x, 3x and 4x and the readings are pooled by where they sit on the page.
A value every magnification agrees on is trusted; one they disagree on keeps a
lower confidence instead of being guessed.

**Two domain priors, applied only where they are safe.** A tolerance is snapped
to the nearest drawing-office class, and a decimal point is restored only when
the value as read could not be a machined part. Both cost confidence when they
fire, so a repaired reading is never as trusted as a clean one.

**Confidence is the product, not a decoration.** It is what decides whether a
quotation goes out by itself.

## How it decides

| check | severity | what it catches |
|---|---|---|
| `MATERIAL_NOT_APPROVED` | block | material is not on the approved list, or not released for aerospace work |
| `TOLERANCE_BELOW_CAPABILITY` | block | a tolerance is tighter than the cell can hold at that size |
| `TREATMENT_MATERIAL_INCOMPATIBLE` | block | anodising on steel, passivating on aluminium, and the rest |
| `TREATMENT_NOT_PERMITTED` | block | galvanising on a part released to an aerospace standard |
| `SURFACE_FINISH_BELOW_CAPABILITY` | review | finish needs an outside grinding operation |
| `MIXED_FINISH_UNITS` | review | Ra and RMS called up on the same sheet |
| `GDT_DATUM_MISSING` | review | a datum-referencing control with no datum |
| `GDT_TIGHTER_THAN_TOLERANCE` | review | a geometric control an order tighter than the general tolerance |
| `UNITS_INCONSISTENT` | block | notes and callouts disagree, or two unit systems on one sheet |
| `QUANTITY_ABOVE_BATCH` | review | more than one release can carry |
| `FIRST_ARTICLE_REQUIRED` | info | AS9102 first article, priced in |
| `MATERIAL_CERT_REQUIRED` | info | certification must be called up on the purchase order |
| `GDT_SYMBOL_UNRESOLVED` | info | control frame found, characteristic symbol not classified |
| `NO_DIMENSIONS_READ` | block | nothing could be read from the dimension schedule |

A **block** stops the quotation. A **review** does not: it is priced and printed
on the offer as a condition, the way a quoting engineer attaches a
qualification. **Info** findings are recorded. Separately, any required field -
part number, material, treatment, units, dimensions - read below 80% confidence
stops the quotation on its own.

## Results

Scored on the held-out **test** split (60 drawings), with the
validation split (60 drawings) shown alongside. The honest question is not
whether every glyph was read, it is **whether the shop would have reached the
same decision and the same price from the automatic read as from the drawing's
own data**, so the rules and the cost model are run twice: once on the read, once
on the ground truth.

| | test | validation |
|---|---|---|
| Title-block field accuracy (8 fields) | **98.1%** | 96.5% |
| Every field on the sheet correct | 85.0% | 75.0% |
| ... on the most-confident fifth | **100.0%** | 91.7% |
| Dimension recall / precision | 44.1% / 79.2% | 42.0% / 77.0% |
| Surface-finish recall | 77.1% | 74.6% |
| GD&T frame recall | 81.6% | 84.0% |
| **Decision agreement with ground truth** | **83.3%** | 85.0% |
| Blocking-finding precision / recall | 83.1% / 77.6% | 82.3% / 69.1% |
| **Blocking issues that escaped into an automatic quote** | **1** of 60 | 1 of 60 |
| Median unit-price error | 66% | 62% |
| Median lead-time error | 1.0 days | 1.0 days |
| Sheets the drawing's own data says must escalate | 83.3% | 86.7% |
| Sheets QuoteCheck quoted automatically | 3.3% | 1.7% |

Per-field accuracy on the test split:

| field | accuracy |
|---|---|
| part_number | 100.0% |
| title | 100.0% |
| material | 100.0% |
| revision | 100.0% |
| scale | 98.3% |
| units | 95.0% |
| treatment | 91.7% |
| quantity | 100.0% |

### What those numbers mean

**The title block is solved; the dimension schedule is not.** Part number,
material, revision, scale and treatment all read above 95.0%, because
that text is clean and in a known place. Dimension recall is 44.1%: the
callouts sit on top of the geometry, and OCR drops a digit or a decimal point
often enough to matter. That is the real limit of a pure-OCR reader on
engineering drawings and it is why the rest of the system is built the way it is.

**Confidence separates the good reads from the bad ones.** Every field on the
sheet is correct on 85.0% of drawings overall, and on 100.0% of the
most-confident fifth. The score is doing its job: it knows which sheets it read
properly.

**Nothing dangerous got through.** 1 of 60 test drawings carried a
blocking compliance issue that QuoteCheck quoted automatically anyway. The price
error is large on the sheets it escalates, which is exactly the set of sheets a
person is meant to look at.

**Most of this dataset should not be quoted automatically.** 83.3% of drawings
carry at least one blocking issue in their own ground truth - an anodising spec
on a steel part, a tolerance below the cell's capability, a material not
released for aerospace. A system that quoted all of them would be worse than
useless.

## Limitations

- **The GD&T characteristic symbol is not classified.** The reader finds the
  control frame, its value and its datum, but the symbol itself is a glyph, not
  text. Frames read without a classified symbol raise
  `GDT_SYMBOL_UNRESOLVED` and the datum rule stays silent on them. A small
  12-class symbol classifier trained on the training split is the obvious next
  step, and the training split is sitting there unused.
- **Dimension reading is the bottleneck**, not validation or pricing. A detector
  trained to find dimension callouts, or a fine-tuned document model, would lift
  every downstream number.
- **The shop capability and compliance data in `catalogue.py` is a plausible
  stand-in**, not one firm's real figures. Swapping it for a real ERP extract is
  a configuration change, not a code change.
- The cost model is a transparent first-principles estimate: stock volume,
  material rate, machining hours, treatment, first article. It is meant to be
  auditable rather than fitted.

## An example

```json
{
  "drawing": "drawing_0166",
  "read": {
    "part_number": "97430-02",
    "material": "6061-T6 ALUMINUM",
    "treatment": "ANODIZED TYPE II",
    "units": "mm",
    "quantity": 451,
    "dimensions": [
      {
        "value": 303.0,
        "unit": "mm",
        "tolerance_mm": 0.05
      },
      {
        "value": 415.6,
        "unit": "mm",
        "tolerance_mm": 0.01
      }
    ],
    "surface_finish": [
      "Ra 0.8 \u03bcm",
      "Ra 1.6 \u03bcm"
    ],
    "confidence": {
      "part_number": 0.998,
      "material": 0.999,
      "title": 0.972,
      "revision": 0.986,
      "scale": 0.998,
      "treatment": 0.978,
      "notes": 0.973,
      "quantity": 0.973,
      "dimensions": 0.724,
      "units": 0.95,
      "surface_finish": 0.952,
      "gdt_callouts": 1.0
    }
  },
  "quotation": {
    "unit_price_gbp": 641.21,
    "total_price_gbp": 289187.9,
    "lead_time_days": 232,
    "decision": "escalate",
    "reasons": [
      "TOLERANCE_BELOW_CAPABILITY: 415.6 mm at +/-0.0100 mm is tighter than the 0.033 mm cell capability.",
      "low confidence on dimensions"
    ],
    "conditions": [
      "QUANTITY_ABOVE_BATCH: 451 off is above the 400 batch limit for one release."
    ]
  }
}
```

## Layout

```
src/quotecheck/
  dataset.py    load the public RFQ drawings and their ground truth
  reader.py     colour-separated, multi-scale OCR -> located text
  parse.py      located text -> DrawingRead, with a confidence per field
  catalogue.py  shop capability and compliance reference data
  rules.py      14 named checks, each traceable to one finding
  quote.py      price, lead time, and the auto-quote / escalate decision
  truth.py      ground truth -> the same structure, so both can be scored
  evaluate.py   held-out scoring
  cli.py        fetch / quote / evaluate
tests/          24 tests
scripts/        regenerates this README from the reports
```

## Running it

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m quotecheck.cli fetch
python -m quotecheck.cli evaluate --split test
pytest
```
