// Capture the real app for the 60-second backup demo film (Backup composition).
// Start the API first (repo root): venv/bin/python -m uvicorn src.api.main:app --port 8770   (LIVE_SOURCE auto -> replay)
// Then: cd video && node scripts/capture_backup.mjs     (BASE=... CHROME_PATH=... to override)
// Writes video/public/backup/*.png and video/src/backup/captures.json. Every image is a screenshot of the running app.
import puppeteer from "puppeteer-core";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const OUT = path.resolve(HERE, "../public/backup");
const META = path.resolve(HERE, "../src/backup/captures.json");
const BASE = process.env.BASE || "http://127.0.0.1:8770";
const CHROME = process.env.CHROME_PATH || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
fs.mkdirSync(OUT, { recursive: true });
fs.mkdirSync(path.dirname(META), { recursive: true });

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const meta = {};
const browser = await puppeteer.launch({ executablePath: CHROME, headless: true, args: ["--no-proxy-server", "--hide-scrollbars"] });

async function shot(page, name, fullPage = false) {
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: path.join(OUT, name + ".png"), fullPage });
  const dims = await page.evaluate(() => ({ w: document.documentElement.clientWidth, vh: innerHeight, ph: document.documentElement.scrollHeight }));
  meta[name] = { ...(meta[name] || {}), ...dims, fullPage };
}
// Page-coordinate rectangle of the first element matching sel (optionally whose text includes txt).
const rect = (page, sel, txt) =>
  page.evaluate(
    (sel, txt) => {
      const els = [...document.querySelectorAll(sel)].filter((e) => !txt || e.textContent.includes(txt));
      const e = els.find((x) => x.offsetHeight > 0) || els[0];
      if (!e) return null;
      const b = e.getBoundingClientRect();
      return { x: b.x + scrollX, y: b.y + scrollY, w: b.width, h: b.height };
    },
    sel,
    txt,
  );

/* ------------------------------------------------------------------ rider (phone 390x844 @2x) */
const p = await browser.newPage();
await p.setViewport({ width: 390, height: 844, deviceScaleFactor: 2, isMobile: true, hasTouch: true });

// R0: first run, language choice
await p.goto(BASE + "/?at=18:00&day=weekday#/", { waitUntil: "networkidle2" });
await p.evaluate(() => localStorage.clear());
await p.reload({ waitUntil: "networkidle2" });
await p.waitForSelector("#lang-choice", { visible: true });
await sleep(800);
await shot(p, "r0-lang");
meta["r0-lang"].tap = await rect(p, "#lang-choice button", "English");
meta["r0-lang"].card = await rect(p, "#lang-choice");
await p.evaluate(() => [...document.querySelectorAll("#lang-choice button")].find((b) => b.textContent.includes("English")).click());
await sleep(800);
await shot(p, "r1-home");
meta["r1-home"].tap = await rect(p, "#entry-stop");

// R2: At my stop, ITO at 18:00 on a weekday (replay of recorded buses)
await p.goto(BASE + "/?at=18:00&day=weekday#/stop/338", { waitUntil: "networkidle2" });
await p.waitForSelector(".grp--live ul.rows li", { visible: true, timeout: 60000 });
await sleep(2500);
await shot(p, "r2-stop", true);
meta["r2-stop"].banner = await rect(p, ".banner--replay");
meta["r2-stop"].rows = await rect(p, ".grp--live ul.rows");
meta["r2-stop"].head = await rect(p, ".stop-head");
meta["r2-stop"].tap = await rect(p, ".grp--live ul.rows li", "429UP");
meta["r2-stop"].chip = await p.evaluate(() => {
  const li = [...document.querySelectorAll(".grp--live ul.rows li")].find((l) => l.textContent.includes("429UP"));
  const b = li.querySelector(".lvlbox").getBoundingClientRect();
  return { x: b.x + scrollX, y: b.y + scrollY, w: b.width, h: b.height };
});

// R3: the 429UP row opened (how sure, nearby, next stops), then the Where-to chips further down
await p.evaluate(() => [...document.querySelectorAll(".grp--live ul.rows li")].find((l) => l.textContent.includes("429UP")).querySelector(".srow-main").click());
await sleep(900);
await p.evaluate(() => scrollTo(0, 0));
await shot(p, "r3-open", true);
meta["r3-open"].more = await p.evaluate(() => {
  const li = [...document.querySelectorAll(".grp--live ul.rows li")].find((l) => l.textContent.includes("429UP"));
  const b = li.getBoundingClientRect();
  return { x: b.x + scrollX, y: b.y + scrollY, w: b.width, h: b.height };
});
meta["r3-open"].where = await rect(p, "section.where");
meta["r3-open"].chips = await rect(p, ".where-chips");

// R5: Plan a trip, ISBT Anand Vihar -> Connaught Place, weekday 18:00
await p.goto(BASE + "/?from=ISBT%20Anand%20Vihar&to=Connaught%20Place&depart=18:00&day=weekday#/plan", { waitUntil: "networkidle2" });
await p.waitForSelector('.card[data-roles="less_crowded"]', { visible: true, timeout: 60000 });
await sleep(2000);
await shot(p, "r5-plan", true);
meta["r5-plan"].fast = await rect(p, '.card[data-roles="fastest"]');
meta["r5-plan"].less = await rect(p, '.card[data-roles="less_crowded"]');
meta["r5-plan"].fastChip = await rect(p, '.card[data-roles="fastest"] .chip');
meta["r5-plan"].lessChip = await rect(p, '.card[data-roles="less_crowded"] .chip');
meta["r5-plan"].tap = await rect(p, '.card[data-roles="fastest"] .bar-btn');

// R6: the stretch sheet, scrolled to the first standing stretch
await p.evaluate(() => document.querySelector('.card[data-roles="fastest"] .bar-btn').click());
await sleep(900);
await p.evaluate(() => {
  const sheet = [...document.querySelectorAll(".sheet")].find((s) => s.offsetHeight > 0);
  const st = sheet && [...sheet.querySelectorAll(".lvl-standing")].find((e) => e.offsetHeight > 0);
  if (!st) return;
  let sc = st.parentElement;
  while (sc && sc !== document.body && !(sc.scrollHeight > sc.clientHeight + 4 && getComputedStyle(sc).overflowY !== "visible")) sc = sc.parentElement;
  const item = st.closest("li, article, section, div") || st;
  if (sc && sc !== document.body) sc.scrollTop += item.getBoundingClientRect().top - sc.getBoundingClientRect().top - 140;
});
await sleep(700);
await shot(p, "r6-sheet");
meta["r6-sheet"].sheet = await p.evaluate(() => {
  const s = [...document.querySelectorAll(".sheet")].find((x) => x.offsetHeight > 0);
  const b = s.getBoundingClientRect();
  return { x: b.x, y: b.y, w: b.width, h: b.height };
});

// R7: Hindi, At my stop
await p.goto(BASE + "/?at=18:00&day=weekday#/stop/338", { waitUntil: "networkidle2" });
await p.waitForSelector(".grp--live ul.rows li", { visible: true, timeout: 60000 });
await p.evaluate(() => [...document.querySelectorAll("header button, .lang-btn")].find((b) => b.textContent.trim() === "हिं").click());
await sleep(2500);
await shot(p, "r7-hindi");
meta["r7-hindi"].tap = await rect(p, "header button", "हिं");

/* ------------------------------------------------------------------ operator (laptop 1440x900 @2x) */
const o = await browser.newPage();
await o.setViewport({ width: 1440, height: 900, deviceScaleFactor: 2 });
await o.goto(BASE + "/operator", { waitUntil: "networkidle0", timeout: 120000 });
await o.waitForFunction(() => document.querySelector("#sp-card") && document.querySelector("#sp-card").innerText.length > 200, { timeout: 60000 });
// let lazy map tiles and the population layer load at every section
for (const y of [0, 900, 1800, 2700, 3600, 4500, 5400, 0]) {
  await o.evaluate((y) => scrollTo(0, y), y);
  await sleep(700);
}
await o.waitForNetworkIdle({ idleTime: 1200, timeout: 60000 }).catch(() => {});
await shot(o, "o-full", true);
meta["o-full"].tiles = await rect(o, "#tiles");
meta["o-full"].trips = await rect(o, ".op-trips");
meta["o-full"].map = await rect(o, ".op-mapcard");
meta["o-full"].pop = await rect(o, "#pop-card");
meta["o-full"].sp = await rect(o, "#sp-card");
meta["o-full"].spItems = await o.evaluate(() => {
  const card = document.querySelector("#sp-card");
  const pick = (re) => {
    const els = [...card.querySelectorAll("li, article, div")].filter((e) => re.test(e.innerText) && e.offsetHeight > 30 && e.offsetHeight < 600);
    els.sort((a, b) => a.offsetHeight - b.offsetHeight);
    const e = els[0];
    if (!e) return null;
    const b = e.getBoundingClientRect();
    return { x: b.x + scrollX, y: b.y + scrollY, w: b.width, h: b.height, text: e.innerText.slice(0, 160) };
  };
  return { festival: pick(/festival/i), rain: pick(/rain/i) };
});

fs.writeFileSync(META, JSON.stringify(meta, null, 1));
await browser.close();
console.log("captured:", Object.keys(meta).join(", "));
