#!/usr/bin/env python3
"""Build the Python After 50 launch video composition (HyperFrames format).

The narration is the clock: every on-screen event is anchored to the start
time of a spoken word.  Word times come from, in order of preference,

1. ``assets/transcript.json``: word timings of Craig's real avatar clip
   (``[{"text": "I'm", "start": 0.42, "end": 0.61}, ...]``, the format
   ``npx hyperframes transcribe`` writes), aligned to the script below;
2. a synthetic speech model (syllable-based, about 150 words per minute
   with pauses at punctuation), used until the real clip exists.

Run ``python3 build.py`` after replacing any asset; it rewrites
``index.html`` and ``timing.json``.  Nothing here needs network access.
"""
from __future__ import annotations

import difflib
import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
ASSETS = HERE / "assets"
W, H, FPS = 1080, 1920, 30

# ---------------------------------------------------------------- narration
SCENES = [   # exactly what Craig's avatar says in assets/craig-avatar.mp4
    ("hook", "I'm 50, a maths PhD and AI researcher and recently failed a coding task."),
    ("journey", "Royal Signals intelligence, 10 years teaching maths, doctoral research "
                "at CERN and the Large Hadron Collider."),
    ("why", "AI writes code. Understanding its output differs from using it."),
    ("course", "Python After 50 is a completely free course in programming from scratch."),
    ("learn", "Learn Python, problem-solving, data, functions, classes, machine learning, "
              "PyTorch and multithreading."),
    ("method", "Use ChatGPT and Claude as partners, not substitutes. Write, test and build "
               "code yourself."),
    ("chapter", "Career change, retirement, hobbies or curiosity. Your experience matters. "
                "Learning has no age limit."),
    ("cta", "Weekly lessons include practical exercises and downloadable notebooks. "
            "Visit the website, try a lesson and share it. Welcome to Python After 50."),
]
END_HOLD = 6.5          # seconds of end card after the last word
URL = "https://craigbower.github.io/craig-bower-research-portfolio/python-after-50/"

# Craig's card. The avatar export is drawn at 1080x1920 (object-fit: cover) and
# shown through a rounded window. Measured on the HeyGen export (720x1280 x 1.5):
# top of head y=425, eyes y=660, shirt ends y=1518, watermark x 756-983 / y 1697-1830.
FACE_Y = 660            # eye line in the 1080x1920 avatar frame (measured on the export)
WATERMARK = (756, 1697, 228, 134)          # x, y, w, h of HeyGen's mark in that frame


# ------------------------------------------------------------------- timing
@dataclass
class Word:
    scene: int
    text: str
    start: float
    end: float


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def syllables(word: str) -> int:
    w = norm(word)
    if not w:
        return 1
    if w.isdigit():                      # "50" -> "fifty"
        return 2
    groups = re.findall(r"[aeiouy]+", w)
    n = len(groups)
    if w.endswith("e") and not w.endswith(("le", "ee")) and n > 1:
        n -= 1
    return max(1, n)


def synthetic_words() -> list[Word]:
    """A measured, mature delivery: ~4.1 syllables/s plus punctuation pauses."""
    out, t = [], 0.35
    for si, (_, text) in enumerate(SCENES):
        if si:
            t += 0.45                    # breath between scenes
        for tok in text.split():
            d = 0.08 + 0.18 * syllables(tok)
            out.append(Word(si, tok, round(t, 3), round(t + d, 3)))
            t += d + 0.04
            if tok.endswith((".", "?", "!")):
                t += 0.55
            elif tok.endswith((",", ";", ":")):
                t += 0.24
    return out


def transcript_words(path: Path) -> list[Word]:
    """Align the real transcript to the script; script spelling wins."""
    raw = [w for w in json.loads(path.read_text()) if norm(w.get("text", ""))]
    script = [(si, tok) for si, (_, text) in enumerate(SCENES) for tok in text.split()]
    a = [norm(t) for _, t in script]
    b = [norm(w["text"]) for w in raw]
    times: list[tuple[float, float] | None] = [None] * len(script)
    for blk in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks():
        for k in range(blk.size):
            r = raw[blk.b + k]
            times[blk.a + k] = (float(r["start"]), float(r["end"]))
    # Interpolate any script words the recogniser missed.
    known = [i for i, x in enumerate(times) if x]
    if not known:
        raise SystemExit("transcript.json shares no words with the script")
    for i, x in enumerate(times):
        if x:
            continue
        lo = max([k for k in known if k < i], default=None)
        hi = min([k for k in known if k > i], default=None)
        if lo is None:
            s = times[hi][0] - 0.3 * (hi - i)
        elif hi is None:
            s = times[lo][1] + 0.3 * (i - lo)
        else:
            f = (i - lo) / (hi - lo)
            s = times[lo][1] + f * (times[hi][0] - times[lo][1])
        times[i] = (s, s + 0.25)
    return [Word(si, tok, round(s, 3), round(e, 3))
            for (si, tok), (s, e) in zip(script, times)]


def silences(media: Path, min_len: float = 0.3) -> list[tuple[float, float]]:
    """Pauses in the avatar's audio (ffmpeg silencedetect), used to correct
    recogniser timings that put a word's start inside a pause."""
    try:
        log = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(media), "-af",
                              f"silencedetect=noise=-35dB:d={min_len}", "-f", "null", "-"],
                             capture_output=True, text=True).stderr
    except FileNotFoundError:
        return []
    st = [float(x) for x in re.findall(r"silence_start: ([0-9.]+)", log)]
    en = [float(x) for x in re.findall(r"silence_end: ([0-9.]+)", log)]
    return list(zip(st, en))


def snap_to_speech(words: list[Word], media: Path) -> list[Word]:
    for s0, s1 in silences(media):
        for i, w in enumerate(words):
            prev_ends_sentence = i > 0 and words[i - 1].text.endswith((".", "?", "!"))
            if s0 + 0.05 < w.start < s1 - 0.05:      # word "starts" in a pause
                w.start = round(s1, 3)
                w.end = max(w.end, round(s1 + 0.2, 3))
            elif w.start <= s0 + 0.05 and w.end >= s1 - 0.05 and prev_ends_sentence:
                w.start = round(s1, 3)               # straddles a pause: a new sentence
            elif s0 + 0.05 < w.end and w.start < s0:  # spoken before the pause
                w.end = round(min(w.end, s0), 3)
    return words


# The navy-keyed export (key.py) is used when present; the original otherwise.
AVATAR_FILE = next((p for p in (ASSETS / "craig-avatar-navy.mp4", ASSETS / "craig-avatar.mp4")
                    if p.exists()), ASSETS / "craig-avatar.mp4")
CARD_BG = "#11305A" if AVATAR_FILE.name.endswith("-navy.mp4") else "#FFFFFF"
TRANSCRIPT = ASSETS / "transcript.json"
WORDS = (snap_to_speech(transcript_words(TRANSCRIPT), ASSETS / "craig-avatar.mp4")
         if TRANSCRIPT.exists() else synthetic_words())
TIMING_SOURCE = "transcript" if TRANSCRIPT.exists() else "synthetic"


def at(scene: str, needle: str, nth: int = 1, edge: str = "start") -> float:
    """Start (or end) time of the nth word in `scene` beginning with `needle`."""
    si = [k for k, _ in SCENES].index(scene)
    hits = [w for w in WORDS if w.scene == si and norm(w.text).startswith(norm(needle))]
    if len(hits) < nth:
        raise KeyError(f"{needle!r} not found in scene {scene!r}")
    return getattr(hits[nth - 1], edge)


def scene_bounds() -> list[tuple[float, float]]:
    starts = [min(w.start for w in WORDS if w.scene == i) for i in range(len(SCENES))]
    starts[0] = 0.0
    starts = [starts[0]] + [s - 0.3 for s in starts[1:]]
    last = max(w.end for w in WORDS)
    ends = starts[1:] + [last + END_HOLD]
    return [(round(s, 3), round(e, 3)) for s, e in zip(starts, ends)]


BOUNDS = scene_bounds()
LAST_WORD = max(w.end for w in WORDS)
DURATION = round(BOUNDS[-1][1], 2)


# ----------------------------------------------------------------- captions
FUNCTION_WORDS = {"the", "a", "an", "of", "to", "in", "and", "or", "with", "at", "from",
                  "for", "as", "how", "what", "who", "your", "my", "we", "i", "not"}


def _phrases() -> list[list[Word]]:
    """Split the narration at punctuation, scene changes and real pauses."""
    out, cur = [], []
    for i, w in enumerate(WORDS):
        cur.append(w)
        nxt = WORDS[i + 1] if i + 1 < len(WORDS) else None
        if (nxt is None or nxt.scene != w.scene
                or w.text.endswith((".", ",", "?", "!", ";"))
                or (nxt.start - w.end) >= 0.3):
            out.append(cur)
            cur = []
    return out


def _split(ph: list[Word], max_chars: int) -> list[list[Word]]:
    """Split one phrase into the fewest chunks of <= max_chars, balancing their
    lengths and penalising a chunk that ends on a function word or inside
    "Python After 50" (dynamic programming over cut points)."""
    n = len(ph)
    length = lambda i, j: len(" ".join(w.text for w in ph[i:j]))
    total = length(0, n)
    k = max(1, -(-total // max_chars))
    while True:
        target = total / k
        best = {0: (0.0, [])}            # end index -> (cost, cuts)
        for _ in range(k):
            nb = {}
            for i, (c, cuts) in best.items():
                for j in range(i + 1, n + 1):
                    L = length(i, j)
                    if L > max_chars and j - i > 1:
                        break
                    pen = (L - target) ** 2
                    if j < n and (norm(ph[j - 1].text) in FUNCTION_WORDS
                                  or norm(ph[j - 1].text) in {"python", "after"}):
                        pen += 400
                    if j < n and j - i == 1:
                        pen += 600       # one-word chunk mid-phrase
                    if j not in nb or c + pen < nb[j][0]:
                        nb[j] = (c + pen, cuts + [j])
            best = nb
        if n in best:
            cuts = [0] + best[n][1]
            return [ph[x:y] for x, y in zip(cuts, cuts[1:])]
        k += 1


def caption_groups(max_chars: int = 36) -> list[dict]:
    groups = []
    for ph in _phrases():
        for ch in _split(ph, max_chars):
            groups.append({"text": " ".join(w.text for w in ch),
                           "start": ch[0].start, "end": ch[-1].end})
    # Open slightly early, close slightly late, never overlap the next group.
    for g, n in zip(groups, groups[1:] + [None]):
        g["start"] = max(0.15, g["start"] - 0.06)
        limit = n["start"] - 0.06 if n else LAST_WORD + 0.4
        g["end"] = round(min(g["end"] + 0.35, limit), 3)
        g["start"] = round(g["start"], 3)
    return groups


# --------------------------------------------------------------- animation
JS: list[str] = []


def tw(kind: str, sel: str, *objs, t: float) -> None:
    args = ", ".join(json.dumps(o) for o in objs)
    JS.append(f'tl.{kind}("{sel}", {args}, {t:.3f});')


def rise(sel: str, t: float, d: float = 0.55, y: int = 26) -> None:
    tw("fromTo", sel, {"opacity": 0, "y": y}, {"opacity": 1, "y": 0, "duration": d,
                                               "ease": "power3.out"}, t=t)


def fade_out(sel: str, t: float, d: float = 0.35) -> None:
    tw("to", sel, {"opacity": 0, "duration": d, "ease": "power2.in"}, t=t)


# Layouts. Craig sits in a gold-ringed circle:
#   "centre": large, in the middle, when he is the focus (titles below him);
#   "aside":  small, top right, while a section's visuals use the space.
CIRCLE_D = 600
CENTRE = (540, 500)                 # circle centre in the centre layout
ASIDE = (885, 300, 250)             # centre x, centre y, diameter in the aside layout
VS = 0.72                           # avatar scale inside the circle
EYES_AT = 0.42                      # eye line as a fraction of the circle diameter
STAGE_TOP, STAGE_BOTTOM = 470, 1090


def layout(name: str, t: float, d: float = 0.75, punch: float = 1.0) -> None:
    if name == "centre":
        x, y, s = 0, 0, punch
    else:
        x, y, s = ASIDE[0] - CENTRE[0], ASIDE[1] - CENTRE[1], ASIDE[2] / CIRCLE_D
    tw("to", "#craig-mover", {"x": x, "y": y, "scale": round(s, 4), "duration": d,
                              "ease": "power3.inOut"}, t=t)


SECTIONS = {   # (title, subtitle): context shown as each section starts
    "journey": ("My journey", "From the Army to CERN"),
    "why": ("Why this course?", "AI is changing how we code"),
    "course": ("Introducing", "A free course for adult beginners"),
    "learn": ("What you'll learn", "Six stages, from first steps to AI"),
    "method": ("How you'll learn", "AI as a tutor, not a shortcut"),
    "chapter": ("Who it's for", "Whatever your reason"),
    "cta": ("Start today", "Free lessons, notebooks and exercises"),
}
SCREENS = ["01-roadmap.png", "02-how-we-learn.png", "03-home.png", "04-course.png"]


def build_timeline() -> None:
    b = dict(zip([k for k, _ in SCENES], BOUNDS))
    JS.append('tl.set("#craig-mover", {x: 0, y: 0, scale: 1, transformOrigin: "50% 50%"}, 0);')
    tw("fromTo", "#glow-a", {"x": -120, "y": 0}, {"x": 140, "y": 260, "duration": DURATION,
                                                  "ease": "none"}, t=0)
    tw("fromTo", "#glow-b", {"x": 80, "y": 0}, {"x": -160, "y": -220, "duration": DURATION,
                                                "ease": "none"}, t=0)
    tw("fromTo", "#craig-zoom", {"scale": 1.0}, {"scale": 1.06, "duration": b["hook"][1],
                                                 "ease": "none"}, t=0)

    def head(scene: str) -> None:            # section header in, then out with the scene
        s_, e_ = b[scene]
        rise(f"#hd-{scene}", s_ + 0.15, d=0.5, y=18)
        fade_out(f"#hd-{scene}", e_ - 0.35)

    # 1 HOOK (centre) --------------------------------------------------------
    tw("fromTo", "#hook-id", {"opacity": 0}, {"opacity": 1, "duration": 0.4}, t=0.05)
    rise("#h1", at("hook", "PhD"), d=0.45, y=14)
    rise("#h2", at("hook", "AI"), d=0.45, y=14)
    rise("#h3", at("hook", "failed"), d=0.55)
    tw("fromTo", "#h3-rule", {"scaleX": 0}, {"scaleX": 1, "duration": 0.7,
                                             "ease": "power2.out"}, t=at("hook", "task") + 0.1)
    fade_out("#hook-lines", b["hook"][1] - 0.4)

    # 2 JOURNEY (aside) ------------------------------------------------------
    layout("aside", b["journey"][0] - 0.35)
    head("journey")
    marks = [at("journey", "Royal") - 0.1, at("journey", "10"), at("journey", "doctoral")]
    ends = [marks[1], marks[2], b["journey"][1]]
    for i, (s_, e) in enumerate(zip(marks, ends), 1):
        tw("fromTo", f"#j{i}", {"opacity": 0}, {"opacity": 1, "duration": 0.5,
                                                "ease": "power1.inOut"}, t=s_ - 0.15)
        tw("fromTo", f"#j{i} .photo img", {"scale": 1.0}, {"scale": 1.07, "duration": e - s_ + 1,
                                                          "ease": "none"}, t=s_ - 0.15)
        rise(f"#j{i} .ptext", s_, y=18, d=0.45)
        tw("to", f"#jdot{i}", {"backgroundColor": "#D4A343", "scale": 1.25, "duration": 0.4}, t=s_)
        if i < 3:
            tw("to", f"#j{i}", {"opacity": 0, "duration": 0.45, "ease": "power1.inOut"}, t=e - 0.2)
    tw("fromTo", "#j-progress", {"scaleX": 0}, {"scaleX": 1, "duration": b["journey"][1] - marks[0],
                                                "ease": "none"}, t=marks[0])
    fade_out("#journey-stage", b["journey"][1] - 0.35)

    # 3 WHY (centre) ---------------------------------------------------------
    layout("centre", b["why"][0] - 0.35)
    rise("#why-head", b["why"][0] + 0.1, d=0.45, y=12)
    rise("#w1", at("why", "AI"))
    tw("to", "#w1", {"opacity": 0.5, "duration": 0.4}, t=at("why", "Understanding") - 0.1)
    rise("#w2", at("why", "Understanding"), d=0.6)
    tw("fromTo", "#w2-rule", {"scaleX": 0}, {"scaleX": 1, "duration": 0.7, "ease": "power2.out"},
       t=at("why", "differs"))
    fade_out("#why-lines", b["why"][1] - 0.4)

    # 4 COURSE (aside) -------------------------------------------------------
    layout("aside", b["course"][0] - 0.35)
    head("course")
    tc = at("course", "Python")
    tw("fromTo", "#brand-word span", {"opacity": 0, "y": 40},
       {"opacity": 1, "y": 0, "duration": 0.6, "ease": "power3.out", "stagger": 0.1}, t=tc)
    tw("fromTo", "#brand-rule", {"scaleX": 0}, {"scaleX": 1, "duration": 0.8, "ease": "power2.out"},
       t=tc + 0.4)
    rise("#chip-free", at("course", "completely"))
    rise("#chip-exp", at("course", "programming"))
    fade_out("#course-stage", b["course"][1] - 0.3)

    # 5 LEARN ----------------------------------------------------------------
    head("learn")
    t_list, t_end = at("learn", "Learn"), at("learn", "multithreading")
    step = (t_end - t_list) / 5.0
    for i in range(6):
        rise(f"#st{i+1}", t_list + 0.1 + i * step, d=0.4, y=16)
    fade_out("#learn-stage", b["learn"][1] - 0.35)

    # 6 METHOD ---------------------------------------------------------------
    head("method")
    rise("#ai-names", at("method", "ChatGPT") - 0.1)
    rise("#ai-yes", at("method", "partners") - 0.1)
    rise("#ai-no", at("method", "substitutes") - 0.1)
    t_w = at("method", "Write")
    fade_out("#ai-block", t_w - 0.6)
    rise("#cell", t_w - 0.35, y=16)
    rise("#mrow", t_w - 0.35, y=16)
    tw("fromTo", "#cell-code", {"clipPath": "inset(0% 100% 0% 0%)"},
       {"clipPath": "inset(0% 0% 0% 0%)", "duration": 0.6, "ease": "steps(20)"}, t=t_w)
    rise("#cell-out", at("method", "test"), y=10, d=0.4)
    for i, t_ in enumerate([t_w - 0.35, t_w, at("method", "test"), at("method", "build")], 1):
        tw("to", f"#mp{i}", {"backgroundColor": "#D4A343", "color": "#0B2341",
                             "borderColor": "#D4A343", "duration": 0.3}, t=t_)
    fade_out("#method-stage", b["method"][1] - 0.35)

    # 7 CHAPTER (aside, then centre for the closing line) --------------------
    s7, e7 = b["chapter"]
    rise("#hd-chapter", s7 + 0.15, d=0.5, y=18)
    for i, key in enumerate(["Career", "retirement", "hobbies", "curiosity"]):
        rise(f"#r{i+1}", at("chapter", key) - 0.1, d=0.4, y=14)
    rise("#r-exp", at("chapter", "experience") - 0.15)
    t_lim = at("chapter", "Learning")
    fade_out("#chapter-stage, #hd-chapter", t_lim - 0.5)
    layout("centre", t_lim - 0.5, d=0.75, punch=1.06)
    rise("#age-line .line", t_lim, d=0.6)
    tw("fromTo", "#age-rule", {"scaleX": 0}, {"scaleX": 1, "duration": 0.8, "ease": "power2.out"},
       t=at("chapter", "limit"))
    fade_out("#age-line", e7 - 0.3)

    # 8 CTA (aside): the real website, page after page ------------------------
    layout("aside", b["cta"][0] - 0.35)
    head("cta")
    s8 = b["cta"][0]
    t_visit, t_welcome = at("cta", "Visit"), at("cta", "Welcome")
    shots = [s8 + 0.25, at("cta", "practical") + 0.2, at("cta", "notebooks"), t_visit]
    for i, t_ in enumerate(shots):
        tw("fromTo", f"#shot{i}", {"opacity": 0, "x": 60, "y": 30, "scale": 0.96},
           {"opacity": 1, "x": i * 14, "y": i * 16, "scale": 1, "duration": 0.6,
            "ease": "power3.out"}, t=t_)
        tw("fromTo", f"#shot{i} img", {"y": 0}, {"y": -40, "duration": 3.5, "ease": "none"},
           t=t_ + 0.3)
        if i:
            tw("to", f"#shot{i-1}", {"opacity": 0.45, "scale": 0.97, "duration": 0.5}, t=t_)
    rise("#cta-url", t_visit + 0.2)
    t_end = t_welcome - 0.2
    tw("fromTo", "#endcard", {"opacity": 0}, {"opacity": 1, "duration": 0.7, "ease": "power2.out"},
       t=t_end)
    tw("fromTo", "#end-word span", {"opacity": 0, "y": 40},
       {"opacity": 1, "y": 0, "duration": 0.6, "ease": "power3.out", "stagger": 0.1}, t=t_end + 0.2)
    rise("#end-tag", t_end + 0.8)
    rise("#end-free", t_end + 1.1)
    rise("#end-start", t_end + 1.4)
    rise("#end-url", t_end + 1.7)
    rise("#end-bio", t_end + 2.2)
    tw("fromTo", "#end-start", {"scale": 1}, {"scale": 1.04, "duration": 0.8, "yoyo": True,
                                              "repeat": 3, "ease": "sine.inOut"}, t=t_end + 2.4)
    tw("to", "#fade-black", {"opacity": 1, "duration": 0.9, "ease": "power1.in"}, t=DURATION - 1.0)

    # Captions -----------------------------------------------------------------
    for i, g in enumerate(caption_groups()):
        sel = f"#cap{i}"
        tw("set", sel, {"visibility": "visible"}, t=g["start"])
        tw("fromTo", sel, {"opacity": 0}, {"opacity": 1, "duration": 0.12,
                                           "ease": "power1.out"}, t=g["start"])
        tw("to", sel, {"opacity": 0, "duration": 0.12, "ease": "power2.in"}, t=g["end"] - 0.12)
        tw("set", sel, {"opacity": 0, "visibility": "hidden"}, t=g["end"])


# ------------------------------------------------------------------- markup
def clip(sid: str, scene: str, inner: str, extra: str = "") -> str:
    s, e = dict(zip([k for k, _ in SCENES], BOUNDS))[scene]
    return (f'<section id="{sid}" class="clip scene" data-start="{s:.3f}" '
            f'data-duration="{e - s:.3f}" data-track-index="2" '
            f'data-track-kind="graphics" {extra}>{inner}</section>')


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def url_lines() -> str:
    parts = ["https://", "craigbower.github.io/", "craig-bower-research-portfolio/",
             "python-after-50/"]
    assert "".join(parts) == URL
    return "".join(f"<span>{p}</span>" for p in parts)


def header(scene: str) -> str:
    n = [k for k, _ in SCENES].index(scene) + 1
    title, sub = SECTIONS[scene]
    return (f'<div class="sechead" id="hd-{scene}"><div class="sec-n">{n:02d} / {len(SCENES):02d}</div>'
            f'<div class="sec-t">{esc(title)}</div><div class="sec-s">{esc(sub)}</div></div>')


def avatar_markup() -> str:
    d = CIRCLE_D
    vw, vh = 1080 * VS, 1920 * VS
    left, top = d / 2 - 540 * VS, d * EYES_AT - FACE_Y * VS
    if AVATAR_FILE.exists():
        wx, wy, ww, wh = WATERMARK
        inner = (f'<video id="craig" class="clip" data-start="0" data-duration="{DURATION:.2f}" '
                 f'data-track-index="0" data-has-audio="true" playsinline '
                 f'src="assets/{AVATAR_FILE.name}" style="left:{left:.1f}px;top:{top:.1f}px;'
                 f'width:{vw:.1f}px;height:{vh:.1f}px"></video>')
        wm = (f'<div id="wm-box" style="width:{ww * VS:.0f}px;height:{wh * VS:.0f}px">'
              f'<video id="craig-wm" class="clip" data-start="0" data-duration="{DURATION:.2f}" '
              f'data-track-index="1" muted playsinline src="assets/{AVATAR_FILE.name}" '
              f'style="left:{-wx * VS:.1f}px;top:{-wy * VS:.1f}px;width:{vw:.1f}px;height:{vh:.1f}px">'
              f'</video></div>')
    else:
        inner = '<div id="craig-placeholder" style="background-image:url(assets/craig-still.jpg)"></div>'
        wm = ""
    return (f'<div id="craig-mover"><div id="craig-circle"><div id="craig-zoom">{inner}</div></div>'
            f'{wm}</div>')


def screen_cards() -> str:
    from PIL import Image  # only to read sizes
    out = []
    for i, name in enumerate(SCREENS):
        p = ASSETS / "screens" / name
        if not p.exists():
            continue
        w, h = Image.open(p).size
        ch = min(400, round(720 * h / w))
        out.append(f'<div class="shot" id="shot{i}" style="height:{ch}px;z-index:{i + 1}">'
                   f'<img src="assets/screens/{name}" alt="Python After 50 website"></div>')
    return "".join(out)


def markup() -> str:
    music = ""
    if (ASSETS / "music.mp3").exists():
        music = (f'<audio id="music" class="clip" data-start="0" data-duration="{DURATION:.2f}" '
                 f'data-track-index="5" data-volume="0.14" data-fade-in="2" data-fade-out="4" '
                 f'src="assets/music.mp3"></audio>')
    caps = "".join(f'<div class="cap" id="cap{i}"><span>{esc(g["text"])}</span></div>'
                   for i, g in enumerate(caption_groups()))

    s1 = clip("s-hook", "hook", """
      <div id="hook-lines" class="lines">
        <div id="hook-id" class="label">Dr Craig Bower &nbsp;·&nbsp; Python After 50</div>
        <div class="chiprow"><span class="tag" id="h1">A PhD.</span><span class="tag" id="h2">An AI researcher.</span></div>
        <div class="line gold" id="h3">A failed coding task.<i id="h3-rule" class="rule"></i></div>
      </div>""")
    s2 = clip("s-journey", "journey", header("journey") + """
      <div id="journey-stage" class="stage">
        <div class="jcard" id="j1"><div class="photo"><img src="assets/army.png" alt="Craig in the Royal Corps of Signals"></div>
          <div class="ptext"><b>Royal Corps of Signals</b><span>Signals intelligence</span></div></div>
        <div class="jcard" id="j2"><div class="photo"><img src="assets/graduation.png" alt="Craig at graduation"></div>
          <div class="ptext"><b>Mathematician and educator</b><span>Ten years teaching maths</span></div></div>
        <div class="jcard" id="j3"><div class="photo"><img src="assets/cern.png" alt="Craig at CERN"></div>
          <div class="ptext"><b>Doctoral research</b><span>CERN · Large Hadron Collider</span></div></div>
        <div class="jtrack"><i id="j-progress"></i><b id="jdot1"></b><b id="jdot2"></b><b id="jdot3"></b></div>
      </div>""")
    s3 = clip("s-why", "why", f"""
      <div id="why-lines" class="lines">
        <div id="why-head" class="label">03 / {len(SCENES):02d} &nbsp;·&nbsp; Why this course?</div>
        <div class="line" id="w1">AI writes code.</div>
        <div class="line gold" id="w2">Understanding it is <em>your</em> skill.<i id="w2-rule" class="rule"></i></div>
      </div>""")
    s4 = clip("s-course", "course", header("course") + """
      <div id="course-stage" class="stage">
        <div id="brand-word" class="brand"><span>PYTHON</span> <span>AFTER</span> <span class="gold">50</span></div>
        <i id="brand-rule" class="rule wide"></i>
        <div class="chips"><div class="chip teal" id="chip-free">Completely free.</div>
        <div class="chip" id="chip-exp">No previous experience required.</div></div>
      </div>""")
    stages = ["Python fundamentals", "Functions and problem-solving",
              "Classes and better programming", "Data analysis",
              "Artificial intelligence and PyTorch", "Advanced and parallel programming"]
    rows = "".join(f'<div class="srow" id="st{i+1}"><b>{i+1:02d}</b><span>{s}</span></div>'
                   for i, s in enumerate(stages))
    s5 = clip("s-learn", "learn", header("learn") + f"""
      <div id="learn-stage" class="stage"><div class="stages">{rows}</div></div>""")
    s6 = clip("s-method", "method", header("method") + """
      <div id="method-stage" class="stage">
        <div id="ai-block">
          <div id="ai-names" class="kicker">ChatGPT &nbsp;·&nbsp; Claude</div>
          <div id="ai-yes" class="pill yes">✓ Learning partners</div>
          <div id="ai-no" class="pill no">✗ Not substitutes for thinking</div>
        </div>
        <div id="cell" class="cell"><div class="cell-tag">Your first line of Python</div>
          <pre id="cell-code"><span class="fn">print</span>(<span class="str">"Hello World!"</span>)</pre>
          <div id="cell-out" class="cell-out"><small>Output</small>Hello World!</div></div>
        <div id="mrow" class="mrow"><b id="mp1">PREDICT</b><i>→</i><b id="mp2">WRITE</b><i>→</i>
          <b id="mp3">RUN</b><i>→</i><b id="mp4">EXPLAIN</b></div>
      </div>""")
    s7 = clip("s-chapter", "chapter", header("chapter") + """
      <div id="chapter-stage" class="stage">
        <div class="reasons">
          <div id="r1">Career change</div><div id="r2">Retirement</div>
          <div id="r3">Hobbies</div><div id="r4">Curiosity</div>
        </div>
        <div id="r-exp" class="kicker gold">Your experience matters.</div>
      </div>
      <div id="age-line" class="lines solo"><div class="line gold">Learning has no age limit.<i id="age-rule" class="rule"></i></div></div>""")
    s8 = clip("s-cta", "cta", header("cta") + f"""
      <div id="cta-stage" class="stage">
        <div class="shots">{screen_cards()}</div>
        <div id="cta-url" class="cta-url">{url_lines()}</div>
      </div>
      <div id="endcard">
        <div id="end-word" class="brand big"><span>PYTHON</span> <span>AFTER</span> <span class="gold">50</span></div>
        <div id="end-tag" class="end-tag">YOUR NEXT CHAPTER STARTS HERE</div>
        <div id="end-free" class="end-free">New free lessons planned every week</div>
        <div id="end-start" class="end-start">START LEARNING TODAY</div>
        <div id="end-url" class="end-url">{url_lines()}</div>
        <div id="end-bio" class="end-bio">Course link in the post or bio.</div>
      </div>""")

    return f"""
    <div id="bg"><i id="glow-a"></i><i id="glow-b"></i></div>
    {s1}{s2}{s3}{s4}{s5}{s6}{s7}{s8}
    {avatar_markup()}
    <div id="captions" class="clip" data-start="0" data-duration="{DURATION:.2f}" data-track-index="3"
         data-track-kind="captions">{caps}</div>
    <div id="fade-black"></div>
    {music}"""


CSS = """
* { margin: 0; padding: 0; box-sizing: border-box; }
html, body { width: 1080px; height: 1920px; overflow: hidden; background: #0B2341; }
body { font-family: Inter, Montserrat, "Helvetica Neue", Arial, sans-serif; color: #F5F7FA; }
#root { position: relative; width: 1080px; height: 1920px; overflow: hidden; background: #0B2341; }
:root { --navy: #0B2341; --teal: #168C91; --gold: #D4A343; --white: #F5F7FA; }

#bg { position: absolute; inset: 0; background: radial-gradient(120% 80% at 50% 20%, #12335c 0%, #0B2341 55%, #071629 100%); }
#bg i { position: absolute; border-radius: 50%; filter: blur(90px); opacity: .55; }
#glow-a { width: 760px; height: 760px; left: -260px; top: 980px; background: rgba(22,140,145,.55); }
#glow-b { width: 640px; height: 640px; right: -240px; top: 160px; background: rgba(212,163,67,.22); }

#craig-mover { position: absolute; left: 240px; top: 200px; width: 600px; height: 600px; z-index: 5; }
#craig-circle { position: absolute; inset: 0; border-radius: 50%; overflow: hidden; background: CARD_BG;
  border: 6px solid #D4A343; box-shadow: 0 24px 70px rgba(0,0,0,.5); }
#craig-zoom { position: absolute; inset: 0; transform-origin: 50% 42%; }
#craig, #craig-wm { position: absolute; object-fit: cover; }
#wm-box { position: absolute; right: -6px; bottom: 26px; overflow: hidden; border-radius: 8px; background: CARD_BG; }
#craig-placeholder { position: absolute; inset: 0; background-size: cover; background-position: 50% 35%; }

/* section headers (aside layout): top left, beside Craig's circle */
.sechead { opacity: 0; position: absolute; left: 120px; top: 290px; width: 600px; }
.sec-n { font-size: 24px; font-weight: 800; letter-spacing: .16em; color: var(--gold); }
.sec-t { font-size: 56px; font-weight: 900; line-height: 1.05; letter-spacing: -.01em; margin-top: 6px; }
.sec-s { font-size: 29px; font-weight: 500; color: rgba(245,247,250,.78); margin-top: 8px; }
.label { opacity: 0; font-size: 26px; font-weight: 800; letter-spacing: .12em; text-transform: uppercase;
  color: var(--gold); margin-bottom: 18px; }
.chiprow { display: flex; gap: 14px; margin-bottom: 16px; }
.tag { opacity: 0; display: inline-block; font-size: 40px; font-weight: 800; padding: 10px 22px;
  border-radius: 10px; background: rgba(22,140,145,.9); }

.scene { position: absolute; inset: 0; }
.stage { position: absolute; left: 120px; width: 660px; top: 470px; height: 620px; }
.lines { position: absolute; left: 120px; width: 700px; top: 836px; }
.lines.solo { top: 880px; }
.line { opacity: 0; position: relative; display: table; margin-bottom: 18px; padding: 14px 26px 16px;
  font-weight: 800; font-size: 54px; line-height: 1.12; letter-spacing: -.01em;
  background: rgba(11,35,65,.78); border-left: 6px solid var(--teal); border-radius: 6px; }
.line.gold { border-left-color: var(--gold); }
.line em { font-style: normal; color: var(--gold); }
.rule { position: absolute; left: 26px; right: 26px; bottom: 6px; height: 5px; background: var(--gold);
  transform-origin: 0 50%; border-radius: 3px; }
.rule.wide { position: relative; display: block; left: 0; right: 0; width: 100%; margin: 18px 0 30px; }
.kicker { opacity: 0; font-size: 34px; font-weight: 700; letter-spacing: .08em; text-transform: uppercase;
  color: var(--teal); margin-bottom: 22px; }
.kicker.gold { color: var(--gold); letter-spacing: .02em; text-transform: none; font-size: 36px; margin-top: 26px; }
.gold { color: var(--gold); }

/* journey */
.jcard { opacity: 0; position: absolute; left: 0; top: 0; width: 660px; height: 440px; display: flex; gap: 30px; align-items: center; }
.photo { flex: 0 0 auto; height: 440px; overflow: hidden; border-radius: 14px;
  box-shadow: 0 18px 50px rgba(0,0,0,.45), 0 0 0 3px rgba(245,247,250,.12); }
.photo img { display: block; height: 440px; width: auto; transform-origin: 50% 40%; }
.ptext { opacity: 0; display: flex; flex-direction: column; gap: 12px; }
.ptext b { font-size: 40px; line-height: 1.12; font-weight: 800; color: var(--white); }
.ptext span { font-size: 30px; line-height: 1.25; color: var(--gold); font-weight: 600; }
.jtrack { position: absolute; left: 0; top: 480px; width: 660px; height: 4px; background: rgba(245,247,250,.15); border-radius: 2px; }
#j-progress { position: absolute; inset: 0; background: var(--teal); transform-origin: 0 50%; }
.jtrack b { position: absolute; top: -7px; width: 18px; height: 18px; border-radius: 50%; background: rgba(245,247,250,.35); }
#jdot1 { left: 0; } #jdot2 { left: 321px; } #jdot3 { left: 642px; }

/* course */
.brand { font-weight: 900; font-size: 104px; line-height: 1; letter-spacing: -.02em; margin-top: 40px; }
.brand span { display: inline-block; opacity: 0; }
.chips { display: flex; flex-direction: column; gap: 18px; align-items: flex-start; }
.chip { opacity: 0; font-size: 38px; font-weight: 700; padding: 14px 26px; border-radius: 999px;
  border: 3px solid rgba(245,247,250,.35); }
.chip.teal { background: var(--teal); border-color: var(--teal); }

/* learn */
.cell { opacity: 0; position: absolute; left: 0; top: 10px; width: 660px; border-radius: 14px; overflow: hidden;
  background: #F5F7FA; color: #0B2341; box-shadow: 0 18px 50px rgba(0,0,0,.45); }
.cell-tag { font-size: 26px; font-weight: 700; letter-spacing: .06em; text-transform: uppercase;
  padding: 16px 26px; background: var(--teal); color: #F5F7FA; }
.cell pre { font-family: "JetBrains Mono", "IBM Plex Mono", "DejaVu Sans Mono", monospace; font-size: 46px;
  padding: 30px 26px 22px; font-weight: 600; }
.fn { color: #1b5f9e; } .str { color: #a3341f; }
.cell-out { opacity: 0; font-family: "JetBrains Mono", "IBM Plex Mono", "DejaVu Sans Mono", monospace; font-size: 44px;
  padding: 8px 26px 28px; border-top: 2px dashed rgba(11,35,65,.2); margin: 0 26px; padding-left: 0; }
.cell-out small { display: block; font-family: Inter, sans-serif; font-size: 22px; font-weight: 700; letter-spacing: .1em;
  text-transform: uppercase; color: var(--teal); margin: 14px 0 6px; }
.stages { position: absolute; left: 0; top: 0; width: 660px; }
.srow { opacity: 0; display: flex; align-items: center; gap: 22px; height: 78px; border-bottom: 2px solid rgba(245,247,250,.12); }
.srow b { font-size: 34px; font-weight: 900; color: var(--gold); width: 58px; }
.srow span { font-size: 33px; font-weight: 600; }

/* method */
#ai-block { position: absolute; left: 0; top: 10px; width: 660px; }
.pill { opacity: 0; font-size: 40px; font-weight: 700; padding: 18px 28px; border-radius: 14px; margin-bottom: 20px; }
.pill.yes { background: rgba(22,140,145,.9); }
.pill.no { background: rgba(245,247,250,.08); border: 3px solid rgba(245,247,250,.3); color: rgba(245,247,250,.9); }
.mrow { opacity: 0; position: absolute; left: 0; top: 340px; width: 660px; display: flex; align-items: center;
  justify-content: space-between; }
.mrow b { font-size: 25px; font-weight: 900; letter-spacing: .08em; padding: 12px 12px; border-radius: 10px;
  border: 3px solid var(--teal); background: rgba(22,140,145,.18); color: var(--white); }
.mrow i { font-style: normal; font-size: 26px; color: var(--gold); }

/* chapter */
.reasons { position: absolute; left: 0; top: 0; width: 660px; }
.reasons div { opacity: 0; font-size: 42px; font-weight: 700; padding: 10px 0 10px 28px; margin-bottom: 8px;
  border-left: 6px solid var(--teal); }
#r-exp { position: absolute; top: 320px; left: 0; width: 660px; }

/* cta */
.shots { position: absolute; left: -10px; top: 0; width: 760px; height: 440px; }
.shot { opacity: 0; position: absolute; left: 0; top: 0; width: 720px; overflow: hidden; border-radius: 14px;
  background: #fff; box-shadow: 0 22px 60px rgba(0,0,0,.55), 0 0 0 2px rgba(245,247,250,.18); }
.shot img { display: block; width: 720px; }
.cta-url, .end-url { opacity: 0; font-weight: 700; color: var(--white); }
.cta-url { position: absolute; left: 0; top: 462px; font-size: 28px; line-height: 1.25; }
.cta-url span, .end-url span { display: block; }

#endcard { opacity: 0; position: absolute; inset: 0; z-index: 10; background:
  radial-gradient(90% 60% at 50% 30%, #12335c 0%, #0B2341 60%, #071629 100%); }
#endcard > * { position: absolute; left: 120px; width: 660px; }
.brand.big { top: 300px; font-size: 128px; margin: 0; }
.end-tag { opacity: 0; top: 590px; font-size: 31px; font-weight: 800; letter-spacing: .04em; color: var(--gold); }
.end-free { opacity: 0; top: 650px; font-size: 34px; font-weight: 600; }
.end-start { opacity: 0; top: 724px; display: inline-block; width: auto !important; font-size: 36px; font-weight: 900;
  letter-spacing: .1em; background: var(--teal); padding: 18px 34px; border-radius: 12px; transform-origin: 0 50%; }
.end-url { top: 850px; font-size: 33px; line-height: 1.3; padding: 20px 22px; background: rgba(245,247,250,.07);
  border: 2px solid rgba(212,163,67,.55); border-radius: 14px; width: 660px; }
.end-bio { opacity: 0; top: 1100px; font-size: 30px; color: rgba(245,247,250,.8); }

/* captions: bottom edge at y 1248, inside x 120-780 */
#captions { position: absolute; inset: 0; pointer-events: none; z-index: 20; }
.cap { position: absolute; left: 120px; width: 660px; top: 1090px; height: 158px; display: flex;
  align-items: flex-end; justify-content: center; text-align: center; opacity: 0; visibility: hidden; }
.cap span { display: inline-block; font-weight: 700; font-size: 48px; line-height: 1.18; color: #fff;
  padding: 8px 18px 10px; border-radius: 10px; background: rgba(7,22,41,.42);
  text-shadow: 0 2px 4px rgba(0,0,0,.85), 0 0 18px rgba(0,0,0,.45); }
#fade-black { position: absolute; inset: 0; background: #000; opacity: 0; pointer-events: none; z-index: 30; }
"""


def css() -> str:
    return CSS.replace("CARD_BG", CARD_BG)


def main() -> None:
    build_timeline()
    html = f"""<!doctype html>
<html lang="en-GB">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width={W}, height={H}">
<title>Python After 50 — launch video</title>
<!-- Generated by build.py ({TIMING_SOURCE} timing). Edit build.py, not this file. -->
<style>{css()}</style>
<script src="assets/gsap.min.js"></script>
</head>
<body>
<div id="root" data-composition-id="main" data-start="0" data-duration="{DURATION:.2f}"
     data-width="{W}" data-height="{H}" data-fps="{FPS}">
{markup()}
</div>
<script>
  window.__timelines = window.__timelines || {{}};
  const tl = gsap.timeline({{ paused: true }});
  {chr(10).join('  ' + j for j in JS)}
  window.__timelines["main"] = tl;
</script>
</body>
</html>
"""
    (HERE / "index.html").write_text(html)
    (HERE / "timing.json").write_text(json.dumps({
        "source": TIMING_SOURCE, "duration": DURATION, "last_word": LAST_WORD,
        "scenes": {k: b for (k, _), b in zip(SCENES, BOUNDS)},
        "captions": caption_groups(),
        "music_cues": {"lift": BOUNDS[3][0], "peak": at("chapter", "Learning"), "end": LAST_WORD},
    }, indent=1))
    print(f"{TIMING_SOURCE} timing · duration {DURATION:.1f}s · last word {LAST_WORD:.1f}s · "
          f"{len(WORDS)} words · {len(caption_groups())} caption groups")
    for (k, _), (s, e) in zip(SCENES, BOUNDS):
        print(f"  {k:8s} {s:6.1f} → {e:6.1f}  ({e - s:4.1f}s)")


if __name__ == "__main__":
    main()
