// Deterministic frame-by-frame renderer for index.html (no HyperFrames CLI needed).
// It does what the HyperFrames runtime does: shows each .clip only inside
// [data-start, data-start + data-duration), seeks the paused GSAP timeline,
// screenshots every frame, then muxes the avatar's own audio (and music, if
// present) with ffmpeg.
//
//   node render.mjs                      -> renders/python-after-50.mp4 (30 fps)
//   node render.mjs --fps 15 --out renders/draft.mp4
//   node render.mjs --snap 2,15,40       -> renders/snap-2.0.png ... (quick look)
//
// Needs: Node 18+, Playwright (with Chromium) and ffmpeg on PATH.
import { createRequire } from "node:module";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const { chromium } = createRequire(import.meta.url)("playwright");
const arg = (k, d) => {
  const i = process.argv.indexOf(`--${k}`);
  return i > 0 ? process.argv[i + 1] : d;
};
const FPS = Number(arg("fps", 30));
const OUT = path.resolve(HERE, arg("out", "renders/python-after-50.mp4"));
const SNAP = arg("snap", null);
const AVATAR = ["craig-avatar-paced.mp4", "craig-avatar-navy.mp4", "craig-avatar.mp4"].map((f) => path.join(HERE, "assets", f))
  .find((f) => fs.existsSync(f)) ?? path.join(HERE, "assets", "craig-avatar.mp4");
const MUSIC = path.join(HERE, "assets", "music.mp3");
const hasAvatar = fs.existsSync(AVATAR);
const ff = (args) => execFileSync("ffmpeg", ["-hide_banner", "-loglevel", "error", "-y", ...args], { stdio: "inherit" });

const work = fs.mkdtempSync(path.join(os.tmpdir(), "pa50-"));
const framesDir = path.join(work, "frames");
const avatarDir = path.join(work, "avatar");
fs.mkdirSync(framesDir);
fs.mkdirSync(path.dirname(OUT), { recursive: true });

if (hasAvatar) {
  fs.mkdirSync(avatarDir);
  // 1080x1920, cover-cropped exactly like the CSS object-fit: cover.
  ff(["-i", AVATAR, "-vf", `fps=${FPS},scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920`,
      "-q:v", "3", path.join(avatarDir, "%06d.jpg")]);
}

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1080, height: 1920 }, deviceScaleFactor: 1 });
await page.goto(pathToFileURL(path.join(HERE, "index.html")).href);
await page.waitForFunction(() => !!(window.__timelines && window.__timelines.main));
await page.evaluate(() => document.fonts.ready);

const duration = await page.evaluate(() => Number(document.getElementById("root").dataset.duration));
await page.evaluate((hasAvatar) => {
  // Headless Chromium has no H.264: every <video> of the avatar is swapped for an
  // <img> with the same box, fed the pre-decoded frame for each time step.
  if (hasAvatar) {
    for (const v of document.querySelectorAll('video[src*="craig-avatar"]')) {
      const cs = getComputedStyle(v);
      const img = document.createElement("img");
      img.className = "craig-frame";
      img.style.cssText = `position:${cs.position};left:${cs.left};top:${cs.top};` +
        `width:${cs.width};height:${cs.height};object-fit:${cs.objectFit};`;
      v.after(img);
      v.style.visibility = "hidden";
    }
  }
  const clips = [...document.querySelectorAll(".clip")].map((el) => ({
    el, s: Number(el.dataset.start || 0), d: Number(el.dataset.duration || 1e9) }));
  window.__seek = async (t, src) => {
    for (const c of clips) c.el.style.display = t >= c.s && t < c.s + c.d ? "" : "none";
    window.__timelines.main.seek(t, false);
    if (src) {
      const imgs = [...document.querySelectorAll("img.craig-frame")];
      for (const img of imgs) img.src = src;
      await Promise.all(imgs.map((img) => img.decode().catch(() => {})));
    }
  };
}, hasAvatar);

const avatarCount = hasAvatar ? fs.readdirSync(avatarDir).length : 0;
const frameSrc = (i) => {
  if (!hasAvatar) return null;
  const k = Math.min(i + 1, avatarCount);   // hold the last frame if the clip is shorter
  return pathToFileURL(path.join(avatarDir, String(k).padStart(6, "0") + ".jpg")).href;
};

if (SNAP) {
  for (const s of SNAP.split(",").map(Number)) {
    await page.evaluate(([t, src]) => window.__seek(t, src), [s, frameSrc(Math.round(s * FPS))]);
    const f = path.join(HERE, "renders", `snap-${s.toFixed(1)}.png`);
    await page.screenshot({ path: f });
    console.log(f);
  }
  await browser.close();
  fs.rmSync(work, { recursive: true, force: true });
  process.exit(0);
}

const n = Math.round(duration * FPS);
const t0 = Date.now();
for (let i = 0; i < n; i++) {
  await page.evaluate(([t, src]) => window.__seek(t, src), [i / FPS, frameSrc(i)]);
  await page.screenshot({ path: path.join(framesDir, String(i).padStart(6, "0") + ".jpg"), type: "jpeg", quality: 92 });
  if (i % (FPS * 5) === 0) console.log(`frame ${i}/${n}  (${((Date.now() - t0) / 1000).toFixed(0)}s)`);
}
await browser.close();

// ---- mux: voice from the avatar clip, music at 0.14 under it, loudness ~ -16 LUFS
const inputs = ["-framerate", String(FPS), "-i", path.join(framesDir, "%06d.jpg")];
const chains = [];
let k = 1;
if (hasAvatar) { inputs.push("-i", AVATAR); chains.push(`[${k}:a]volume=1.0[v]`); k++; }
if (fs.existsSync(MUSIC)) {
  inputs.push("-stream_loop", "-1", "-i", MUSIC);
  chains.push(`[${k}:a]volume=0.14,afade=t=in:d=2,afade=t=out:st=${(duration - 4).toFixed(2)}:d=4[m]`);
  k++;
}
const audio = [];
if (chains.length) {
  const labels = chains.map((c) => c.slice(c.lastIndexOf("[")));
  const mix = labels.length > 1 ? `${labels.join("")}amix=inputs=${labels.length}:normalize=0[mx]` : `${labels[0]}anull[mx]`;
  audio.push("-filter_complex", `${chains.join(";")};${mix};[mx]loudnorm=I=-16:TP=-1.5:LRA=11[a]`,
             "-map", "0:v", "-map", "[a]", "-c:a", "aac", "-b:a", "192k");
}
ff([...inputs, ...audio, "-t", duration.toFixed(3), "-c:v", "libx264", "-preset", "medium", "-crf", "18",
    "-pix_fmt", "yuv420p", "-r", String(FPS), "-movflags", "+faststart", OUT]);
fs.rmSync(work, { recursive: true, force: true });
console.log(`wrote ${OUT}`);
