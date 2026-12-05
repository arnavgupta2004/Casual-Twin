# CausalTwin — SNH'26 presentation: production notes

## Deliverables

| File | What it is |
|---|---|
| `CausalTwin_SNH26_Presentation.pptx` | The editable deck: 12 slides, 16:9 (13.333 × 7.5 in), with speaker notes on every slide and PowerPoint sections that match the official template order |
| `CausalTwin_SNH26_Presentation.pdf` | The same deck exported to PDF by Microsoft PowerPoint for Mac |
| `presenter_notes.md` | For each slide: title, takeaway, spoken text, technical detail, qualifications, duration and transition. About 7 min 10 s in total |
| `judge_questions.md` | 18 likely judge questions with answers drawn from the repository |
| `slide_content.md` | The on-slide text, extracted from the built PPTX |
| `claim_audit.md` | Every claim on the slides with its value, source path and qualification |
| `source/` | Everything needed to rebuild the deck (see *Rebuilding*) |
| `../../archive/presentation_v1/` | Backup of version 1 (PPTX, PDF, contact sheet, generator), outside the submission folder |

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

**Project ID.** The official SNH confirmation PDF was checked again. Its only identifier is "REGISTRATION ID SNH-6LB9DYSW" (Track AI, issued 13 Oct 2026, "Your seat is locked under SNH-6LB9DYSW"); it lists no separate Project ID. Slide 1 therefore labels the field **Project / Registration ID**, shows SNH-6LB9DYSW, and adds the note "Registration ID from the official SNH confirmation, which lists no separate Project ID." No placeholder remains. If SNH later issues a distinct Project ID, change the `field(...)` call for slide 1 in `build_deck.js` and rebuild.

## Version 2: refinement

Version 2 rewrites every slide for a five-second read: about 70% visual and 30% text. Detail moved into the speaker notes, which now carry the full technical explanation, numerical context, qualifications and a transition for every slide. No result changed, no claim was added and every limitation is still stated.

- **Visible text:** 2,084 → 1,467 words, a 30% cut (counted with `slide_text.py`, notes and the repeated footer excluded). Slide 1 holds the required official fields and slide 2 the verbatim problem statement, so the cut on the other slides is larger (for example slide 3: 137 → 84, slide 6: 142 → 78).
- **Type:** body text is 16–19 pt on most slides; rewriting, not shrinking, was used to make text fit. Smaller type is kept only for footnotes, checklist table detail (15 pt), captions and the verbatim problem statement on slide 2 (15 pt).

| Slide | Version 2 change |
|---|---|
| 1 | Project / Registration ID resolved (see above); two hero numbers, +0.422 and −0.214; official fields in one panel; live and code links |
| 2 | Verbatim problem statement beside a wrong-fix flow (cooling blockage → force coolant to 100%) and three before/after tiles: temperature falls, pressure rises above 3.0 bar, risk rises by 0.214 |
| 3 | Five stakeholder cards, one short question each; SNH-AI-01 mapped to discover / evaluate / recommend |
| 4 | Five-phase pipeline, three items per phase plus one italic line |
| 5 | Four technology groups; seven large metrics; note that test counts are software evidence, not model accuracy |
| 6 | Feedback-loop diagram; observed ρ +0.98 against intervened −22.4 °C; five-stage strip |
| 7 | Six cards, each with a one-line function, one metric and its qualification; the edge audit now shows 43 / 131 supported tests |
| 8 | Native chart kept; hero numbers enlarged, with their decision status |
| 9 | Four implemented differentiators; nine limits folded into four groups; future work in a separate box |
| 10 | Four demo steps; larger screenshot that now includes the reliability and harm-evidence columns; both URLs |
| 11 | Checklist A–E condensed |
| 12 | Checklist F–J condensed; latency as a readable table of both smoke-test runs; cold-start note |

## How it was made

**AI-assisted production.** The deck, notes and documents were produced with an AI coding assistant, working under the project owner's direction and from the project's own documents and live deployment. CausalTwin itself uses no LLM. The assistant was a tool for producing the presentation only.

1. **Generator.** `source/build_deck.js` uses pptxgenjs 3.12 and writes every slide as native, editable PowerPoint objects: text boxes, shapes, tables and one native bar chart (slide 8). The only picture is the console screenshot on slide 10. The deck uses two slide layouts (`CT_TITLE` and `CT_CONTENT`), with the footer, provenance line and slide number on the layout. Slide titles are real title placeholders, so they show up in the outline and to screen readers. Speaker notes come from `source/notes.js`, which also generates `presenter_notes.md` through `source/write_notes_md.js`. The notes in the deck and in the markdown therefore cannot drift apart.
2. **Screenshots.** `source/capture_ui.mjs` drives headless Chrome with playwright-core against the public deployment (https://causal-twin.onrender.com) at 1440 × 900, device pixel ratio 2. It clicks through the real console (Decision Console → Known scenario → Cooling blockage → Run) and saves element screenshots to `source/ui/`. Slide 10 uses `known_alternatives_wide.png`: the top-left 1460 × 1090 px of `known_alternatives.png`, which keeps seven columns of the ranked alternatives table (rank, action, status, estimated ARR, decision LB, reliability, harm evidence) and all seven action rows. (Version 1 used the narrower `known_alternatives_crop.png`, which is kept.) Nothing in a screenshot was edited, redrawn or composited. The other captures in `source/ui/` were taken in the same run and are kept for reference; they are not used on the slides.
3. **Chart.** Slide 8 is a native stacked bar chart, so a reviewer can open its data in PowerPoint. Its values are the seven confirmatory ARRs from `docs/optimization_artifacts/action_effects_confirmatory.csv`. Each value is written into its category label, so the three near-zero bars stay readable.
4. **Validation.** The PPTX passes the pptx skill's `validate.py` (schema, relationships, content types, charts). Folder entries are removed from the ZIP after writing, because some cloud services fail to open archives that contain them.

## Design

- **Palette.** Dark graphite background (`0B0F14`) with panels (`111820`), cyan (`38BDF8`) for structure and links, amber (`F5B942`) for uncertainty and caveats, red (`F26464`) for harm and green (`34D399`) for benefit. Colour always comes with a label, so meaning never depends on colour alone.
- **Fonts.** The brief asked for Inter and JetBrains Mono. Neither ships with PowerPoint, and neither was installed on the build machine, so a judge opening the PPTX would have seen a silent substitution with different widths and possible overflow. The deck therefore uses **Arial** for text and **Consolas** for numbers and identifiers. Both ship with Microsoft Office, and the render checked below is what the judge will see. To switch to Inter and JetBrains Mono, change `SANS` and `MONO` in `build_deck.js`, rebuild and re-check every slide for overflow.
- **Provenance.** The footer of every content slide reads *All results: synthetic structural causal model, not real-equipment data*.

## QC performed

| Check | Result |
|---|---|
| Schema validation (`validate.py`) | Passed |
| Opens in PowerPoint | Yes. Microsoft PowerPoint for Mac opened the final PPTX and exported the PDF from it through AppleScript |
| Render | The PowerPoint-exported PDF was rasterised page by page with macOS PDFKit at 2× (`build/png/slide-NN.png`, not committed) |
| Visual inspection (version 2) | All 12 slides were inspected at full resolution over four render passes, plus a 3 × 4 contact sheet (`build/contact_sheet.png`). Problems found and fixed: the slide 1 field panel overflowed; a chip overflowed and a verdict wrapped on slide 2; "Recommend" broke mid-word on slide 3; phase names split mid-word, the italic lines collided, an item touched its box edge and a caption wrapped on slide 4; a node label overflowed on slide 6; a card title and subtitle wrapped on slide 7; limit headings overlapped and the future-work line wrapped on slide 9; both checklist tables overflowed on slides 11–12. The final PPTX was then exported again and its pages compared byte for byte with the last inspected render: identical |
| Section order | 01 → 02 → 03 → 04 → 05 → AI Track Checklist, matching the template; checked in the extracted text and the contact sheet |
| Editability | Every slide is native text, shapes, tables and one native chart; the only picture is the slide 10 screenshot. Nothing was flattened into an image |
| Links | Hyperlinks on slides 1 and 10 point to https://causal-twin.onrender.com and https://github.com/arnavgupta2004/Casual-Twin |
| Banned phrases | None present in the deck, notes or documents (searched case-insensitively) |
| Claims | Every number is traced in `claim_audit.md` |
| Speaking time | 7 min 10 s from the per-slide durations, inside the 6–8 minute target |
| Backup | Version 1 copied to `archive/presentation_v1/` before anything was replaced |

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
