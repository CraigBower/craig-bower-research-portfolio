# Conversation summary: Python After 50 launch video

_Context file for a future conversation (December 2026)._

## Goal
A 9:16 promotional video (~110–120 s) introducing **Python After 50**, a free course by
Dr Craig Bower (https://craigbower.github.io/craig-bower-research-portfolio/python-after-50/),
presented by Craig's personal HeyGen avatar. ChatGPT wrote a long production brief to paste
into HeyGen. It did not work on HeyGen's free plan.

## Diagnosis
- The ChatGPT text is a production brief, not something HeyGen executes. The free AI Studio
  turns a **script** into an avatar clip. Most of the brief (licensed music, uploaded-photo
  sequences, split-screen motion graphics, branded end card, caption styling, 1080p) is
  either not in the free plan or not something any prompt-to-video tool does reliably.
  [Likely]: exact free-plan limits (length cap, watermark, 720p) were not verified in-session.
- Fix: split the job. HeyGen makes **only** the talking-head clip on a navy (#0B2341)
  background. Everything else is a locally rendered HyperFrames composition.

## What was built (repo: `python-after-50/_launch-video/`, branch `claude/wizardly-babbage-r5x4di`)
- `build.py` (Python): narration script; word timings (synthetic ~145 wpm, or aligned from
  `assets/transcript.json` using difflib); scene bounds anchored to spoken words; caption
  grouping (balanced DP split, ≤36 chars, never ends on a function word or splits
  "Python After 50"); generates `index.html` (HyperFrames format: one paused GSAP timeline,
  `class="clip"` timing) and `timing.json`.
- `render.mjs` (Node + Playwright + ffmpeg): frame-stepping renderer; swaps the avatar
  `<video>` for pre-decoded frames (headless Chromium lacks H.264); mixes avatar voice and
  optional music (0.14, fades), loudnorm −16 LUFS.
- `transcribe.py`: faster-whisper word timestamps → `assets/transcript.json` (untested
  in-session: model download not possible there).
- `HEYGEN_AVATAR_BRIEF.md`: the short, free-plan HeyGen instructions + exact script.
- `README.md`: workflow steps.
- Preview render with a labelled avatar placeholder: `renders/python-after-50-preview.mp4`
  (git-ignored; 1080×1920, 30 fps, ~116.5 s, silent).

## Layout
- Two states: **full** (Craig fills the frame, kinetic titles over the chest band) and
  **split** (Craig in the top ~610 px; a navy stage panel rises for the visuals).
- Scenes: hook (full) → journey photos (split) → why (full) → course reveal (split) →
  roadmap + `print("Hello World!")` (split) → Predict→Write→Run→Explain (split) →
  next chapter (split, then full punch-in on "Learning has no age limit.") →
  CTA + URL (split) → end card (URL visible ≥ 6 s).
- Safe zone: text within y 288–1248, x 120–780 below y 840. Captions bottom-aligned at y 1248.

## Decisions and caveats raised
- End card says "New free lessons **planned** every week": the site calls the schedule
  "a roadmap rather than a fixed release guarantee".
- Narration changed (at Craig's request) from "failed a coding interview" to "failed a coding
  task", matching the course page. Scene 3 therefore opens "That experience made me think."
  (was "That interview made me think."); the hook title reads "A failed coding task."
- The narration's topic order differs from the roadmap order; on-screen rows follow the site.
- The career photos are low resolution (231–322 px wide) and are shown at ~1.2–1.3× upscale.
- No stock photos of older adults and no invented UI. Scene 7 is typographic.
- The HyperFrames CLI launcher was blocked by this session's permission check, so the
  composition was hand-authored and rendered with the custom renderer. Lint/`check` from
  the official CLI has not been run on it.
- github.io was blocked from this session, so there is no real website screenshot yet:
  drop one at `assets/site-home.png`.
- Music: none included (no licensed source available here). Add `assets/music.mp3`.

## Next steps for Craig
1. Make the avatar clip in HeyGen per `HEYGEN_AVATAR_BRIEF.md` → `assets/craig-avatar.mp4`.
2. `python3 transcribe.py` → `python3 build.py` → `node render.mjs`.
3. Add music (`assets/music.mp3`) if wanted and re-render.

## Update: real HeyGen clip received
- Craig found the step-by-step instructions too complicated; agreed split: Craig only makes
  the HeyGen clip and uploads it; Claude does everything else.
- Clip received: 720×1280, 25 fps, 63.8 s, **white background** (not navy), HeyGen watermark
  bottom right, and a **condensed ~115-word script** covering all 8 scenes (not the long
  script). `SCENES` in `build.py` now holds the words actually spoken.
- Transcribed with faster-whisper `small.en` (needed huggingface.co + HF CDN hosts added to
  the `hyperflux` environment). `transcribe.py` now decodes audio with ffmpeg (PyAV
  incompatibility). `build.py` corrects recogniser timings using ffmpeg silence detection.
- Layout redesigned: Craig in a rounded white card on navy (full card y 40–1080 at 0.9
  scale; split card y 40–610 at 0.78), titles over his chest in full layout, visuals below
  in split layout. Code cell + Predict→Write→Run→Explain moved to the method scene.
- HeyGen watermark kept visible on the card (not removed: free-plan terms).
- Craig found the white background too stark: `key.py` (numpy + scipy) replaces white connected
  to the frame edge with navy #11305A (soft 4 px edge, colour taken from inside the outline to
  avoid a fringe) and redraws the HeyGen watermark as a light mark so it stays visible →
  `assets/craig-avatar-navy.mp4` (git-ignored). build.py/render.mjs use it when present.
- Website screenshot supplied by Craig; cropped hero (headline + Start Episode 1) used in CTA.
- Final video: `renders/python-after-50.mp4`, 1080×1920, 30 fps, ~70 s, voice normalised to
  −16 LUFS, no music.

## Update: music, section context, screenshots, circle avatar
Craig asked for background music, context at the start of each section, several
overlapping screenshots, a circular avatar that moves aside for visuals, and a more
English voice.
- **Voice:** this cannot be fixed afterwards. Replacing the audio breaks the lip sync,
  and HeyGen voices the avatar from the voice chosen in HeyGen. Fix: in HeyGen choose
  an English (UK) male voice, re-export the same script and upload it. The pipeline
  then re-runs: `transcribe.py` → `key.py` → `build.py` → `music.py` → `render.mjs`.
- **Circle avatar:** `#craig-mover` (600 px circle, gold border) tweens between the
  centre (hook, "why", the "no age limit" punch) and the top right (x 760–1010,
  y 175–425) whenever visuals are on screen. The HeyGen watermark stays visible at the
  circle's lower right.
- **Section headers:** "NN / 08" plus a title and subtitle for each section (`SECTIONS`).
- **Screenshots:** four site screenshots in `assets/screens/` stack as overlapping cards
  in the CTA. The earlier card dims and each card pans slowly. The URL appears below them.
- **Music:** `music.py` writes original procedural music timed to `timing.json` cues
  (lift at the course reveal 20.0 s, peak at "Learning" 50.0 s, end 63.3 s). It measures
  −21 LUFS before mixing.
- Duration ~69.9 s (last word 63.4 s + 6.5 s end card).

## Update: bigger text and a title card before every section
Craig said the text was too small and asked for each section to open on a screen with
just its header.
- **Title cards:** full-screen card (big gold "02 / 08", title 112 px, gold rule, subtitle)
  for sections 2–8, 1.4 s each. No title card for the hook: it would cost the first
  seconds of attention.
- **Pausing for the cards:** the avatar clip is cut at the middle of the silence before
  each section (frame-aligned at 25 fps). The last frame is held for 1.4 s and silence
  is inserted (`ffmpeg trim/tpad/atrim/apad/concat` → `assets/craig-avatar-paced.mp4`,
  cached with a stamp file). Every word time is shifted by the number of preceding cuts
  × 1.4 s, so the anchors and captions still land on the right words. Checked with
  silencedetect: every card interval lies inside a silence of the paced clip.
- Duration is now **79.7 s** (last word 73.2 s). Music cues regenerated: lift 22.2 s,
  peak 58.0 s, end 73.2 s.
- **Text sizes:** roughly 1.2–1.4× larger throughout. Content width went from 660 to
  780 px (x 120–900), and captions went from 48 to 54 px. The in-scene header is now
  number plus title only (the card gives the subtitle).
- Pushback given: the empty bottom third is not usable. Reels and TikTok cover it with
  the caption text and buttons, so content still ends above y 1248. The extra size
  came from width and from the space freed by the cards.
