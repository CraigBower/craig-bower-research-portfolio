#!/usr/bin/env python3
"""Original instrumental bed for the launch video (royalty-free: synthesised here).

    pip install numpy scipy
    python3 build.py && python3 music.py      # writes assets/music.mp3

The arc follows the narration (cues read from timing.json):
  open   - solo piano, broken chords, warm pad underneath
  lift   - course reveal: strings enter, a soft pulse starts
  peak   - "Learning has no age limit": melody up an octave, fuller strings
  end    - final tonic chord swells under the end card, then fades
Progression I-V-vi-IV in D major at 72 bpm; cues are snapped to bar lines.
Most energy sits between 150 Hz and 4 kHz so it survives a phone speaker.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np
from scipy.signal import fftconvolve

HERE = Path(__file__).resolve().parent
SR = 48000
BPM = 72
BEAT = 60.0 / BPM
BAR = 4 * BEAT
rng = np.random.default_rng(50)

CHORDS = [  # (bass, voicing) as MIDI notes: D, A/C#, Bm, G
    (50, [62, 66, 69, 74]),
    (49, [61, 64, 69, 73]),
    (47, [62, 66, 71, 74]),
    (43, [62, 67, 71, 74]),
]
MOTIF = [78, 76, 74, 76]          # F#5 E5 D5 E5: one note per chord, on beat 3


def hz(m: float) -> float:
    return 440.0 * 2 ** ((m - 69) / 12)


def piano(m: float, dur: float, vel: float) -> np.ndarray:
    f0, n = hz(m), int(SR * (dur + 1.5))
    t = np.arange(n) / SR
    out = np.zeros(n)
    for k in range(1, 9):
        fk = k * f0 * np.sqrt(1 + 0.0004 * k * k)
        if fk > 9000:
            break
        tau = 1.8 / (1 + 0.6 * k) * (300 / max(f0, 150)) ** 0.3
        out += (1 / k ** 1.4) * np.sin(2 * np.pi * fk * t + rng.uniform(0, 6.28)) * np.exp(-t / tau)
    out *= np.minimum(1, t / 0.004)                         # hammer attack
    rel = np.clip((dur + 1.5 - t) / 1.5, 0, 1)              # damper release
    return vel * out * rel


def saw_voice(m: float, n: int, detune: float, vib: float = 0.0) -> np.ndarray:
    t = np.arange(n) / SR
    f = hz(m) * 2 ** (detune / 1200) * (1 + vib * np.sin(2 * np.pi * 5.1 * t))
    ph = np.cumsum(f) / SR + rng.uniform(0, 1)
    return 2 * (ph % 1.0) - 1


def lowpass2(x: np.ndarray, fc: float) -> np.ndarray:
    """Two cascaded one-pole low-pass filters (12 dB/octave)."""
    from scipy.signal import lfilter
    a = np.exp(-2 * np.pi * fc / SR)
    return lfilter([1 - a], [1, -a], lfilter([1 - a], [1, -a], x))


def ensemble(notes: list[float], dur: float, fc: float, vib: float, attack: float) -> np.ndarray:
    n = int(SR * dur)
    t = np.arange(n) / SR
    x = sum(saw_voice(m, n, d, vib) for m in notes for d in (-7, 0, 7))
    env = np.minimum(1, t / attack) * np.minimum(1, (dur - t) / 0.6)
    return lowpass2(x, fc) * env / (3 * len(notes))


def place(buf: np.ndarray, x: np.ndarray, t0: float, ch: int | None = None) -> None:
    i = int(t0 * SR)
    if i < 0:                      # starts before the song: drop the early part
        x, i = x[-i:], 0
    j = min(len(buf), i + len(x))
    if i >= j:
        return
    if ch is None:
        buf[i:j] += x[: j - i, None] if x.ndim == 1 else x[: j - i]
    else:
        buf[i:j, ch] += x[: j - i]


def main() -> None:
    timing = json.loads((HERE / "timing.json").read_text())
    dur = float(timing["duration"])
    cues = timing.get("music_cues", {})
    snap = lambda s: round(s / BAR) * BAR
    lift = snap(cues.get("lift", dur * 0.3))
    peak = snap(cues.get("peak", dur * 0.7))
    end = snap(cues.get("end", dur - 6))
    nbars = int(np.ceil(dur / BAR)) + 1

    L = int(SR * (dur + 4))
    pno, pad, strg, perc = (np.zeros((L, 2)) for _ in range(4))
    for b in range(nbars):
        t0 = b * BAR
        if t0 >= dur:
            break
        bass, voc = CHORDS[b % 4] if t0 < end else CHORDS[0]
        last = t0 >= end
        # Piano: bass on 1, broken chord on the eighths, motif on beat 3.
        v = 0.55 if t0 < lift else 0.62
        place(pno, piano(bass + 12, BAR, 0.5 * v), t0, 0)
        place(pno, piano(bass + 12, BAR, 0.5 * v), t0 + 0.003, 1)
        if not last:
            order = [0, 1, 2, 3, 2, 1, 2, 3]
            for k, idx in enumerate(order):
                place(pno, piano(voc[idx], BEAT * 1.5, 0.22 * v * (1.15 if k == 0 else 1)),
                      t0 + k * BEAT / 2, k % 2)
            mel = MOTIF[b % 4] + (12 if t0 >= peak else 0)
            place(pno, piano(mel, BEAT * 2, 0.33 * v), t0 + 2 * BEAT)
        else:
            for k, m in enumerate(voc + [voc[0] + 12]):      # rolled final chord
                place(pno, piano(m, BAR * 2, 0.28), t0 + k * 0.09)
        # Pad: whole song, quiet; strings from the lift.
        seg = BAR + 0.4
        place(pad, ensemble([bass + 24] + voc[:3], seg, 1100, 0.0, 1.2) * 0.22, t0 - 0.2)
        if t0 >= lift:
            hi = [m + 12 for m in voc[1:]] if t0 >= peak else voc[1:]
            g = 0.16 if t0 < peak else 0.24
            place(strg, ensemble(hi, seg, 2800, 0.004, 0.9) * g, t0 - 0.2)
        # Pulse from the lift: soft kick on 1 and 3, brushed noise on the off-beats.
        if lift <= t0 < end:
            for beat in (0, 2):
                n = int(SR * 0.35)
                tt = np.arange(n) / SR
                kick = np.sin(2 * np.pi * np.cumsum(55 + 90 * np.exp(-tt / 0.03)) / SR) * np.exp(-tt / 0.12)
                place(perc, kick * 0.25, t0 + beat * BEAT)
            for k in range(1, 8, 2):
                n = int(SR * 0.12)
                tt = np.arange(n) / SR
                nz = np.diff(rng.standard_normal(n + 1)) * np.exp(-tt / 0.03)
                place(perc, nz * (0.035 if t0 < peak else 0.05), t0 + k * BEAT / 2, k // 2 % 2)

    mix = pno * 1.0 + pad + strg + perc
    # Hall reverb: decorrelated exponential-noise impulse responses.
    n_ir = int(SR * 2.6)
    tt = np.arange(n_ir) / SR
    for c in range(2):
        ir = rng.standard_normal(n_ir) * np.exp(-tt / 0.75)
        ir = lowpass2(ir, 6000)
        ir /= np.sqrt(np.sum(ir ** 2))
        mix[:, c] = mix[:, c] + 0.32 * fftconvolve(mix[:, c], ir)[:L]
    # Remove sub-bass rumble, then shape the overall arc.
    from scipy.signal import butter, sosfilt
    mix = sosfilt(butter(2, 90, "highpass", fs=SR, output="sos"), mix, axis=0)
    t = np.arange(L) / SR
    gain = np.interp(t, [0, 2, lift, lift + BAR, peak, peak + BAR, end, end + 2, dur - 3.5, dur],
                     [0.0, 0.75, 0.75, 0.9, 0.9, 1.0, 1.0, 2.2, 2.2, 0.0])
    mix = mix * gain[:, None]
    mix = mix[: int(SR * dur)]
    mix /= np.max(np.abs(mix)) / 0.89                        # peak about -1 dBFS
    pcm = (mix * 32767).astype("<i2").tobytes()
    out = HERE / "assets" / "music.mp3"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "s16le", "-ar", str(SR), "-ac", "2",
                    "-i", "-", "-c:a", "libmp3lame", "-b:a", "192k", str(out)], input=pcm, check=True)
    print(f"{dur:.1f}s  lift {lift:.1f}s  peak {peak:.1f}s  end {end:.1f}s -> {out}")


if __name__ == "__main__":
    main()
