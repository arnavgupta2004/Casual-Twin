# CausalTwin — SNH'26 presentation: production notes

## Deliverables

| File | What it is |
|---|---|
| `CausalTwin_SNH26_Presentation.pptx` | The editable deck: 12 slides, 16:9 (13.333 × 7.5 in), with speaker notes on every slide and PowerPoint sections that match the official template order |
| `CausalTwin_SNH26_Presentation.pdf` | The same deck exported to PDF by Microsoft PowerPoint for Mac |
| `presenter_notes.md` | For each slide: title, takeaway, spoken text, technical detail, duration and transition. About 7 min 25 s in total |
| `judge_questions.md` | 18 likely judge questions with answers drawn from the repository |
| `slide_content.md` | The on-slide text, extracted from the built PPTX |
| `claim_audit.md` | Every claim on the slides with its value, source path and qualification |
| `source/` | Everything needed to rebuild the deck (see *Rebuilding*) |

## Structure

The deck follows the official order:

| Section | Slides |
|---|---|
| 01 Basic Information | 1 (title slide with the official fields) |
| 02 Problem & Context | 2–3 |
| 03 Solution Overview | 4–5 |
| 04 Track-Specific Guidance (AI) | 6–7 |
| 05 Impact & Demo Summary | 8–10 |
| AI Track Checklist | 11–12 (items A–E and F–J) |

Each part is a named section in PowerPoint (View → Sections), so the order can be checked in the slide sorter.

**Project ID.** No Project ID was found in any document provided. The field shows `[PROJECT ID — TO BE FILLED]` in amber. The SNH confirmation carries a *Registration* ID, SNH-6LB9DYSW. It is shown on its own labelled line and is not presented as the Project ID. Replace the placeholder on slide 1 before submitting.

## How it was made

**AI-assisted production.** The deck, notes and documents were produced with an AI coding assistant, working under the project owner's direction and from the project's own documents and live deployment. CausalTwin itself uses no LLM. The assistant was a tool for producing the presentation only.

1. **Generator.** `source/build_deck.js` uses pptxgenjs 3.12 and writes every slide as native, editable PowerPoint objects: text boxes, shapes, tables and one native bar chart (slide 8). The only picture is the console screenshot on slide 10. The deck uses two slide layouts (`CT_TITLE` and `CT_CONTENT`), with the footer, provenance line and slide number on the layout. Slide titles are real title placeholders, so they show up in the outline and to screen readers. Speaker notes come from `source/notes.js`, which also generates `presenter_notes.md` through `source/write_notes_md.js`. The notes in the deck and in the markdown therefore cannot drift apart.
2. **Screenshots.** `source/capture_ui.mjs` drives headless Chrome with playwright-core against the public deployment (https://causal-twin.onrender.com) at 1440 × 900, device pixel ratio 2. It clicks through the real console (Decision Console → Known scenario → Cooling blockage → Run) and saves element screenshots to `source/ui/`. Slide 10 uses `known_alternatives_crop.png`: the top-left 1040 × 1090 px of `known_alternatives.png`, which keeps the first five columns of the ranked alternatives table (rank, action, status, estimated ARR, decision LB) and all seven action rows. Nothing in a screenshot was edited, redrawn or composited. The other captures in `source/ui/` were taken in the same run and are kept for reference; they are not used on the slides.
3. **Chart.** Slide 8 is a native stacked bar chart, so a reviewer can open its data in PowerPoint. Its values are the seven confirmatory ARRs from `docs/optimization_artifacts/action_effects_confirmatory.csv`. Each value is written into its category label, so the three near-zero bars stay readable.
4. **Validation.** The PPTX passes the pptx skill's `validate.py` (schema, relationships, content types, charts). Folder entries are removed from the ZIP after writing, because some cloud services fail to open archives that contain them.

## Design

- **Palette.** Dark graphite background (`0B0F14`) with panels (`111820`), cyan (`38BDF8`) for structure and links, amber (`F5B942`) for uncertainty, caveats and the Project ID placeholder, red (`F26464`) for harm and green (`34D399`) for benefit. Colour always comes with a label, so meaning never depends on colour alone.
- **Fonts.** The brief asked for Inter and JetBrains Mono. Neither ships with PowerPoint, and neither was installed on the build machine, so a judge opening the PPTX would have seen a silent substitution with different widths and possible overflow. The deck therefore uses **Arial** for text and **Consolas** for numbers and identifiers. Both ship with Microsoft Office, and the render checked below is what the judge will see. To switch to Inter and JetBrains Mono, change `SANS` and `MONO` in `build_deck.js`, rebuild and re-check every slide for overflow.
- **Provenance.** The footer of every content slide reads *All results: synthetic structural causal model, not real-equipment data*.

## QC performed

| Check | Result |
|---|---|
| Schema validation (`validate.py`) | Passed |
| Opens in PowerPoint | Yes. Microsoft PowerPoint for Mac opened the final PPTX and exported the PDF from it through AppleScript |
| Render | The PowerPoint-exported PDF was rasterised page by page with macOS PDFKit at 2× (`build/png/slide-NN.png`) |
| Visual inspection | All 12 slides were inspected at full resolution, plus a 3 × 4 contact sheet (`build/contact_sheet.png`). The first render showed six problems: two titles wrapping into content, centred titles, an orphaned word on slide 1, an overflowing card on slide 3, colliding statistics on slide 7, chart labels over the negative bars on slide 8, and an unreadably small screenshot on slide 10. All were fixed and every slide was re-rendered and inspected again |
| Section order | 01 → 02 → 03 → 04 → 05 → AI Track Checklist, matching the template; checked in the extracted text and the contact sheet |
| Links | Hyperlinks on slides 1 and 10 point to https://causal-twin.onrender.com and https://github.com/arnavgupta2004/Casual-Twin |
| Banned phrases | None present in the deck, notes or documents (searched case-insensitively) |
| Claims | Every number is traced in `claim_audit.md` |
| Speaking time | 7 min 25 s from the per-slide durations, inside the 6–8 minute target |

**Not checked:** the deck was not opened in Google Slides or Keynote, and the speaker notes were not rehearsed aloud against a timer.

## Rebuilding

```bash
# from submission/presentation/source
npm install                                   # pptxgenjs, jszip
node capture_ui.mjs                           # only to re-capture screenshots; needs ../../video/source/recorder/node_modules
node build_deck.js ../CausalTwin_SNH26_Presentation.pptx
node write_notes_md.js                        # regenerates ../presenter_notes.md
```

To make the PDF, open the PPTX in PowerPoint and use File → Save As → PDF, or export it from any Office installation.
