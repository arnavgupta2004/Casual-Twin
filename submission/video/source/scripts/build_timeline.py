"""Build the film's timeline (edit decision list) and subtitles from measured narration durations.

    python build_timeline.py <vo_dir>      # writes source/data/timeline.json and ../../subtitles.srt

Scene lengths follow the narration: each scene = lead-in + lines (with per-gap pauses) + tail.
Product-footage clips reference recorded markers of the live-console takes, so cuts land on real
interactions rather than guessed offsets.
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data"
VIDEO = HERE.parents[1]
BUILD = VIDEO / "build"
FPS = 30

# lead-in, pauses after each line (except the last), tail; all seconds
PACING = {
    "s01_hook":      {"lead": 0.9, "gaps": [0.8, 0.5], "tail": 3.4},
    "s02_problem":   {"lead": 0.7, "gaps": [0.45, 0.45], "tail": 1.0},
    "s03_intro":     {"lead": 2.0, "gaps": [0.45, 0.5], "tail": 3.4},
    "s04_discovery": {"lead": 0.6, "gaps": [1.0, 0.5, 0.5], "tail": 1.6},
    "s05_turn":      {"lead": 0.6, "gaps": [0.5, 0.6, 0.7], "tail": 2.6},
    "s06_evidence":  {"lead": 0.6, "gaps": [0.5, 0.6], "tail": 2.6},
    "s07_demo":      {"lead": 7.0, "gaps": [1.2, 1.4, 1.0], "tail": 5.2},
    "s08_wrongfix":  {"lead": 0.6, "gaps": [1.1, 1.9, 1.6], "tail": 2.8},
    "s09_scenarios": {"lead": 0.7, "gaps": [0.4, 1.7, 1.5], "tail": 1.6},
    "s10_proof":     {"lead": 0.8, "gaps": [0.5], "tail": 1.4},
    "s11_close":     {"lead": 1.6, "gaps": [0.8], "tail": 3.2},
}
XFADE = {  # transition into the scene: (kind, seconds)
    "s02_problem": ("whip", 0.5), "s03_intro": ("fade", 0.6), "s04_discovery": ("fade", 0.5),
    "s05_turn": ("fade", 0.5), "s06_evidence": ("fade", 0.5), "s07_demo": ("fade", 0.6),
    "s08_wrongfix": ("cut", 0.0), "s09_scenarios": ("fade", 0.4), "s10_proof": ("fade", 0.5),
    "s11_close": ("fade", 0.7),
}


def markers(take: str) -> dict[str, float]:
    m = json.loads((BUILD / "takes" / take / "manifest.json").read_text())
    t0 = m["frames"][0]["t"]
    return {k["label"]: round(k["t"] - t0, 3) for k in m["markers"]} | {"_end": m["frames"][-1]["t"] - t0}


def box_validity(take: str, m: dict, b: dict, t0: float, strip: bool = False) -> list[float]:
    """Source-time window in which the page content under a recorded box is unchanged (no scroll/reflow).

    Boxes are in frame space (CSS px x 1.2); frames are CSS px. A frame counts as matching when its box region correlates
    (zero-mean NCC > 0.6) with the reference frame just after the box was measured."""
    import numpy as np
    from PIL import Image
    fr = m["frames"]
    ts = np.array([f["t"] - t0 for f in fr])
    x0, y0 = int(b["x"] / 1.2) - 6, int(b["y"] / 1.2) - 6
    x1, y1 = int((b["x"] + b["w"]) / 1.2) + 6, int((b["y"] + b["h"]) / 1.2) + 6
    if strip:  # an input being typed into changes; test the static strip just above it instead
        y0, y1 = y0 - 40, y0
    def crop(i):
        im = Image.open(BUILD / "takes" / take / fr[i]["file"]).convert("L")
        x_0, y_0 = max(0, x0), max(0, y0)
        return np.asarray(im.crop((x_0, y_0, min(im.width, x1), min(im.height, y1))), dtype=np.int16)
    tb = b["t"] - t0
    if y0 >= 813 - 10 or x0 >= 1600 - 10:  # measured outside the visible viewport
        return [round(tb, 3), round(tb, 3)]
    ref_i = max(0, int(np.searchsorted(ts, tb + 0.15, side="right")) - 1)  # frame on screen then
    ref = crop(min(ref_i, len(fr) - 1))
    r = ref - ref.mean()
    def ok(i):  # zero-mean normalised cross-correlation: robust to dark backgrounds, sensitive to any shift
        c = crop(i); c = c - c.mean()
        den = np.sqrt((r * r).sum() * (c * c).sum())
        return den > 0 and (r * c).sum() / den > 0.6
    lo = hi = ref_i
    while lo > 0 and ok(lo - 1):
        lo -= 1
    while hi < len(fr) - 1 and ok(hi + 1):
        hi += 1
    # screencast frames only arrive on change: a box still valid at the last frame stays valid
    out = [round(ts[lo], 3), round(ts[hi], 3) if hi < len(fr) - 1 else 1e6]
    if not strip and out[1] - tb < 1.5:
        return box_validity(take, m, b, t0, strip=True)
    return out


def _split(text: str, limit: int = 84) -> list[str]:
    """Split text into chunks of at most `limit` chars, cutting near the middle, preferring commas."""
    if len(text) <= limit:
        return [text]
    mid = len(text) / 2
    cuts = [m.end() for m in re.finditer(r",\s+|\s+(?=(?:and|but|so|because|with|yet|as)\b)", text)]
    cuts = [c for c in cuts if 0.25 * len(text) < c < 0.75 * len(text)] or [m.start() for m in re.finditer(r"\s", text)]
    c = min(cuts, key=lambda k: abs(k - mid))
    return _split(text[:c].strip(), limit) + _split(text[c:].strip(), limit)


def _balance(chunk: str, row: int = 44) -> str:
    if len(chunk) <= row:
        return chunk
    spaces = [m.start() for m in re.finditer(r"\s", chunk)]
    c = min(spaces, key=lambda k: abs(k - len(chunk) / 2))
    return chunk[:c] + "\n" + chunk[c + 1:]


def caption_blocks(text: str, start: float, dur: float) -> list[dict]:
    """Split a narration line into blocks of at most two balanced rows, timed by character share."""
    blocks = []
    for s in re.split(r"(?<=[.?!])\s+", text):
        blocks += [_balance(c) for c in _split(s)]
    total = sum(len(b) for b in blocks)
    out, t = [], start
    for b in blocks:
        d = dur * len(b) / total
        out.append({"start": round(t, 3), "end": round(t + d, 3), "text": b})
        t += d
    return out


def main() -> None:
    vo_dir = Path(sys.argv[1]).resolve()
    vo = json.loads((vo_dir / "durations.json").read_text())
    scenes, captions, t = [], [], 0.0
    for sc in vo["scenes"]:
        p = PACING[sc["id"]]
        x = XFADE.get(sc["id"], ("cut", 0.0))
        start = t - x[1]  # transitions overlap the previous scene's tail
        cur = start + p["lead"]
        lines = []
        for i, ln in enumerate(sc["lines"]):
            lines.append({"file": str(vo_dir / ln["file"]), "text": ln["text"], "start": round(cur - start, 3), "dur": ln["duration"]})
            captions += caption_blocks(ln["text"], cur, ln["duration"])
            cur += ln["duration"] + (p["gaps"][i] if i < len(p["gaps"]) else 0)
        dur = round(cur - start + p["tail"], 3)
        scenes.append({"id": sc["id"], "start": round(start, 3), "dur": dur, "lines": lines, "xfade": {"kind": x[0], "dur": x[1]}})
        t = start + dur

    # product footage: clip = {take, src_in, src_out, at (scene-local start or None = follow), speed, until (hold last frame)}
    m1, m2, m3 = markers("t1_known_blockage"), markers("t2_robust_weighted_normal"), markers("t3_telemetry")
    sid = {s["id"]: s for s in scenes}

    def L(s, i):  # line start (scene-local)
        return sid[s]["lines"][i]["start"]

    def E(s, i):  # line end
        return sid[s]["lines"][i]["start"] + sid[s]["lines"][i]["dur"]

    def end(s):
        return sid[s]["dur"]

    T1, T2, T3 = "t1_known_blockage", "t2_robust_weighted_normal", "t3_telemetry"
    clips = {
        "s03_intro": [{"take": T1, "src_in": m1["start"], "src_out": m1["overview_diagram"] + 1.5, "at": end("s03_intro") - 5.2, "until": end("s03_intro")}],
        "s04_discovery": [{"take": T3, "src_in": m3["start"] + 1.0, "src_out": m3["telemetry_result"] + 2.6, "at": 0.0}],
        "s07_demo": [
            {"take": T1, "src_in": m1["console_open"] - 0.6, "src_out": m1["summary_numbers"], "at": 0.0},
            {"take": T1, "src_in": m1["summary_numbers"], "src_out": m1["alternatives"] - 1.7, "until": E("s07_demo", 3) + 0.4},
            {"take": T1, "src_in": m1["alternatives"] - 1.7, "src_out": m1["coolant100_row"] - 3.2, "until": end("s07_demo")},
        ],
        "s08_wrongfix": [
            {"take": T1, "src_in": m1["coolant100_row"] - 1.4, "src_out": m1["coolant100_row"] + 1.4, "at": 0.0, "until": L("s08_wrongfix", 1) - 0.1},
            # gap: model-number interstitial while "does cool the outlet" is spoken
            {"take": T1, "src_in": m1["pressure_warning"] - 1.0, "src_out": m1["pressure_warning"] + 3.4, "at": L("s08_wrongfix", 2) - 0.3,
                 "until": L("s08_wrongfix", 2) + 4.9},
            {"take": T1, "src_in": m1["chart_coolant100"] - 0.4, "src_out": m1["chart_arr"] + 1.2, "until": L("s08_wrongfix", 3) - 0.1},
            {"take": T1, "src_in": m1["coolant100_expanded"] + 0.3, "src_out": m1["coolant100_expanded"] + 3.4, "until": L("s08_wrongfix", 3) + 3.0},
            {"take": T1, "src_in": m1["alternatives"] + 1.2, "src_out": m1["alternatives"] + 3.0, "until": end("s08_wrongfix")},
        ],
        "s09_scenarios": [
            {"take": T2, "src_in": m2["robust_mode"] - 0.6, "src_out": m2["robust_result"] + 3.4, "at": 0.0, "speed": 1.6},
            {"take": T2, "src_in": m2["weighted_mode"] - 0.3, "src_out": m2["weighted_result"] + 3.2, "speed": 2.4,
                 "freeze": [m2["weighted_probs"] + 0.3, 2.2]},  # hold on the typed 60/40 before the page scrolls
            {"take": T2, "src_in": m2["normal_selected"] - 0.3, "src_out": m2["normal_result"] + 3.6, "speed": 1.5, "until": end("s09_scenarios")},
        ],
    }
    for sc_id, cl in clips.items():
        prev_end = 0.0
        for c in cl:
            c.setdefault("speed", 1.0)
            c["at"] = prev_end if c.get("at") is None else c["at"]
            raw = (c["src_out"] - c["src_in"]) / c["speed"] + (c["freeze"][1] if "freeze" in c else 0)
            c["len"] = round(max(raw, c.pop("until", 0) - c["at"]), 3)
            prev_end = c["at"] + c["len"]
        sid[sc_id]["clips"] = cl

    boxes = {}
    for k in (T1, T2):
        m = json.loads((BUILD / "takes" / k / "manifest.json").read_text())
        t0 = m["frames"][0]["t"]
        boxes[k] = {b["label"]: {**{q: round(b[q], 1) for q in "xywh"}, "t": round(b["t"] - t0, 3), "take": k,
                                 "valid": box_validity(k, m, b, t0)} for b in m.get("boxes", [])}

    total = scenes[-1]["start"] + scenes[-1]["dur"]
    tl = {"fps": FPS, "width": 1920, "height": 1080, "duration": round(total, 3), "frames": round(total * FPS),
          "voice": vo["voice"], "scenes": scenes, "captions": captions,
          "takes": {k: json.loads((BUILD / "takes" / k / "manifest.json").read_text())["frames"] for k in ("t1_known_blockage", "t2_robust_weighted_normal", "t3_telemetry")},
          "markers": {"t1": m1, "t2": m2, "t3": m3}, "boxes": boxes}
    (DATA / "timeline.json").write_text(json.dumps(tl))

    def ts(x: float) -> str:
        ms = round(x * 1000); h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
    srt = "\n".join(f"{i}\n{ts(c['start'])} --> {ts(c['end'])}\n{c['text']}\n" for i, c in enumerate(captions, 1))
    (VIDEO / "subtitles.srt").write_text(srt)
    print(f"duration {total:.2f}s ({int(total // 60)}:{total % 60:05.2f}), {len(captions)} captions")
    for s in scenes:
        print(f"  {s['id']:<15} {s['start']:7.2f}  {s['dur']:6.2f}s  clips={sum(c['len'] for c in s.get('clips', [])):.1f}s")


if __name__ == "__main__":
    main()
