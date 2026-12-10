# HeyGen: what to make (free plan)

HeyGen makes **one thing only**: Craig's avatar speaking the narration on a plain
navy background. Everything else (photos, titles, captions, music, end card,
transitions) is added afterwards by the HyperFrames composition in this folder.

Don't paste the long production brief into HeyGen. Its free AI Studio editor does
not read a production brief: it reads a script. Music, B-roll, uploaded photos,
captions and branded transitions are the parts that fail on the free plan.

## Settings (AI Studio → Create video)

| Setting | Value |
| --- | --- |
| Aspect ratio | Portrait 9:16 |
| Avatar | Craig (your own avatar), the same look in every scene |
| Voice | Craig's own voice if the plan allows it; otherwise filter the voice list by **English (UK)** and pick a mature male voice. Not a US voice: the accent cannot be changed after export without breaking the lip sync |
| Background | Solid colour **#0B2341** (navy). No image, no video, no music |
| Avatar framing | Head and shoulders, centred. Top of the head about 10% down from the top of the frame, eyes about 28–30% down, with the body filling the lower half |
| Captions / subtitles | **Off** (the composition burns in its own captions) |
| Music, B-roll, transitions | None |
| Export | MP4 at the highest resolution the plan allows (720p on Free is fine) |

Put each paragraph below in its **own scene**, so the avatar pauses naturally between
them. Paste only the spoken words, without the scene labels.

## Script

> **Note (current clip):** the export in `assets/craig-avatar.mp4` (63 s) uses a condensed
> version of this script; the exact spoken text is in `SCENES` in `build.py`. If you
> re-record, either paste that condensed text or paste the longer one below and then
> update `SCENES` to match.

### Longer version

1. I'm 50 years old. I have a PhD in mathematics, I work in artificial intelligence research, and recently, I failed a coding task.

2. My journey has taken me from signals intelligence in the Royal Signals, through ten years of teaching mathematics, to doctoral research at CERN and the Large Hadron Collider.

3. That experience made me think. Artificial intelligence is changing how we write computer programs, but knowing how to use AI and understanding what it produces are two very different things.

4. So I've created Python After 50. A completely free course for people who want to learn programming from scratch, regardless of their background or previous experience.

5. We'll begin with your very first line of Python and gradually progress through problem-solving, data analysis, functions, classes, machine learning, PyTorch and even multithreading.

6. We'll use tools like ChatGPT and Claude as learning partners, not as substitutes for thinking. You'll learn to write code, understand it, test it and build things yourself.

7. Whether you're changing career, approaching retirement, exploring a new hobby or simply curious about technology, your experience gives you something valuable to build on. Learning doesn't have an age limit.

8. New lessons are planned every week, with practical exercises and downloadable notebooks. Visit the website, try your first lesson and share the course with someone who might enjoy it. Welcome to Python After 50.

Pronunciation checks in the preview: **CERN** said as one word ("sern"), **PyTorch**
as "pie-torch", **ChatGPT** as letters. If the voice stumbles, spell the word out
phonetically in HeyGen's script only (for example "Pie Torch"); the captions take
their spelling from `build.py`, not from HeyGen.

## If the free plan refuses a ~110-second video

Make two videos instead: scenes 1–4 and scenes 5–8, with the same settings. Save
them as `part1.mp4` and `part2.mp4` and join them:

```bash
ffmpeg -i part1.mp4 -i part2.mp4 -filter_complex "[0:v][0:a][1:v][1:a]concat=n=2:v=1:a=1[v][a]" -map "[v]" -map "[a]" -c:v libx264 -crf 18 -c:a aac assets/craig-avatar.mp4
```

## Then

Save the export as `assets/craig-avatar.mp4` and follow `README.md` from step 2.
