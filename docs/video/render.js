// Render demo.html to an MP4, frame by frame, with headless Edge (or Chrome) and ffmpeg.
//
//   node docs/video/render.js --work <temp folder> [--stills 3,12.5,40] [--out docs/video/ai-news-mcp-demo.mp4]
//
// Environment: PUPPETEER_CORE (path to the puppeteer-core package), BROWSER (path to msedge.exe or chrome.exe),
// FONTS (folder with inter-latin.woff2, inter-latin-ext.woff2, sora-latin.woff2).
// The page exposes window.render(t); a frame identical to the one before is copied instead of captured again.

const fs = require("fs");
const path = require("path");
const { execFileSync } = require("child_process");

const puppeteer = require(process.env.PUPPETEER_CORE || "puppeteer-core");
const BROWSER = process.env.BROWSER || "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const FONTS = process.env.FONTS;
const FPS = 30;
const HERE = __dirname;

const args = Object.fromEntries(process.argv.slice(2).reduce((acc, a, i, all) =>
  a.startsWith("--") ? [...acc, [a.slice(2), all[i + 1]]] : acc, []));
const work = path.resolve(args.work);
const out = path.resolve(args.out || path.join(HERE, "ai-news-mcp-demo.mp4"));

function preparePage() {
  const page = path.join(work, "page");
  fs.mkdirSync(path.join(page, "fonts"), { recursive: true });
  for (const f of ["demo.html", "scenes.js"]) fs.copyFileSync(path.join(HERE, f), path.join(page, f));
  if (FONTS) for (const f of fs.readdirSync(FONTS)) fs.copyFileSync(path.join(FONTS, f), path.join(page, "fonts", f));
  return "file:///" + path.join(page, "demo.html").replace(/\\/g, "/");
}

(async () => {
  const url = preparePage();
  const browser = await puppeteer.launch({ executablePath: BROWSER, headless: true,
    args: ["--hide-scrollbars", "--force-color-profile=srgb", "--font-render-hinting=none"] });
  const page = await browser.newPage();
  await page.setViewport({ width: 1920, height: 1080, deviceScaleFactor: 1 });
  await page.goto(url, { waitUntil: "load" });
  await page.evaluate(async () => { await document.fonts.ready; });
  const loaded = await page.evaluate(() => [...document.fonts].filter(f => f.status === "loaded").map(f => f.family));
  const duration = await page.evaluate(() => window.DURATION);
  console.log(`duration ${duration} s, fonts loaded: ${[...new Set(loaded)].join(", ") || "none"}`);

  if (args.stills) {
    const dir = path.join(work, "stills");
    fs.mkdirSync(dir, { recursive: true });
    for (const t of args.stills.split(",").map(Number)) {
      await page.evaluate(t => window.render(t), t);
      await page.screenshot({ path: path.join(dir, `t${String(t).padStart(5, "0")}.png`) });
    }
    console.log(`stills in ${dir}`);
    await browser.close();
    return;
  }

  const frames = path.join(work, "frames");
  fs.rmSync(frames, { recursive: true, force: true });
  fs.mkdirSync(frames, { recursive: true });
  const total = Math.round(duration * FPS);
  let previous = null, captured = 0;
  for (let f = 0; f < total; f++) {
    const file = path.join(frames, `${String(f).padStart(5, "0")}.png`);
    const state = await page.evaluate(t => window.render(t), f / FPS);
    if (state === previous) {
      fs.copyFileSync(path.join(frames, `${String(f - 1).padStart(5, "0")}.png`), file);
    } else {
      await page.screenshot({ path: file });
      captured++;
    }
    previous = state;
    if (f % 300 === 0) console.log(`frame ${f}/${total}`);
  }
  await browser.close();
  console.log(`${total} frames, ${captured} captured`);

  execFileSync("ffmpeg", ["-y", "-loglevel", "error", "-framerate", String(FPS), "-i", path.join(frames, "%05d.png"),
    "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-tune", "stillimage", "-pix_fmt", "yuv420p",
    "-movflags", "+faststart", "-r", String(FPS), out], { stdio: "inherit" });
  console.log(`video: ${out}`);
})().catch(e => { console.error(e); process.exit(1); });
