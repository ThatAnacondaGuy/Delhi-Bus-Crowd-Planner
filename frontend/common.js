"use strict";
/* Shared pieces for the commuter screens (home, At my stop, planner): the level table, the evidence words, the DOM helper
   that only ever uses textContent, the language, the small "saved" store and a few pure helpers.
   The pure helpers are also exported for the node tests (module.exports) and never touch the page. */
(function () {
  // ---------------------------------------------------------------- copy shared by every screen

  // Word + dots + colour always travel together. These four colours are the only strong colours inside the cards.
  const LEVEL = {
    seats: { en: "No crowd seen", hi: "भीड़ नहीं दिखी", dots: "●○○", color: "#0f766e" },
    standing: { en: "Usually standing", hi: "आमतौर पर खड़े होकर जाना पड़ता है", dots: "●●○", color: "#b45309" },
    crowded: { en: "Usually crowded", hi: "आमतौर पर भारी भीड़", dots: "●●●", color: "#8f1d1d" },
    no_data: { en: "No data", hi: "जानकारी नहीं", dots: "○○○", color: "#5f6670" },
  };
  // the evidence word under a level; "many_tickets" is the older API spelling of "firm"
  const EVIDENCE = {
    firm: { en: "Seen often in tickets", hi: "टिकटों में अक्सर दिखा" },
    many_tickets: { en: "Seen often in tickets", hi: "टिकटों में अक्सर दिखा" },
    rough: { en: "Rough guess", hi: "अंदाज़ा" },
    none: { en: "No record", hi: "रिकॉर्ड नहीं" },
  };
  const NO_RECORD = {
    en: "No usable October record for this stretch at this hour.",
    hi: "इस हिस्से के लिए इस समय अक्टूबर का कोई काम का रिकॉर्ड नहीं है।",
  };
  const WOMEN_SENTENCE = "Women riding free and pass holders are not in this data, so buses can be fuller than shown.";
  const WOMEN_SENTENCE_HI = "मुफ़्त यात्रा करने वाली महिलाएँ और पास धारक इस डेटा में शामिल नहीं हैं, इसलिए बसें दिखाए गए से ज़्यादा भरी हो सकती हैं।";

  // ---------------------------------------------------------------- pure helpers

  // "578DOWN" and "578UP" are the two directions of route 578; the rider types 578
  function routeBase(route) {
    let r = String(route == null ? "" : route).toUpperCase().replace(/\s+/g, "");
    let prev;
    do { prev = r; r = r.replace(/[-_]?(UP|DOWN|STL)$/, ""); } while (r !== prev && r);
    return r;
  }

  // prefix match on the base number, suffixes ignored on both sides; an empty query matches everything
  function matchRoute(route, query) {
    const q = routeBase(query);
    if (!q) return true;
    return routeBase(route).startsWith(q);
  }

  // the row shows the first name before " / " ("Anand Vihar ISBT / Kaushambi" -> "Anand Vihar ISBT")
  function towardsShort(t) {
    return String(t == null ? "" : t).split(" / ")[0].trim();
  }

  // a band, never one number: {lo_min: 4, hi_min: 7} -> "4–7 min"
  function etaText(eta, lang) {
    if (!eta || !Number.isFinite(Number(eta.lo_min)) || !Number.isFinite(Number(eta.hi_min))) return "";
    const hi = lang === "hi";
    const lo = Math.max(0, Math.round(Number(eta.lo_min)));
    const up = Math.max(lo, Math.round(Number(eta.hi_min)));
    const unit = hi ? "मिनट" : "min";
    if (up <= 0) return hi ? "अभी" : "Now";
    if (lo === up) return `${lo} ${unit}`;
    return `${lo}–${up} ${unit}`;
  }

  function distText(m, lang) {
    const n = Number(m);
    if (m === null || m === undefined || !Number.isFinite(n)) return "";
    if (n >= 1000) return `${(n / 1000).toFixed(1)} km`;
    return `${Math.max(10, Math.round(n / 10) * 10)} ${lang === "hi" ? "मी" : "m"}`;
  }

  // distinct routes across the sides of one stop group
  function routeCount(group) {
    const seen = new Set();
    for (const s of (group && group.sides) || []) for (const r of s.routes || []) seen.add(routeBase(r));
    return seen.size;
  }

  // the level key a response may carry; anything unknown is shown as "no data", never as a level
  function levelKey(lv) { return LEVEL[lv] ? lv : "no_data"; }

  // ---------------------------------------------------------------- comfort options (planner chips)

  // Wording is deliberate: "night" promises only fewer crowded stretches, shorter walks and busier stops.
  const PROFILES = {
    seat: {
      label: { en: "Need a seat", hi: "मुझे सीट चाहिए" },
      note: { en: "Ranked by the fewest crowded and standing minutes.", hi: "सबसे कम भीड़ वाले और खड़े रहने के मिनटों के हिसाब से।" },
    },
    night: {
      label: { en: "रात में (महिलाएँ)", hi: "रात में (महिलाएँ)" },
      note: {
        en: "Fewer crowded stretches, shorter walks, busier stops. This is not a safety rating.",
        hi: "कम भीड़ वाले हिस्से, कम पैदल, ज़्यादा बसों वाले स्टॉप। यह सुरक्षा की रेटिंग नहीं है।",
      },
    },
    elderly: {
      label: { en: "Less walking", hi: "कम पैदल चलना" },
      note: { en: "Least walking and fewest changes first, then less crowding.", hi: "पहले सबसे कम पैदल और सबसे कम बदलाव, फिर कम भीड़।" },
    },
    ac: {
      label: { en: "Prefer AC", hi: "AC बस पसंद" },
      note: { en: "Routes with more AC buses first. AC fares are usually higher.", hi: "ज़्यादा AC बसों वाले रूट पहले। AC का किराया आमतौर पर ज़्यादा होता है।" },
    },
  };
  const PROFILE_ORDER = ["seat", "night", "elderly", "ac"];
  const profileKey = (p) => (PROFILES[p] ? p : "");

  // an English list and its Hindi twin (same order); a missing Hindi item falls back to the English one
  function pickParallel(en, hiList, lang) {
    const base = Array.isArray(en) ? en : [];
    if (lang !== "hi" || !Array.isArray(hiList) || !hiList.length) return base.slice();
    return base.map((s, i) => (typeof hiList[i] === "string" && hiList[i] ? hiList[i] : s));
  }
  const pickStr = (en, hiStr, lang) => (lang === "hi" && typeof hiStr === "string" && hiStr ? hiStr : en);

  // ---------------------------------------------------------------- the crowding bar, one row per stretch (for the sheet)

  // Names come from the plan when it sends them (from_name / to_name); otherwise the first stretch of a bus leg starts at the
  // leg's boarding stop, the last ends at its alighting stop, and the ones between are numbered, never invented.
  function stretchRows(opt) {
    const out = [];
    for (const leg of (opt && opt.legs) || []) {
      if (leg.mode === "walk") { out.push({ kind: "walk", minutes: leg.minutes, meters: leg.meters || null }); continue; }
      const segs = leg.segments || [];
      segs.forEach((s, i) => {
        const from = s.from_name || (i === 0 && leg.from && leg.from.name) || null;
        const to = s.to_name || (i === segs.length - 1 && leg.to && leg.to.name) || null;
        const p = Array.isArray(s.people) && s.people[1] !== null && s.people[1] !== undefined ? s.people.map(Number) : null;
        out.push({
          kind: "bus", route: leg.route, from, to, index: i + 1, of: segs.length, minutes: s.minutes,
          level: levelKey(s.level), evidence: s.evidence || "none",
          people: p ? { lo: p[0], mid: p[1], hi: p[2] } : null, seats: s.seats == null ? null : Number(s.seats),
          rated: s.rated_total == null ? null : Number(s.rated_total), flags: s.flags || [],
          why: s.why || null, why_hi: s.why_hi || null,       // what OpenStreetMap lists nearby; null when nothing
        });
      });
    }
    return out;
  }

  // ---------------------------------------------------------------- pinned routes (localStorage, ids and names only)

  const PIN_KEY = "pins.v1";
  const PIN_MAX = 30;
  const pinId = (stopId, route) => `${String(stopId)}|${String(route)}`;
  function readPins() {
    try {
      const v = JSON.parse(localStorage.getItem(PIN_KEY) || "[]");
      if (Array.isArray(v)) return v.filter((p) => p && p.stop_id && p.route).slice(0, PIN_MAX);
    } catch (e) { /* private mode or bad value: start empty */ }
    return [];
  }
  function writePins(v) {
    try { localStorage.setItem(PIN_KEY, JSON.stringify(v.slice(0, PIN_MAX))); } catch (e) { /* private mode: fine */ }
  }
  function isPinned(stopId, route, pins) {
    const id = pinId(stopId, route);
    return (pins || readPins()).some((p) => pinId(p.stop_id, p.route) === id);
  }
  // pin / unpin; returns the new list. The name is kept so the Saved screen can say where the bus is pinned.
  function togglePin(stopId, route, name) {
    const pins = readPins();
    const id = pinId(stopId, route);
    const next = pins.some((p) => pinId(p.stop_id, p.route) === id)
      ? pins.filter((p) => pinId(p.stop_id, p.route) !== id)
      : [{ stop_id: String(stopId), route: String(route), name: String(name || "") }, ...pins];
    writePins(next);
    return next;
  }
  // stable split: pinned rows first (in the order they came), the rest after
  function pinFirst(rows, stopId, pins) {
    const keep = (pins || []).map((p) => pinId(p.stop_id, p.route));
    const isP = (r) => keep.includes(pinId(stopId, r.route));
    return { pinned: rows.filter(isP), rest: rows.filter((r) => !isP(r)) };
  }

  // ---------------------------------------------------------------- rider reports (shown apart from the model, always)

  const REPORT_LEVELS = {
    seats: { en: "Seats free", hi: "सीट खाली" },
    standing: { en: "Standing", hi: "खड़े हैं" },
    packed: { en: "Packed", hi: "खचाखच भरी" },
  };
  const REPORT_ORDER = ["seats", "standing", "packed"];

  // {count, by_level: {seats, standing, packed}, last_at} -> one line; tz is a parameter so the test is deterministic
  function reportSummaryText(sum, lang, tz) {
    const hi = lang === "hi";
    const n = sum && Number.isFinite(Number(sum.count)) ? Number(sum.count) : 0;
    if (n <= 0) return hi ? "आज अभी तक कोई रिपोर्ट नहीं।" : "No reports yet today.";
    const by = (sum && sum.by_level) || {};
    const parts = REPORT_ORDER.filter((k) => Number(by[k]) > 0).map((k) => `${Number(by[k])} ${REPORT_LEVELS[k][hi ? "hi" : "en"].toLowerCase()}`);
    let when = "";
    if (sum && sum.last_at) {
      const d = new Date(sum.last_at);
      if (!Number.isNaN(d.getTime())) {
        try {
          const t = new Intl.DateTimeFormat("en-GB", { timeZone: tz || "Asia/Kolkata", hour: "2-digit", minute: "2-digit", hour12: false }).format(d);
          when = hi ? ` · आख़िरी ${t} बजे` : ` · last at ${t}`;
        } catch (e) { /* no clock: leave it out */ }
      }
    }
    const head = hi ? `आज ${n} रिपोर्ट` : `${n} ${n === 1 ? "report" : "reports"} today`;
    return `${head}${parts.length ? ": " + parts.join(", ") : ""}${when}`;
  }

  // ---------------------------------------------------------------- population map (quantile colours)

  // k classes of equal count over the finite values; returns the k-1 cut points, ascending and de-duplicated
  function quantileBreaks(values, k) {
    const v = values.filter((x) => Number.isFinite(x)).sort((a, b) => a - b);
    if (!v.length || k < 2) return [];
    const cuts = [];
    for (let i = 1; i < k; i++) {
      const pos = (v.length - 1) * (i / k);
      const lo = Math.floor(pos), hiI = Math.ceil(pos);
      cuts.push(v[lo] + (v[hiI] - v[lo]) * (pos - lo));
    }
    return cuts.filter((c, i) => i === 0 || c > cuts[i - 1]);
  }
  // class index 0..cuts.length for a value; null for a missing value
  function binOf(value, cuts) {
    if (value === null || value === undefined || !Number.isFinite(Number(value))) return null;
    let i = 0;
    while (i < cuts.length && Number(value) >= cuts[i]) i++;
    return i;
  }

  // ---------------------------------------------------------------- the DOM (browser only)

  const inPage = typeof document !== "undefined";

  function h(tag, cls, ...kids) {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    for (const k of kids) {
      if (k === null || k === undefined || k === false) continue;
      el.append(k instanceof Node ? k : document.createTextNode(String(k)));
    }
    return el;
  }

  const ICONS = {
    pin: "M12 2a7 7 0 0 0-7 7c0 5 7 13 7 13s7-8 7-13a7 7 0 0 0-7-7zm0 9.5A2.5 2.5 0 1 1 12 6.5a2.5 2.5 0 0 1 0 5z",
    route: "M6 3a3 3 0 0 0-1 5.8V15a4 4 0 0 0 4 4h4.2a3 3 0 1 0 0-2H9a2 2 0 0 1-2-2V8.8A3 3 0 0 0 6 3zm12 12a1 1 0 1 1 0 2 1 1 0 0 1 0-2z",
    star: "M12 2l2.9 6.3 6.9.8-5.1 4.7 1.4 6.8L12 17.2 5.9 20.6l1.4-6.8L2.2 9.1l6.9-.8z",
  };
  function icon(name) {
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("width", "28");
    svg.setAttribute("height", "28");
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("focusable", "false");
    const p = document.createElementNS(ns, "path");
    p.setAttribute("d", ICONS[name] || ICONS.pin);
    p.setAttribute("fill", "currentColor");
    svg.append(p);
    return svg;
  }

  // ---------------------------------------------------------------- language

  const ui = { lang: "en", listeners: [] };
  function pick(o) { return o[ui.lang] || o.en; }
  function onLang(fn) { ui.listeners.push(fn); }
  function setLang(lang) {
    ui.lang = lang === "hi" ? "hi" : "en";
    for (const fn of ui.listeners) fn(ui.lang);
  }

  // one level chip: dots (decoration), the word (the meaning), then the evidence word beside it
  function chip(lv, extraClass) {
    const k = levelKey(lv);
    const L = LEVEL[k];
    const dots = h("span", "dots", L.dots);
    dots.setAttribute("aria-hidden", "true");
    return h("span", `chip lvl-${k}${extraClass ? " " + extraClass : ""}`, dots, h("span", "", pick(L)));
  }

  // ---------------------------------------------------------------- saved: recent stops and trips, in localStorage, ids and names only

  const SAVED_KEY = "saved.v1";
  const SAVED_MAX = 8;
  function readSaved() {
    try {
      const v = JSON.parse(localStorage.getItem(SAVED_KEY) || "null");
      if (v && Array.isArray(v.stops) && Array.isArray(v.trips)) return v;
    } catch (e) { /* private mode or bad value: start empty */ }
    return { stops: [], trips: [] };
  }
  function writeSaved(v) {
    try { localStorage.setItem(SAVED_KEY, JSON.stringify(v)); } catch (e) { /* private mode: fine */ }
  }
  function saveStop(stop) {
    if (!stop || !stop.stop_id) return;
    const v = readSaved();
    const rec = { stop_id: String(stop.stop_id), name: String(stop.name || ""), towards: (stop.towards || []).slice(0, 2).map(String) };
    v.stops = [rec, ...v.stops.filter((s) => s.stop_id !== rec.stop_id)].slice(0, SAVED_MAX);
    writeSaved(v);
  }
  function saveTrip(q) {
    if (!q || !q.from || !q.to) return;
    const v = readSaved();
    const rec = { from: String(q.from), to: String(q.to), depart: String(q.depart || ""), day: q.day === "weekend" ? "weekend" : "weekday" };
    const same = (t) => t.from === rec.from && t.to === rec.to && t.depart === rec.depart && t.day === rec.day;
    v.trips = [rec, ...v.trips.filter((t) => !same(t))].slice(0, SAVED_MAX);
    writeSaved(v);
  }
  function clearSaved() { writeSaved({ stops: [], trips: [] }); }

  const pure = {
    routeBase, matchRoute, towardsShort, etaText, distText, routeCount, levelKey, LEVEL, EVIDENCE,
    PROFILES, PROFILE_ORDER, profileKey, pickParallel, pickStr, stretchRows,
    pinId, isPinned, pinFirst, REPORT_LEVELS, REPORT_ORDER, reportSummaryText, quantileBreaks, binOf,
  };
  if (typeof module !== "undefined" && module.exports) module.exports = pure;
  // ---------------------------------------------------------------- offline: banner and service worker

  const OFFLINE_TEXT = { en: "Offline — showing saved results", hi: "ऑफ़लाइन — सहेजे गए नतीजे दिख रहे हैं" };
  // the service worker marks an answer it took from its saved copy; X-Saved-At is when that copy was saved (ms)
  function savedAt(res) {
    try {
      if (!res || !res.headers || res.headers.get("X-Served-Offline") !== "1") return null;
      const t = Number(res.headers.get("X-Saved-At"));
      return Number.isFinite(t) && t > 0 ? t : Date.now();
    } catch (e) { return null; }
  }
  function setOffline(on) {
    ui.offline = !!on;
    if (!inPage) return;
    const el = document.getElementById("offline-banner");
    if (!el) return;
    el.hidden = !on;
    el.textContent = on ? OFFLINE_TEXT[ui.lang] || OFFLINE_TEXT.en : "";
  }
  // call with every API response a screen shows: saved copy -> banner on, fresh answer -> banner off; returns saved-at or null
  function noteResponse(res) {
    const t = savedAt(res);
    setOffline(t !== null);
    return t;
  }
  onLang(() => { if (ui.offline) setOffline(true); });

  // a page opened with ?nosw=1 switches the service worker off and clears what it saved
  function setupServiceWorker() {
    if (!inPage || !("serviceWorker" in navigator)) return;
    if (window.CROWD_STATIC) return;
    let off = false;
    try { off = new URLSearchParams(location.search).get("nosw") === "1"; } catch (e) { /* ignore */ }
    window.addEventListener("load", () => {
      if (off) {
        navigator.serviceWorker.getRegistrations().then((rs) => rs.forEach((r) => r.unregister())).catch(() => {});
        if (window.caches) caches.keys().then((ks) => ks.filter((k) => k.startsWith("crowd-")).forEach((k) => caches.delete(k))).catch(() => {});
        return;
      }
      navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(() => { /* no offline mode: the app still works online */ });
    });
  }

  if (inPage) {
    window.CrowdUI = Object.assign({
      h, icon, chip, pick, onLang, setLang, ui, NO_RECORD, WOMEN_SENTENCE, WOMEN_SENTENCE_HI,
      readSaved, saveStop, saveTrip, clearSaved, screens: {},
      readPins, togglePin, savedAt, setOffline, noteResponse,
      // app.js fills these in
      openSheet: null,
    }, pure);
    setupServiceWorker();
  }
})();
