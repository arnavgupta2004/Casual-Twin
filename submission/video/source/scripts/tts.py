"""Synthesise the narration with Kokoro-82M (local, open-weight, Apache-2.0), line by line.

    python tts.py lines  <voice> <speed> <out_dir>        # every narration line -> wav + durations.json
    python tts.py sample <voice> <speed> <out_wav>        # one audition passage for voice selection

<voice> is a Kokoro voice id (e.g. am_michael, bm_george, am_fenrir) or a blend "am_michael:0.6+bm_george:0.4".
Runs fully offline from the local Hugging Face cache; no network service is used.
"""
import json
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
import torch
from kokoro import KModel, KPipeline

SR = 24000
HERE = Path(__file__).resolve().parent
NARRATION = json.loads((HERE.parent / "data" / "narration.json").read_text())
REPO_ID = "hexgrad/Kokoro-82M"

_model = KModel(repo_id=REPO_ID).eval()
_pipes: dict[str, KPipeline] = {}


def pipe(lang: str) -> KPipeline:
    if lang not in _pipes:
        _pipes[lang] = KPipeline(lang_code=lang, repo_id=REPO_ID, model=_model)
    return _pipes[lang]


def voice_pack(spec: str):
    parts = [p.split(":") for p in spec.split("+")]
    lang = parts[0][0][0]  # 'a' = American English, 'b' = British English
    if len(parts) == 1:
        return lang, parts[0][0]
    packs = [pipe(lang).load_voice(name) * float(w) for name, w in parts]
    return lang, torch.stack(packs).sum(0)


def synth(text: str, spec: str, speed: float) -> np.ndarray:
    lang, voice = voice_pack(spec)
    chunks = [r.audio.numpy() for r in pipe(lang)(text, voice=voice, speed=speed) if r.audio is not None]
    audio = np.concatenate(chunks)
    # trim leading/trailing near-silence, keep 40 ms of air
    env = np.abs(audio) > 0.006
    if env.any():
        i0, i1 = np.argmax(env), len(env) - np.argmax(env[::-1])
        audio = audio[max(0, i0 - int(0.04 * SR)): min(len(audio), i1 + int(0.06 * SR))]
    return audio.astype(np.float32)


def main() -> None:
    mode, spec, speed, out = sys.argv[1], sys.argv[2], float(sys.argv[3]), Path(sys.argv[4])
    if mode == "sample":
        s = {x["id"]: x for x in NARRATION["scenes"]}
        passage = [s["s01_hook"]["lines"][0], s["s01_hook"]["lines"][2], s["s05_turn"]["lines"][1], s["s05_turn"]["lines"][3],
                   s["s07_demo"]["lines"][2], s["s11_close"]["lines"][0], s["s11_close"]["lines"][1]]
        gap = np.zeros(int(0.45 * SR), np.float32)
        audio = np.concatenate([np.concatenate([synth(x["tts"], spec, speed), gap]) for x in passage])
        out.parent.mkdir(parents=True, exist_ok=True)
        sf.write(out, audio, SR, subtype="PCM_16")
        print(f"{out}  {len(audio) / SR:.1f}s")
        return
    out.mkdir(parents=True, exist_ok=True)
    meta = {"voice": spec, "speed": speed, "sample_rate": SR, "engine": "Kokoro-82M (hexgrad, Apache-2.0), local", "scenes": []}
    words = secs = 0.0
    for sc in NARRATION["scenes"]:
        lines = []
        for i, ln in enumerate(sc["lines"]):
            a = synth(ln["tts"], spec, speed)
            f = out / f"{sc['id']}_{i:02d}.wav"
            sf.write(f, a, SR, subtype="PCM_16")
            d = len(a) / SR
            lines.append({"file": f.name, "text": ln["text"], "duration": round(d, 3)})
            words += len(ln["text"].split()); secs += d
        meta["scenes"].append({"id": sc["id"], "lines": lines})
        print(sc["id"], [l["duration"] for l in lines])
    meta["total_speech_s"] = round(secs, 2)
    meta["words"] = int(words)
    meta["wpm_while_speaking"] = round(words / secs * 60, 1)
    (out / "durations.json").write_text(json.dumps(meta, indent=1))
    print(f"speech {secs:.1f}s, {int(words)} words, {words / secs * 60:.0f} wpm while speaking")


if __name__ == "__main__":
    main()
