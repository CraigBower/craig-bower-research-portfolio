#!/usr/bin/env python3
"""Replace the white HeyGen background with the brand navy.

    pip install numpy scipy
    python3 key.py            # assets/craig-avatar.mp4 -> assets/craig-avatar-navy.mp4

Only near-white pixels *connected to the frame edge* count as background, so
highlights on Craig's face or shirt are never keyed out.  A thin band around
that region gets a soft alpha, computed by un-mixing white:
    C = a*F + (1 - a)*255   =>   a = (255 - min(C)) / (255 - T_FG)
The HeyGen free-plan watermark is redrawn as a light mark on navy so that it
stays clearly visible.  Audio is copied unchanged.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage

HERE = Path(__file__).resolve().parent
SRC = HERE / "assets" / "craig-avatar.mp4"
OUT = HERE / "assets" / "craig-avatar-navy.mp4"
FILL = np.array([0x11, 0x30, 0x5A], dtype=np.float32)    # card colour (navy, a touch lighter)
T_BG = 236      # min(R,G,B) at or above this, touching the edge, is background
T_FG = 175      # at or below this, a pixel is fully Craig
EDGE = 4        # width (px) of the soft band around the background


def probe(path: Path) -> tuple[int, int, str]:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height,r_frame_rate", "-of", "json", str(path)],
                         check=True, capture_output=True, text=True).stdout
    s = json.loads(out)["streams"][0]
    return s["width"], s["height"], s["r_frame_rate"]


WM_BOX = (504, 1131, 656, 1221)    # HeyGen watermark in the 720x1280 export: x0, y0, x1, y1


def key_frame(rgb: np.ndarray) -> np.ndarray:
    f = rgb.astype(np.float32)
    m = f.min(axis=2)
    lab, _ = ndimage.label(m >= T_BG)
    border = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
    bg = np.isin(lab, border[border > 0])
    # Distance (px) from the background, for a soft and slightly choked edge.
    dist = ndimage.distance_transform_edt(~bg)
    band = (dist > 0) & (dist <= EDGE)
    a = np.ones(m.shape, np.float32)
    a[bg] = 0.0
    whiteness = np.clip((255.0 - m) / (255.0 - T_FG), 0.0, 1.0)
    a[band] = np.minimum(whiteness[band], np.clip((dist[band] - 1.0) / (EDGE - 1.0), 0.0, 1.0))
    # Edge colour comes from the nearest solid pixel inside Craig (no light fringe).
    solid = (a >= 1.0) & ~band
    _, (iy, ix) = ndimage.distance_transform_edt(~solid, return_indices=True)
    fg = f.copy()
    fg[band] = f[iy[band], ix[band]]
    out = fg * a[..., None] + FILL * (1.0 - a[..., None])
    # Keep HeyGen's watermark visible: redraw its (light grey) shape as a light mark on navy.
    x0, y0, x1, y1 = WM_BOX
    if m.shape[0] >= y1 and m.shape[1] >= x1:
        d = np.clip((252.0 - m[y0:y1, x0:x1]) / (252.0 - 228.0), 0.0, 1.0)[..., None] * 0.8
        out[y0:y1, x0:x1] = out[y0:y1, x0:x1] * (1.0 - d) + 235.0 * d
    return out.astype(np.uint8)


def main() -> None:
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else SRC
    w, h, rate = probe(src)
    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(src), "-f", "rawvideo",
                            "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                            "-s", f"{w}x{h}", "-r", rate, "-i", "-", "-i", str(src),
                            "-map", "0:v", "-map", "1:a?", "-c:v", "libx264", "-crf", "16",
                            "-preset", "medium", "-pix_fmt", "yuv420p", "-g", rate.split("/")[0],
                            "-c:a", "copy", "-shortest", str(OUT)], stdin=subprocess.PIPE)
    n, size = 0, w * h * 3
    while True:
        buf = dec.stdout.read(size)
        if len(buf) < size:
            break
        enc.stdin.write(key_frame(np.frombuffer(buf, np.uint8).reshape(h, w, 3)).tobytes())
        n += 1
    enc.stdin.close()
    enc.wait()
    dec.wait()
    print(f"{n} frames -> {OUT}")


if __name__ == "__main__":
    main()
