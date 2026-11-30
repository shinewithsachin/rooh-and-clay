# Navratri creative source

- `navratri.html`: Day 1 (greeting only). Formats: `reel`, `post`.
- `navratri-day.html`: Days 2 to 9 (greeting, then the three collections and a "DM us to order" button).
  Each day's words live in the `DAYS` block near the top; add a day there. Formats: `reel`, `cover`.

`render.mjs` turns a page into PNGs and MP4s with headless Chrome and ffmpeg, for example:

    node render.mjs still "navratri-day.html?day=2" cover 8 cover.png
    node render.mjs video "navratri-day.html?day=2" reel reel.mp4 <path-to-ffmpeg.exe>

Rendering needs `npm install puppeteer-core` in this folder and an ffmpeg binary; ask Claude to re-render.
Fonts: Fraunces, Manrope (brand), Tiro Devanagari Hindi (Google Fonts). All SIL Open Font License.
