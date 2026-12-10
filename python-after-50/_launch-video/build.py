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
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
ASSETS = HERE / "assets"
W, H, FPS = 1080, 1920, 30

# ---------------------------------------------------------------- narration
SCENES = [
    ("hook", "I'm 50 years old. I have a PhD in mathematics, I work in artificial "
             "intelligence research, and recently, I failed a coding interview."),
    ("journey", "My journey has taken me from signals intelligence in the Royal "
                "Signals, through ten years of teaching mathematics, to doctoral "
                "research at CERN and the Large Hadron Collider."),
    ("why", "That interview made me think. Artificial intelligence is changing how "
            "we write computer programs, but knowing how to use AI and understanding "
            "what it produces are two very different things."),
    ("course", "So I've created Python After 50. A completely free course for people "
               "who want to learn programming from scratch, regardless of their "
               "background or previous experience."),
    ("learn", "We'll begin with your very first line of Python and gradually progress "
              "through problem-solving, data analysis, functions, classes, machine "
              "learning, PyTorch and even multithreading."),
    ("method", "We'll use tools like ChatGPT and Claude as learning partners, not as "
               "substitutes for thinking. You'll learn to write code, understand it, "
               "test it and build things yourself."),
    ("chapter", "Whether you're changing career, approaching retirement, exploring a "
                "new hobby or simply curious about technology, your experience gives "
                "you something valuable to build on. Learning doesn't have an age limit."),
    ("cta", "New lessons are planned every week, with practical exercises and "
            "downloadable notebooks. Visit the website, try your first lesson and "
            "share the course with someone who might enjoy it. Welcome to Python After 50."),
]
END_HOLD = 6.5          # seconds of end card after the last word
URL = "https://craigbower.github.io/craig-bower-research-portfolio/python-after-50/"

# Where Craig's face sits in the 1080x1920 avatar export (fraction of height).
# Re-measure after the real clip arrives and re-run the build.
FACE_CY = 0.30
TOP_WINDOW = 610        # height of Craig's window in the split layout (px)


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


TRANSCRIPT = ASSETS / "transcript.json"
WORDS = transcript_words(TRANSCRIPT) if TRANSCRIPT.exists() else synthetic_words()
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


# Layouts: "full" = Craig fills the frame; "split" = Craig in the top window,
# a navy stage panel rises over his lower body for the visuals.
PANEL_FULL_Y = 1080                   # panel pushed down: only a soft foot fade
PANEL_SPLIT_Y = 0
SPLIT_SCALE = 1.0
SPLIT_Y = round((TOP_WINDOW * 0.58) - FACE_CY * H * SPLIT_SCALE)


def layout(name: str, t: float, d: float = 0.7, punch: float = 1.0) -> None:
    if name == "full":
        tw("to", "#craig-move", {"y": 0, "scale": punch, "duration": d,
                                 "ease": "power2.inOut"}, t=t)
        tw("to", "#stage-panel", {"y": PANEL_FULL_Y, "duration": d,
                                  "ease": "power2.inOut"}, t=t)
    else:
        tw("to", "#craig-move", {"y": SPLIT_Y, "scale": SPLIT_SCALE, "duration": d,
                                 "ease": "power2.inOut"}, t=t)
        tw("to", "#stage-panel", {"y": PANEL_SPLIT_Y, "duration": d,
                                  "ease": "power2.inOut"}, t=t)


def build_timeline() -> None:
    b = dict(zip([k for k, _ in SCENES], BOUNDS))
    JS.append(f'tl.set("#craig-move", {{y: 0, scale: 1, transformOrigin: "50% {FACE_CY*100:.0f}%"}}, 0);')
    JS.append(f'tl.set("#stage-panel", {{y: {PANEL_FULL_Y}}}, 0);')
    # Slow drift of the background light so no frame is ever static.
    tw("fromTo", "#glow-a", {"x": -120, "y": 0}, {"x": 140, "y": 260, "duration": DURATION,
                                                  "ease": "none"}, t=0)
    tw("fromTo", "#glow-b", {"x": 80, "y": 0}, {"x": -160, "y": -220, "duration": DURATION,
                                                "ease": "none"}, t=0)
    # A very slow push on Craig during the hook.
    tw("fromTo", "#craig-zoom", {"scale": 1.0}, {"scale": 1.045, "duration": b["hook"][1],
                                                 "ease": "none"}, t=0)

    # 1 HOOK --------------------------------------------------------------
    rise("#h1", at("hook", "PhD"))
    rise("#h2", at("hook", "artificial"))
    t3 = at("hook", "failed")
    tw("to", "#h1, #h2", {"opacity": 0.45, "duration": 0.4}, t=t3 - 0.1)
    rise("#h3", t3, d=0.7)
    tw("fromTo", "#h3-rule", {"scaleX": 0}, {"scaleX": 1, "duration": 0.8,
                                             "ease": "power2.out"}, t=at("hook", "interview") + 0.2)
    fade_out("#hook-lines", b["hook"][1] - 0.4)

    # 2 JOURNEY -----------------------------------------------------------
    layout("split", b["journey"][0] - 0.2)
    rise("#j-kicker", b["journey"][0] + 0.4)
    marks = [at("journey", "signals"), at("journey", "teaching"), at("journey", "CERN")]
    marks[0] = min(marks[0], at("journey", "signals") - 0.3)
    ends = [marks[1], marks[2], b["journey"][1]]
    for i, (s, e) in enumerate(zip(marks, ends), 1):
        tw("fromTo", f"#j{i}", {"opacity": 0}, {"opacity": 1, "duration": 0.7,
                                                "ease": "power1.inOut"}, t=s - 0.2)
        tw("fromTo", f"#j{i} .photo img", {"scale": 1.0}, {"scale": 1.07, "duration": e - s + 1,
                                                          "ease": "none"}, t=s - 0.2)
        rise(f"#j{i} .ptext", s + 0.15, y=18)
        tw("to", f"#jdot{i}", {"backgroundColor": "#D4A343", "scale": 1.25,
                               "duration": 0.4}, t=s)
        if i < 3:
            tw("to", f"#j{i}", {"opacity": 0, "duration": 0.7, "ease": "power1.inOut"}, t=e - 0.2)
    tw("fromTo", "#j-progress", {"scaleX": 0}, {"scaleX": 1, "duration": b["journey"][1] - marks[0],
                                                "ease": "none"}, t=marks[0])
    fade_out("#journey-stage", b["journey"][1] - 0.35)

    # 3 WHY ---------------------------------------------------------------
    layout("full", b["why"][0] - 0.2)
    rise("#w1", at("why", "Artificial"))
    tw("to", "#w1", {"opacity": 0.45, "duration": 0.4}, t=at("why", "understanding") - 0.1)
    rise("#w2", at("why", "understanding"), d=0.7)
    tw("fromTo", "#w2-rule", {"scaleX": 0}, {"scaleX": 1, "duration": 0.8, "ease": "power2.out"},
       t=at("why", "different"))
    fade_out("#why-lines", b["why"][1] - 0.4)

    # 4 COURSE ------------------------------------------------------------
    layout("split", b["course"][0] - 0.2)
    tc = at("course", "Python")
    tw("fromTo", "#brand-word span", {"opacity": 0, "y": 40},
       {"opacity": 1, "y": 0, "duration": 0.7, "ease": "power3.out", "stagger": 0.12}, t=tc)
    tw("fromTo", "#brand-rule", {"scaleX": 0}, {"scaleX": 1, "duration": 0.9, "ease": "power2.out"},
       t=tc + 0.5)
    rise("#chip-free", at("course", "completely"))
    rise("#chip-exp", at("course", "regardless"))
    fade_out("#course-stage", b["course"][1] - 0.35)

    # 5 LEARN -------------------------------------------------------------
    tl0 = at("learn", "first")
    rise("#cell", tl0 - 0.2)
    tw("fromTo", "#cell-code", {"clipPath": "inset(0% 100% 0% 0%)"},
       {"clipPath": "inset(0% 0% 0% 0%)", "duration": 0.9, "ease": "steps(20)"}, t=tl0 + 0.2)
    rise("#cell-out", at("learn", "Python") + 0.3, y=10)
    t_list = at("learn", "problem")
    fade_out("#cell", t_list - 0.5)
    t_end = at("learn", "multithreading", edge="end")
    step = (t_end - t_list) / 5.0
    for i in range(6):
        rise(f"#st{i+1}", t_list - 0.1 + i * step, d=0.45, y=16)
    fade_out("#learn-stage", b["learn"][1] - 0.35)

    # 6 METHOD ------------------------------------------------------------
    rise("#ai-names", at("method", "ChatGPT") - 0.1)
    rise("#ai-yes", at("method", "partners") - 0.1)
    rise("#ai-no", at("method", "substitutes") - 0.1)
    t_m = at("method", "You'll")
    fade_out("#ai-block", t_m - 0.3)
    anchors = [at("method", "You'll"), at("method", "write"), at("method", "test"),
               at("method", "understand")]
    anchors = sorted(anchors)
    for i, a_ in enumerate(anchors):
        rise(f"#m{i+1}", a_, d=0.45, y=14)
    tw("to", "#m4 .step", {"backgroundColor": "#D4A343", "color": "#0B2341", "duration": 0.4},
       t=at("method", "build"))
    fade_out("#method-stage", b["method"][1] - 0.35)

    # 7 CHAPTER -----------------------------------------------------------
    for i, key in enumerate(["changing", "approaching", "exploring", "simply"]):
        rise(f"#r{i+1}", at("chapter", key) - 0.1, d=0.45, y=14)
    rise("#r-exp", at("chapter", "experience") - 0.1)
    t_lim = at("chapter", "Learning")
    fade_out("#chapter-stage", t_lim - 0.45)
    layout("full", t_lim - 0.45, d=0.8, punch=1.1)
    rise("#age-line .line", t_lim + 0.1, d=0.8)
    tw("fromTo", "#age-rule", {"scaleX": 0}, {"scaleX": 1, "duration": 0.9, "ease": "power2.out"},
       t=at("chapter", "limit"))
    fade_out("#age-line", b["chapter"][1] - 0.35)

    # 8 CTA ---------------------------------------------------------------
    layout("split", b["cta"][0] - 0.2)
    rise("#site", b["cta"][0] + 0.2)
    if (ASSETS / "site-home.png").exists():
        tw("fromTo", "#site-shot img", {"y": 0}, {"y": -120, "duration": 9, "ease": "sine.inOut"},
           t=b["cta"][0] + 0.6)
    t_visit = at("cta", "Visit")
    rise("#cta-url", t_visit - 0.1)
    rise("#cta-share", at("cta", "share") - 0.1)
    # End card: rises over everything after the last word.
    t_end = at("cta", "Welcome") - 0.25
    tw("fromTo", "#endcard", {"opacity": 0}, {"opacity": 1, "duration": 0.8, "ease": "power2.out"},
       t=t_end)
    tw("fromTo", "#end-word span", {"opacity": 0, "y": 40},
       {"opacity": 1, "y": 0, "duration": 0.7, "ease": "power3.out", "stagger": 0.12}, t=t_end + 0.2)
    rise("#end-tag", t_end + 0.8)
    rise("#end-free", t_end + 1.2)
    rise("#end-start", t_end + 1.6)
    rise("#end-url", t_end + 2.0)
    rise("#end-bio", t_end + 2.6)
    tw("fromTo", "#end-start", {"scale": 1}, {"scale": 1.04, "duration": 0.9, "yoyo": True,
                                              "repeat": 3, "ease": "sine.inOut"}, t=t_end + 2.4)
    tw("to", "#fade-black", {"opacity": 1, "duration": 0.9, "ease": "power1.in"}, t=DURATION - 1.0)

    # Captions --------------------------------------------------------------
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


def markup() -> str:
    avatar = ASSETS / "craig-avatar.mp4"
    if avatar.exists():
        craig = (f'<video id="craig" class="clip" data-start="0" data-duration="{DURATION:.2f}" '
                 f'data-track-index="0" data-has-audio="true" playsinline '
                 f'src="assets/craig-avatar.mp4"></video>')
    else:
        craig = ('<div id="craig-placeholder"><div class="ph-face" '
                 'style="background-image:url(assets/craig-still.jpg)"></div>'
                 '<div class="ph-label">AVATAR PLACEHOLDER<br><small>Replace with the HeyGen '
                 'export:<br>assets/craig-avatar.mp4</small></div></div>')
    music = ""
    if (ASSETS / "music.mp3").exists():
        music = (f'<audio id="music" class="clip" data-start="0" data-duration="{DURATION:.2f}" '
                 f'data-track-index="5" data-volume="0.14" data-fade-in="2" data-fade-out="4" '
                 f'src="assets/music.mp3"></audio>')
    site_img = ('<img src="assets/site-home.png" alt="Python After 50 course homepage">'
                if (ASSETS / "site-home.png").exists() else
                '<div class="site-text"><div class="st-status">Free course · No prior experience '
                'needed</div><div class="st-head">Learning something new has no age limit.</div>'
                '<div class="st-btn">Start Episode 1 →</div>'
                '<div class="st-note">Add a phone screenshot as assets/site-home.png</div></div>')
    promo = ('<img id="promo" src="assets/promo.png" alt="">'
             if (ASSETS / "promo.png").exists() else "")

    caps = "".join(f'<div class="cap" id="cap{i}"><span>{esc(g["text"])}</span></div>'
                   for i, g in enumerate(caption_groups()))

    s1 = clip("s-hook", "hook", """
      <div id="hook-lines" class="lines">
        <div class="line" id="h1">A PhD.</div>
        <div class="line" id="h2">An AI researcher.</div>
        <div class="line gold" id="h3">A failed coding interview.<i id="h3-rule" class="rule"></i></div>
      </div>""")
    s2 = clip("s-journey", "journey", """
      <div id="journey-stage" class="stage">
        <div id="j-kicker" class="kicker">My journey</div>
        <div class="jcard" id="j1"><div class="photo"><img src="assets/army.png" alt="Craig in the Royal Corps of Signals"></div>
          <div class="ptext"><b>Royal Corps of Signals</b><span>Signals Intelligence</span></div></div>
        <div class="jcard" id="j2"><div class="photo"><img src="assets/graduation.png" alt="Craig at graduation"></div>
          <div class="ptext"><b>Mathematician and Educator</b><span>Ten years teaching mathematics</span></div></div>
        <div class="jcard" id="j3"><div class="photo"><img src="assets/cern.png" alt="Craig at CERN"></div>
          <div class="ptext"><b>Doctoral Research</b><span>CERN · Large Hadron Collider</span></div></div>
        <div class="jtrack"><i id="j-progress"></i><b id="jdot1"></b><b id="jdot2"></b><b id="jdot3"></b></div>
      </div>""")
    s3 = clip("s-why", "why", """
      <div id="why-lines" class="lines">
        <div class="line" id="w1">AI can generate code.</div>
        <div class="line gold" id="w2">Understanding it is <em>your</em> skill.<i id="w2-rule" class="rule"></i></div>
      </div>""")
    s4 = clip("s-course", "course", f"""
      <div id="course-stage" class="stage">{promo}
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
    s5 = clip("s-learn", "learn", f"""
      <div id="learn-stage" class="stage">
        <div id="cell" class="cell"><div class="cell-tag">Your first line of Python</div>
          <pre id="cell-code"><span class="fn">print</span>(<span class="str">"Hello World!"</span>)</pre>
          <div id="cell-out" class="cell-out"><small>Output</small>Hello World!</div></div>
        <div class="stages">{rows}</div>
      </div>""")
    s6 = clip("s-method", "method", """
      <div id="method-stage" class="stage">
        <div id="ai-block">
          <div id="ai-names" class="kicker">ChatGPT &nbsp;·&nbsp; Claude</div>
          <div id="ai-yes" class="pill yes">✓ Learning partners</div>
          <div id="ai-no" class="pill no">✗ Not substitutes for thinking</div>
        </div>
        <div class="method">
          <div id="m1"><div class="step">PREDICT</div></div>
          <div id="m2"><div class="arrow">↓</div><div class="step">WRITE</div></div>
          <div id="m3"><div class="arrow">↓</div><div class="step">RUN</div></div>
          <div id="m4"><div class="arrow">↓</div><div class="step">EXPLAIN</div></div>
        </div>
      </div>""")
    s7 = clip("s-chapter", "chapter", """
      <div id="chapter-stage" class="stage">
        <div class="reasons">
          <div id="r1">Changing career</div><div id="r2">Approaching retirement</div>
          <div id="r3">Exploring a new hobby</div><div id="r4">Simply curious</div>
        </div>
        <div id="r-exp" class="kicker gold">Your experience is something to build on.</div>
      </div>
      <div id="age-line" class="lines solo"><div class="line gold">Learning doesn't have an age limit.<i id="age-rule" class="rule"></i></div></div>""")
    s8 = clip("s-cta", "cta", f"""
      <div id="cta-stage" class="stage">
        <div id="site" class="site"><div id="site-shot">{site_img}</div></div>
        <div id="cta-url" class="cta-url">{url_lines()}</div>
        <div id="cta-share" class="kicker">Share it with someone who might enjoy it</div>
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
    <div id="craig-window"><div id="craig-move"><div id="craig-zoom">{craig}</div></div></div>
    <div id="stage-panel"></div>
    {s1}{s2}{s3}{s4}{s5}{s6}{s7}{s8}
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

#craig-window { position: absolute; inset: 0; overflow: hidden; }
#craig-move, #craig-zoom { position: absolute; inset: 0; }
#craig { position: absolute; left: 0; top: 0; width: 1080px; height: 1920px; object-fit: cover; }
#craig-placeholder { position: absolute; inset: 0;
  background: linear-gradient(180deg, #10305a 0%, #0B2341 70%); }
#craig-placeholder .ph-face { position: absolute; left: 340px; top: FACE_TOP; width: 400px; height: 400px;
  border-radius: 50%; background-size: cover; background-position: 50% 35%;
  box-shadow: 0 0 0 6px rgba(212,163,67,.6), 0 30px 80px rgba(0,0,0,.5); }
#craig-placeholder .ph-label { position: absolute; left: 0; right: 0; top: LABEL_TOP; text-align: center;
  font: 700 30px/1.3 Inter, sans-serif; letter-spacing: .12em; color: rgba(245,247,250,.55); }
#craig-placeholder .ph-label small { font-weight: 400; letter-spacing: .02em; font-size: 24px; }

#stage-panel { position: absolute; left: 0; top: 0; width: 1080px; height: 1920px;
  background: linear-gradient(180deg, rgba(11,35,65,0) 0px, rgba(11,35,65,0) PANEL_FADE_A,
  #0B2341 PANEL_FADE_B, #0B2341 100%); }

.scene { position: absolute; inset: 0; }
.stage { position: absolute; left: 120px; width: 660px; top: STAGE_TOP; height: STAGE_H; }
.lines { position: absolute; left: 110px; width: 700px; top: 690px; }
.lines.solo { top: 930px; }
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
.jcard { opacity: 0; position: absolute; left: 0; top: 70px; width: 660px; height: 380px; display: flex; gap: 30px; align-items: center; }
.photo { flex: 0 0 auto; height: 380px; overflow: hidden; border-radius: 14px;
  box-shadow: 0 18px 50px rgba(0,0,0,.45), 0 0 0 3px rgba(245,247,250,.12); }
.photo img { display: block; height: 380px; width: auto; transform-origin: 50% 40%; }
.ptext { opacity: 0; display: flex; flex-direction: column; gap: 12px; }
.ptext b { font-size: 40px; line-height: 1.12; font-weight: 800; color: var(--white); }
.ptext span { font-size: 30px; line-height: 1.25; color: var(--gold); font-weight: 600; }
.jtrack { position: absolute; left: 0; top: 478px; width: 660px; height: 4px; background: rgba(245,247,250,.15); border-radius: 2px; }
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
#promo { position: absolute; right: 0; top: 0; height: 160px; border-radius: 12px; }

/* learn */
.cell { opacity: 0; position: absolute; left: 0; top: 60px; width: 660px; border-radius: 14px; overflow: hidden;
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
.stages { position: absolute; left: 0; top: 30px; width: 660px; }
.srow { opacity: 0; display: flex; align-items: center; gap: 22px; height: 70px; border-bottom: 2px solid rgba(245,247,250,.12); }
.srow b { font-size: 34px; font-weight: 900; color: var(--gold); width: 58px; }
.srow span { font-size: 33px; font-weight: 600; }

/* method */
#ai-block { position: absolute; left: 0; top: 60px; width: 660px; }
.pill { opacity: 0; font-size: 40px; font-weight: 700; padding: 18px 28px; border-radius: 14px; margin-bottom: 20px; }
.pill.yes { background: rgba(22,140,145,.9); }
.pill.no { background: rgba(245,247,250,.08); border: 3px solid rgba(245,247,250,.3); color: rgba(245,247,250,.9); }
.method { position: absolute; left: 0; top: 10px; width: 660px; text-align: center; }
.method > div { opacity: 0; }
.step { display: inline-block; min-width: 380px; font-size: 38px; font-weight: 900; letter-spacing: .14em;
  padding: 10px 26px; border-radius: 12px; border: 3px solid var(--teal); color: var(--white); background: rgba(22,140,145,.18); }
.arrow { font-size: 28px; color: var(--gold); line-height: 1.2; }

/* chapter */
.reasons { position: absolute; left: 0; top: 20px; width: 660px; }
.reasons div { opacity: 0; font-size: 42px; font-weight: 700; padding: 10px 0 10px 28px; margin-bottom: 8px;
  border-left: 6px solid var(--teal); }
#r-exp { position: absolute; top: 330px; left: 0; width: 660px; }

/* cta */
.site { opacity: 0; position: absolute; left: 0; top: 30px; width: 660px; height: 280px; border-radius: 16px; overflow: hidden;
  background: #F5F7FA; box-shadow: 0 18px 50px rgba(0,0,0,.45); }
#site-shot img { width: 660px; display: block; }
.site-text { padding: 28px 30px; color: #0B2341; }
.st-status { font-size: 20px; font-weight: 800; letter-spacing: .09em; text-transform: uppercase; color: #2f7d4f; }
.st-head { font-size: 40px; font-weight: 800; line-height: 1.12; margin: 12px 0 16px; }
.st-btn { display: inline-block; font-size: 26px; font-weight: 700; background: #0B2341; color: #F5F7FA; padding: 10px 20px; border-radius: 8px; }
.st-note { font-size: 16px; color: rgba(11,35,65,.45); margin-top: 12px; }
.cta-url, .end-url { opacity: 0; font-weight: 700; color: var(--white); }
.cta-url { position: absolute; left: 0; top: 330px; font-size: 30px; line-height: 1.3; }
.cta-url span, .end-url span { display: block; }
#cta-share { position: absolute; left: 0; top: 500px; font-size: 26px; color: var(--gold); text-transform: none; letter-spacing: .02em; }

#endcard { opacity: 0; position: absolute; inset: 0; background:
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
#captions { position: absolute; inset: 0; pointer-events: none; }
.cap { position: absolute; left: 120px; width: 660px; top: 1090px; height: 158px; display: flex;
  align-items: flex-end; justify-content: center; text-align: center; opacity: 0; visibility: hidden; }
.cap span { display: inline-block; font-weight: 700; font-size: 48px; line-height: 1.18; color: #fff;
  padding: 8px 18px 10px; border-radius: 10px; background: rgba(7,22,41,.42);
  text-shadow: 0 2px 4px rgba(0,0,0,.85), 0 0 18px rgba(0,0,0,.45); }
#fade-black { position: absolute; inset: 0; background: #000; opacity: 0; pointer-events: none; }
"""


def css() -> str:
    face_top = FACE_CY * H - 200
    stage_top = TOP_WINDOW + 20
    return (CSS.replace("FACE_TOP", f"{face_top:.0f}px")
               .replace("LABEL_TOP", f"{face_top - 140:.0f}px")
               .replace("PANEL_FADE_A", f"{TOP_WINDOW - 150}px")
               .replace("PANEL_FADE_B", f"{TOP_WINDOW + 10}px")
               .replace("STAGE_TOP", f"{stage_top}px")
               .replace("STAGE_H", f"{1090 - stage_top}px"))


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
    }, indent=1))
    print(f"{TIMING_SOURCE} timing · duration {DURATION:.1f}s · last word {LAST_WORD:.1f}s · "
          f"{len(WORDS)} words · {len(caption_groups())} caption groups")
    for (k, _), (s, e) in zip(SCENES, BOUNDS):
        print(f"  {k:8s} {s:6.1f} → {e:6.1f}  ({e - s:4.1f}s)")


if __name__ == "__main__":
    main()
