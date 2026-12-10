#!/usr/bin/env python3
"""Word-level timings of Craig's avatar clip -> assets/transcript.json.

    pip install faster-whisper
    python3 transcribe.py                    # reads assets/craig-avatar.mp4

Writes [{"text": ..., "start": ..., "end": ...}, ...], the same format as
``npx hyperframes transcribe``, which build.py aligns to the script.  Spelling
on screen always comes from build.py; only the timings are taken from here.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from faster_whisper import WhisperModel

HERE = Path(__file__).resolve().parent
src = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "assets" / "craig-avatar.mp4"

model = WhisperModel("small.en", device="cpu", compute_type="int8")
# Decode with ffmpeg (16 kHz mono float) rather than PyAV, which varies by version.
pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", str(src), "-f", "f32le", "-ac", "1",
                      "-ar", "16000", "-"], check=True, capture_output=True).stdout
audio = np.frombuffer(pcm, dtype=np.float32)
segments, _ = model.transcribe(audio, language="en", word_timestamps=True,
                               vad_filter=True, beam_size=5)
words = [{"text": w.word.strip(), "start": round(w.start, 3), "end": round(w.end, 3)}
         for seg in segments for w in (seg.words or []) if w.word.strip()]
out = HERE / "assets" / "transcript.json"
out.write_text(json.dumps(words, indent=1))
print(f"{len(words)} words, {words[0]['start']:.2f}s to {words[-1]['end']:.2f}s -> {out}")
