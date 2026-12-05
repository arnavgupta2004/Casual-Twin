# CausalTwin — *The Wrong Fix*: production notes

## Deliverables

| File | What it is |
|---|---|
| `final_video.mp4` | The film: 4:20.9, 1920×1080, 30 fps, H.264 High (yuv420p, BT.709, TV range), AAC‑LC 256 kb/s 48 kHz stereo, faststart. Captions are burned in. |
| `subtitles.srt` | The same 55 captions as a sidecar file. |
| `voiceover.wav` | The narration alone, placed on the film timeline (48 kHz, 16‑bit, mono, 4:20.9). |
| `voiceover_script.md` | The final narration with timecodes. |
| `storyboard.md` | Scene by scene: picture, data source and sound. |
| `source/` | Everything needed to rebuild the film (see *Rebuilding* below). |
| `source/assets/voice_options/` | Four voice auditions: A `am_michael` (used), B `bm_george`, C `am_fenrir`, D a 60/40 blend of michael and george. |
| `source/assets/qc_*.{jpg,png}` | QC contact sheet (one frame every 5 s) and the waveform and spectrogram of the final mix. |

## How it was made

**AI-assisted production.** The script, storyboard, motion graphics, music, sound design, edit and QC were produced with an AI coding assistant working under the project owner's direction. The narration is a synthetic text-to-speech voice. No human voice actor was used, and no real person's voice was cloned.

1. **Model data** (`source/scripts/export_model_data.py`). This script runs the project's own `DigitalTwin`. It simulates 8 paired COOLING_BLOCKAGE episodes (seed 9191, 720 steps, onset at step 360) three ways: baseline, `COOLANT_COMMAND_100` and `CLEAN_EXCHANGER`. It also takes a 1,400-point pooled observational sample. Graph, benchmark and per-episode effect numbers are read from the committed evidence artifacts; none are recomputed.
2. **Product footage** (`source/recorder/record.mjs`). Headless Chrome was driven by `playwright-core` against the **public deployment** (https://causal-twin.onrender.com), and frames were captured with the Chrome DevTools screencast. The cursor and click ripple are drawn into the page by the recorder, because headless Chrome draws no cursor. Three takes were recorded: the known blockage, robust / weighted / normal, and telemetry. The recorder logs a marker per beat and the on-screen box of every element that gets a callout. The application code was not changed. The footage carries the label *Recorded from live deployment*: it is a recording, not a live demonstration.
3. **Narration** (`source/scripts/tts.py`). Kokoro‑82M (hexgrad, Apache‑2.0) ran locally and offline from the Hugging Face cache, with voice `am_michael` at speed 1.0. Numbers are spelled out in the TTS text, and "CausalTwin" has a phoneme hint. The text-processing library (misaki) downloaded the spaCy `en_core_web_sm` 3.8.0 model once. No cloud TTS or other external AI service was used.
4. **Edit decision list** (`source/scripts/build_timeline.py`). Scene lengths follow the measured narration. Footage cuts are tied to the recorded markers. Each callout box is shown only while the recorded page is pixel-consistent with the moment the box was measured (zero-mean normalised cross-correlation > 0.6), so a callout never sits on a scrolled page. This script also writes the SRT.
5. **Picture** (`source/engine/`). A deterministic Canvas 2D renderer draws each frame as a pure function of time: motion graphics, footage window, camera moves, callouts, captions and transitions. `source/recorder/render.mjs` renders it in 6 parallel headless Chrome workers and pipes the frames into libx264.
6. **Music and SFX** (`source/scripts/audio.py`). Both are original and synthesised in NumPy/SciPy: pads, plucks, bass, kick, hats, a drone, filtered-noise sweeps, chimes and impacts, through a convolution reverb. No samples or third-party music were used. The score follows the story (D minor, 96 BPM): a tense hook, a cold problem section, a lift at the introduction, a steady method section, a groove under the demo, a drop at the wrong fix, then resolution and an open D chord at the close. SFX are placed on cue points the scenes export. The music is ducked about 8 dB under speech by an envelope follower.
7. **Master.** The mix goes through `acompressor` (−20 dB, 2.5:1), +9.9 dB gain and a 4× oversampled `alimiter`. The result is −13.9 LUFS integrated, −1.7 dBTP true peak and LRA 2.3 LU.

## Accuracy

Every number on screen comes from the model, the committed evidence or the live console.

| Claim in the film | Source |
|---|---|
| Spearman ≈ +0.98 between coolant command and outlet temperature | Phase 3 pooled association (+0.982); the scatter is a 1,400-point pooled sample |
| Clean exchanger under blockage: ARR 0.422, LB 0.385, envelope [0.4033, 0.4403], n = 400, seed 9191, conditional, reliability reduced | Confirmatory evidence; identical in the live console |
| Forced coolant 100 %: outlet 55.35 → 51.17 °C, pressure 2.907 → 4.279 bar, risk 0.4332 → 0.6470, ARR −0.2137, rejected as harmful | `action_variable_effects` in the confirmatory evidence; identical in the live console |
| Robust (blockage + pump degradation): clean exchanger, worst case pump degradation, LB +0.0025 | Live console |
| Weighted 0.6 / 0.4: expected LB +0.2321 | Live console; the probabilities are operator-supplied and labelled illustrative |
| Normal operation: no action supported | Live console |
| Discovery benchmark: lag 0 precision 0.55 / recall 0.89, lag 1 precision 0.19 / recall 0.91, 5 of 17 found links correctly oriented | Phase 2 benchmark (seed 42, 50 episodes per scenario) |
| 302 backend tests, 53 frontend tests, 8/8 live checks | Repository test suites and the live smoke test |

**Safeguards kept on screen and in the narration:**

- Everything is labelled **synthetic**.
- The 3 bar line is called a *model reference, not a certified safety limit*.
- The recommendation is shown as **conditional**.
- Probabilities are **operator-supplied, not inferred**.
- The film makes no claim of automatic fault diagnosis, global optimality, real-equipment validation or real-world benefit.
- There are no customers or testimonials.

**Representative episode.** The single trajectory animated in the hook and the close is episode 4 of the 8 simulated. The quoted magnitudes are 400-episode means and are labelled as such.

## QC performed

| Check | Result |
|---|---|
| ffprobe | h264 High, 1920×1080, 30/1 fps, yuv420p (TV range, BT.709), 7,826 frames; AAC 48 kHz stereo; duration 260.90 s |
| Duration | 4:20.9 (target 4:10–4:30; limit 5:00) |
| `blackdetect` (0.3 s, pix_th 0.06) | no black segments detected |
| `freezedetect` (≥ 3 s) | two intended holds: the evidence histogram at 2:13 and the pressure warning at 3:13 |
| Loudness | −13.9 LUFS integrated, −1.7 dBTP, no NaN or Inf samples |
| Visual review | stills from all 11 scenes were inspected during the edit (callout placement, label overlap, numbers), plus the full-film contact sheet and full-resolution frames of the final encode |
| Narration pace | 128 words per minute while speaking, slightly under the 130–145 target, chosen for clarity on numbers |

**Limitation:** the audio was checked by measurement and by inspecting the waveform and spectrogram, not by listening. In particular, the pronunciation of "CausalTwin", "PCMCI+" and spoken decimals, and the music-to-voice balance by ear, should be confirmed by a human listen before submission.

## Rebuilding

```bash
# from submission/video/source/scripts (project venv for model data and the timeline; a venv with kokoro for TTS)
python export_model_data.py                       # run with backend/ as the working directory
python tts.py lines am_michael 1.0 ../../build/vo/am_michael
python build_timeline.py ../../build/vo/am_michael
node ../recorder/record.mjs ../../build/takes     # only if the footage must be re-recorded
node ../recorder/render.mjs ../../build/render --workers 6
python audio.py ../../build/render/cues.json ../../build/audio
```

To change the voice, run `tts.py lines <voice>` with `bm_george`, `am_fenrir` or a blend such as `"am_michael:0.6+bm_george:0.4"`. Then rerun `build_timeline.py`, the render, `audio.py` and the mux. Scene pacing adapts to the new line lengths. The auditions in `source/assets/voice_options/` were synthesised from the narration before its final wording edits, so they are voice samples, not exact excerpts.
