"""Original score, sound design and final mix for the film. Everything is synthesised here with NumPy/SciPy:
no samples, loops or third-party recordings are used.

    python audio.py <cues.json> <out_dir>

Writes <out_dir>/music.wav, sfx.wav, voice.wav (narration on the film timeline) and mix.wav (48 kHz stereo,
music ducked under the voice). Loudness normalisation to -14 LUFS is done afterwards with ffmpeg loudnorm.
"""
import json
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import butter, fftconvolve, resample_poly, sosfilt

SR = 48000
HERE = Path(__file__).resolve().parent
TL = json.loads((HERE.parent / "data" / "timeline.json").read_text())
DUR = TL["duration"]
N = int(DUR * SR) + SR
RNG = np.random.default_rng(20261205)
SC = {s["id"]: s for s in TL["scenes"]}


def t_of(scene: str, frac: float = 0.0) -> float:
    s = SC[scene]
    return s["start"] + frac * s["dur"]


def hz(midi: float) -> float:
    return 440.0 * 2 ** ((midi - 69) / 12)


def lp(x, f, order=2):
    return sosfilt(butter(order, f, "low", fs=SR, output="sos"), x)


def hp(x, f, order=2):
    return sosfilt(butter(order, f, "high", fs=SR, output="sos"), x)


def bp(x, lo, hi, order=2):
    return sosfilt(butter(order, [lo, hi], "band", fs=SR, output="sos"), x)


def adsr(n, a, d, s, r, sr=SR):
    a, d, r = int(a * sr), int(d * sr), int(r * sr)
    sus = max(0, n - a - d - r)
    env = np.concatenate([np.linspace(0, 1, a, False), np.linspace(1, s, d, False), np.full(sus, s), np.linspace(s, 0, r)])
    return np.pad(env, (0, max(0, n - len(env))))[:n]


def add(buf, x, t, gain=1.0):
    i = int(t * SR)
    if i >= len(buf) or i + len(x) <= 0:
        return
    j0 = max(0, -i)
    seg = x[j0: len(buf) - i]
    buf[i + j0: i + j0 + len(seg)] += gain * seg


def tone(f, dur, harmonics=6, detune=0.0, bright=1.0):
    n = int(dur * SR)
    t = np.arange(n) / SR
    out = np.zeros(n)
    for d in ((-detune, 0.0, detune) if detune else (0.0,)):
        ff = f * (1 + d)
        ph = RNG.uniform(0, 2 * np.pi)
        for k in range(1, harmonics + 1):
            if ff * k > SR / 2.2:
                break
            out += np.sin(2 * np.pi * ff * k * t + ph * k) / k ** (1.6 / bright)
    return out / (3 if detune else 1)


# ------------------------------------------------------------------ instruments
def pad(chord, dur, gain=0.16, cutoff=1400, attack=1.6, release=2.0):
    x = sum(tone(hz(m), dur, harmonics=8, detune=0.004) for m in chord)
    x = lp(x, cutoff) * adsr(len(x), attack, 0.5, 0.85, release)
    return gain * x / max(1, len(chord))


def pluck(m, dur=0.9, gain=0.12, bright=1.0):
    x = tone(hz(m), dur, harmonics=5, bright=bright)
    env = np.exp(-np.arange(len(x)) / SR * 5.5) * adsr(len(x), 0.004, 0.0, 1.0, 0.05)
    return gain * lp(x * env, 4200)


def bass(m, dur, gain=0.22):
    n = int(dur * SR)
    t = np.arange(n) / SR
    x = np.sin(2 * np.pi * hz(m) * t) + 0.25 * np.sin(4 * np.pi * hz(m) * t)
    return gain * np.tanh(1.4 * x) * adsr(n, 0.01, 0.15, 0.7, 0.12)


def kick(gain=0.5, low=46):
    n = int(0.45 * SR)
    t = np.arange(n) / SR
    f = low + 90 * np.exp(-t * 28)
    return gain * np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 7.5)


def hat(gain=0.05):
    n = int(0.06 * SR)
    return gain * hp(RNG.normal(size=n), 7000) * np.exp(-np.arange(n) / SR * 70)


def drone(f, dur, gain=0.12):
    n = int(dur * SR)
    t = np.arange(n) / SR
    lfo = 1 + 0.004 * np.sin(2 * np.pi * 0.11 * t)
    x = np.sin(2 * np.pi * f * np.cumsum(lfo) / SR) + 0.5 * np.sin(2 * np.pi * 2.003 * f * t) + 0.2 * np.sin(2 * np.pi * 3.01 * f * t)
    return gain * x * adsr(n, 2.5, 0.0, 1.0, 2.5)


def reverb(x, secs=2.6, mix=0.28):
    n = int(secs * SR)
    ir = RNG.normal(size=n) * np.exp(-np.arange(n) / SR * (6.9 / secs))
    ir = lp(ir, 5000)
    ir /= np.sqrt((ir ** 2).sum())
    wet = fftconvolve(x, ir)[: len(x)]
    return (1 - mix) * x + mix * wet


# ------------------------------------------------------------------ score
BEAT = 60 / 96
BAR = 4 * BEAT
Dm, Bb, F, C, Gm, A = [50, 53, 57, 62], [46, 50, 53, 58], [41, 45, 48, 53], [48, 52, 55, 60], [43, 46, 50, 55], [45, 49, 52, 57]
ROOT = {id(Dm): 38, id(Bb): 34, id(F): 41, id(C): 36, id(Gm): 31, id(A): 33}


def progression(buf, start, end, chords, *, pad_gain=0.14, arp=0.0, bass_gain=0.0, kick_gain=0.0, hats=0.0, cutoff=1300):
    t, i = start, 0
    while t < end - 0.5:
        ch = chords[i % len(chords)]
        d = min(2 * BAR, end - t)
        add(buf, pad(ch, d + 1.5, gain=pad_gain, cutoff=cutoff), t)
        if bass_gain:
            for b in range(int(d / BEAT)):
                if b % 2 == 0:
                    add(buf, bass(ROOT[id(ch)], BEAT * 1.6, gain=bass_gain), t + b * BEAT)
        if arp:
            pat = [ch[0] + 12, ch[1] + 12, ch[2] + 12, ch[3] + 12, ch[2] + 12, ch[1] + 12]
            for k in range(int(d / (BEAT / 2))):
                add(buf, pluck(pat[k % len(pat)], gain=arp * (0.8 + 0.2 * (k % 4 == 0))), t + k * BEAT / 2)
        for b in range(int(d / BEAT)):
            if kick_gain and b % 2 == 0:
                add(buf, kick(kick_gain), t + b * BEAT)
            if hats:
                add(buf, hat(hats), t + b * BEAT + BEAT / 2)
        t += d
        i += 1


def score() -> np.ndarray:
    m = np.zeros(N)
    # 1. hook: low drone, heartbeat pulse that tightens, dissonance under the forced intervention
    s1e = t_of("s01_hook", 1.0)
    add(m, drone(hz(26), s1e + 1.5, 0.10), 0)
    beat_t, period = 0.6, 0.95
    while beat_t < 11.6:
        add(m, kick(0.30 + 0.25 * beat_t / 11.6, low=40), beat_t)
        add(m, kick(0.16, low=40), beat_t + 0.22)
        beat_t += period
        period = max(0.52, period * 0.965)
    add(m, pad([50, 51, 57], 7.0, gain=0.10, cutoff=900, attack=3.0), 5.0)  # D-Eb-A cluster under "can make it worse"
    # 2. problem: sparse, cold pulse
    s2, s2e = t_of("s02_problem"), t_of("s02_problem", 1.0)
    progression(m, s2, s2e, [Dm, Bb], pad_gain=0.10, arp=0.035, cutoff=1000)
    # 3. intro: lift
    progression(m, t_of("s03_intro"), t_of("s03_intro", 1.0), [Bb, F, C, Dm], pad_gain=0.13, arp=0.05, bass_gain=0.10, cutoff=1700)
    # 4-6. method: steady, analytical
    progression(m, t_of("s04_discovery"), t_of("s06_evidence", 1.0), [Dm, Bb, F, C], pad_gain=0.10, arp=0.045, bass_gain=0.12, hats=0.025, cutoff=1500)
    # 7. product: confident groove
    progression(m, t_of("s07_demo"), t_of("s07_demo", 1.0), [Dm, Bb, F, C], pad_gain=0.11, arp=0.045, bass_gain=0.13, kick_gain=0.16, hats=0.03, cutoff=1800)
    # 8. wrong fix: drop to drone + cluster, then slowly rebuild
    s8, s8e = t_of("s08_wrongfix"), t_of("s08_wrongfix", 1.0)
    add(m, drone(hz(26), s8e - s8 + 1.0, 0.12), s8)
    add(m, pad([50, 51, 56], 12.0, gain=0.09, cutoff=800, attack=2.5), s8 + 1.0)
    progression(m, s8 + 15.0, s8e, [Gm, A], pad_gain=0.09, arp=0.03, bass_gain=0.08, cutoff=1100)
    # 9. scenarios: resolving
    progression(m, t_of("s09_scenarios"), t_of("s09_scenarios", 1.0), [Bb, F, C, Dm], pad_gain=0.11, arp=0.045, bass_gain=0.12, kick_gain=0.12, hats=0.025, cutoff=1700)
    # 10. proof: uplift
    progression(m, t_of("s10_proof"), t_of("s10_proof", 1.0), [F, C, Dm, Bb], pad_gain=0.13, arp=0.055, bass_gain=0.14, kick_gain=0.16, hats=0.035, cutoff=2400)
    # 11. close: open D (sus2) chord, long tail
    s11 = t_of("s11_close")
    add(m, pad([38, 50, 52, 57, 62, 64], DUR - s11 + 0.5, gain=0.16, cutoff=2200, attack=1.2, release=4.5), s11)
    add(m, bass(26, 6.0, 0.14), s11 + 0.2)
    for k, n in enumerate([62, 64, 69, 74]):
        add(m, pluck(n, 2.5, 0.05), s11 + 1.6 + k * 0.42)
    m = reverb(m, 2.8, 0.30)
    # global fades in sync with the picture
    env = np.ones(N)
    env[: int(0.6 * SR)] = np.linspace(0, 1, int(0.6 * SR))
    e0 = int((DUR - 3.0) * SR)
    env[e0:] = np.linspace(1, 0, N - e0) ** 1.5
    return m * env


# ------------------------------------------------------------------ sound design
def noise_sweep(dur, f0, f1, gain):
    n = int(dur * SR)
    x = RNG.normal(size=n)
    out = np.zeros(n)
    hop = 1024
    for i in range(0, n, hop):
        u = i / n
        f = f0 * (f1 / f0) ** u
        seg = bp(x[max(0, i - 4096): i + hop], max(30, f * 0.7), min(SR / 2.1, f * 1.4))[-hop:]
        out[i: i + len(seg)] = seg[: n - i]
    env = np.sin(np.pi * np.linspace(0, 1, n)) ** 1.5
    return gain * out * env


def sfx_bank() -> dict:
    t = lambda d: np.arange(int(d * SR)) / SR
    b = {}
    b["whoosh"] = noise_sweep(0.7, 300, 4000, 0.35)
    b["drop"] = noise_sweep(1.2, 3000, 120, 0.30)
    b["drop"] = b["drop"] + np.pad(kick(0.35, low=34), (int(0.9 * SR), 0))[: len(b["drop"])]
    ti = t(1.6)
    b["impact"] = 0.6 * np.sin(2 * np.pi * np.cumsum(30 + 70 * np.exp(-ti * 9)) / SR) * np.exp(-ti * 2.6) + 0.25 * lp(RNG.normal(size=len(ti)), 900) * np.exp(-ti * 9)
    b["impact_soft"] = 0.45 * b["impact"]
    tc = t(0.035)
    b["tick"] = 0.10 * np.sin(2 * np.pi * 2400 * tc) * np.exp(-tc * 160)
    b["click"] = 0.12 * hp(RNG.normal(size=len(tc)), 1800) * np.exp(-tc * 200) + 0.06 * np.sin(2 * np.pi * 1200 * tc) * np.exp(-tc * 120)
    tq = t(0.9)
    b["confirm"] = 0.09 * (np.sin(2 * np.pi * hz(81) * tq) * np.exp(-tq * 5) + np.pad(np.sin(2 * np.pi * hz(86) * tq) * np.exp(-tq * 5), (int(0.09 * SR), 0))[: len(tq)])
    tw = t(0.16)
    beep = 0.08 * np.sin(2 * np.pi * 880 * tw) * adsr(len(tw), 0.005, 0.02, 0.8, 0.05)
    b["warn"] = np.concatenate([beep, np.zeros(int(0.12 * SR)), beep])
    tf = t(2.4)
    b["force"] = 0.16 * np.sin(2 * np.pi * np.cumsum(110 + 220 * (tf / 2.4) ** 2) / SR) * (tf / 2.4) ** 2 + noise_sweep(2.4, 200, 5000, 0.12)
    b["tension"] = noise_sweep(4.0, 80, 900, 0.10)
    tr = t(2.5)
    b["reveal"] = sum(0.035 * np.sin(2 * np.pi * hz(m) * tr) * np.exp(-tr * 1.6) * (tr > k * 0.07) for k, m in enumerate([74, 78, 81, 86]))
    b["graph"] = np.concatenate([np.pad(0.05 * np.sin(2 * np.pi * hz(m) * t(0.08)) * np.exp(-t(0.08) * 50), (0, int(0.1 * SR))) for m in [76, 79, 83, 88, 91]])
    b["data"] = np.concatenate([np.pad(0.03 * hp(RNG.normal(size=int(0.01 * SR)), 3000), (0, int(RNG.uniform(0.04, 0.12) * SR))) for _ in range(24)])
    b["cut"] = 0.2 * hp(RNG.normal(size=int(0.12 * SR)), 600) * np.exp(-t(0.12) * 40)
    b["resolve"] = noise_sweep(1.8, 150, 2500, 0.10)
    return b


def place_sfx(cues) -> np.ndarray:
    s = np.zeros(N)
    bank = sfx_bank()
    for c in cues:
        x = bank[c["k"]]
        # risers/whooshes lead into their cue point
        lead = {"whoosh": 0.45, "force": 2.0, "resolve": 1.4}.get(c["k"], 0.0)
        add(s, x, max(0.0, c["t"] - lead))
    return reverb(s, 1.6, 0.18)


# ------------------------------------------------------------------ voice + mix
def voice_track() -> np.ndarray:
    v = np.zeros(N)
    for sc in TL["scenes"]:
        for ln in sc["lines"]:
            a, sr = sf.read(ln["file"])
            a = resample_poly(a, SR, sr)
            add(v, a, sc["start"] + ln["start"])
    v = hp(v, 70)
    return v / np.abs(v).max() * 0.70


def follower(x, att=0.02, rel=0.35):
    e = np.abs(x)
    # block-wise for speed: peak per 10 ms block, then one-pole smoothing
    blk = int(0.01 * SR)
    pk = np.array([e[i: i + blk].max() for i in range(0, len(e), blk)])
    sm = np.zeros_like(pk)
    a, r = np.exp(-1 / (att * 100)), np.exp(-1 / (rel * 100))
    for i in range(1, len(pk)):
        c = a if pk[i] > sm[i - 1] else r
        sm[i] = c * sm[i - 1] + (1 - c) * pk[i]
    return np.repeat(sm, blk)[: len(e)]


def main() -> None:
    cues = json.loads(Path(sys.argv[1]).read_text())
    out = Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    music, sfx, voice = score(), place_sfx(cues), voice_track()
    duck = np.clip(follower(voice) / 0.25, 0, 1)
    g_music = 1 - 0.62 * duck  # about -8.4 dB under speech
    g_sfx = 1 - 0.35 * duck
    music_l = music * g_music
    sfx_d = sfx * g_sfx
    # gentle stereo image: music slightly widened, voice centred
    d = int(0.011 * SR)
    ml, mr = music_l, np.concatenate([np.zeros(d), music_l[:-d]])
    left = voice + 0.7 * ml + 0.8 * sfx_d
    right = voice + 0.7 * mr + 0.8 * sfx_d
    mix = np.stack([left, right], 1)
    peak = np.abs(mix).max()
    mix = mix / peak * 0.89
    n = int(DUR * SR)
    sf.write(out / "music.wav", music[:n].astype(np.float32), SR, subtype="PCM_24")
    sf.write(out / "sfx.wav", sfx[:n].astype(np.float32), SR, subtype="PCM_24")
    sf.write(out / "voice.wav", voice[:n].astype(np.float32), SR, subtype="PCM_24")
    sf.write(out / "mix.wav", mix[:n].astype(np.float32), SR, subtype="PCM_24")
    print(f"mix {n / SR:.2f}s, pre-normalisation peak {peak:.2f}")


if __name__ == "__main__":
    main()
