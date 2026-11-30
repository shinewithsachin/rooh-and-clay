// Renders a design page (navratri.html, navratri-day.html?day=2, ...) with headless Chrome.
//   node render.mjs frames <page> <format> <t1,t2,...> <outDir>   preview stills at times (seconds)
//   node render.mjs still  <page> <format> <t> <out.png>          one still (feed post, reel cover)
//   node render.mjs video  <page> <format> <out.mp4> <ffmpeg.exe> [fps]
// <format> is reel (1080x1920), cover (1080x1920) or post (1080x1350).
import puppeteer from 'puppeteer-core';
import { spawn } from 'node:child_process';
import { writeFileSync, mkdirSync } from 'node:fs';
import { pathToFileURL, fileURLToPath } from 'node:url';
import path from 'node:path';

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const HERE = path.dirname(fileURLToPath(import.meta.url));
const SIZES = { reel: [1080, 1920], cover: [1080, 1920], post: [1080, 1350] };
const [mode, page, format, ...args] = process.argv.slice(2);
if (!SIZES[format]) throw new Error('unknown format ' + format);

const browser = await puppeteer.launch({
  executablePath: CHROME, headless: true,
  args: ['--allow-file-access-from-files', '--force-color-profile=srgb', '--hide-scrollbars'],
});
async function open() {
  const [file, query = ''] = page.split('?');
  const tab = await browser.newPage();
  const [w, h] = SIZES[format];
  await tab.setViewport({ width: w, height: h, deviceScaleFactor: 1 });
  const qs = new URLSearchParams(query); qs.set('format', format);
  await tab.goto(pathToFileURL(path.join(HERE, file)).href + '?' + qs, { waitUntil: 'load' });
  await tab.evaluate(() => window.ready);
  return tab;
}
async function shot(tab, seconds) {
  await tab.evaluate((ms) => new Promise((r) => { window.seek(ms); requestAnimationFrame(() => requestAnimationFrame(r)); }), seconds * 1000);
  return tab.screenshot({ type: 'png' });
}

try {
  if (mode === 'frames') {
    const [times, outDir] = args;
    mkdirSync(outDir, { recursive: true });
    const tab = await open();
    for (const t of times.split(',').map(Number)) writeFileSync(path.join(outDir, `${format}-${t.toFixed(1)}s.png`), await shot(tab, t));
  } else if (mode === 'still') {
    const [t, out] = args;
    writeFileSync(out, await shot(await open(), Number(t)));
  } else if (mode === 'video') {
    const [out, ffmpeg, fpsArg = '30'] = args;
    const fps = Number(fpsArg);
    const tab = await open();
    const total = await tab.evaluate(() => window.TOTAL);
    const frames = Math.round(total * fps);
    const ff = spawn(ffmpeg, [
      '-y', '-loglevel', 'error',
      '-f', 'image2pipe', '-framerate', String(fps), '-i', '-',
      '-f', 'lavfi', '-i', 'anullsrc=channel_layout=stereo:sample_rate=44100',
      '-map', '0:v', '-map', '1:a', '-shortest',
      '-c:v', 'libx264', '-preset', 'slow', '-crf', '16', '-pix_fmt', 'yuv420p', '-profile:v', 'high', '-level', '4.1',
      '-r', String(fps), '-c:a', 'aac', '-b:a', '128k', '-movflags', '+faststart', out,
    ], { stdio: ['pipe', 'inherit', 'inherit'] });
    const started = Date.now();
    for (let f = 0; f < frames; f++) {
      const buf = await shot(tab, f / fps);
      if (!ff.stdin.write(buf)) await new Promise((r) => ff.stdin.once('drain', r));
      if (f % 90 === 0) console.log(`frame ${f}/${frames} (${((Date.now() - started) / 1000).toFixed(0)}s)`);
    }
    ff.stdin.end();
    const code = await new Promise((r) => ff.on('close', r));
    if (code !== 0) throw new Error('ffmpeg exited with ' + code);
    console.log(`done: ${frames} frames in ${((Date.now() - started) / 1000).toFixed(0)}s -> ${out}`);
  } else {
    throw new Error('unknown mode ' + mode);
  }
} finally {
  await browser.close();
}
