"use strict";
/* Commuter screen. No framework. Every API string goes in with textContent (the h() helper), never as markup. */
(function () {
  // ---------------------------------------------------------------- copy

  const UI = window.CrowdUI;
  const LEVEL = UI.LEVEL;
  const EVIDENCE = UI.EVIDENCE;
  const FULL = { en: "Full buses may not stop", hi: "भरी बस शायद न रुके" };
  const ROLE = {
    fastest: { en: "Fastest", hi: "सबसे तेज़" },
    less_crowded: { en: "Less crowded", hi: "कम भीड़" },
    comfort: { en: "Comfort pick", hi: "आराम का विकल्प" },
    leave_later: { en: "Leave later", hi: "थोड़ा बाद निकलें" },
  };
  const ROLE_ORDER = ["fastest", "less_crowded", "comfort", "leave_later"];
  const T = {
    title: { en: "Delhi bus crowding", hi: "दिल्ली बस भीड़" },
    home: { en: "Home", hi: "होम" },
    homeTitle: { en: "Stand at any Delhi bus stop.", hi: "दिल्ली के किसी भी बस स्टॉप पर खड़े हों।" },
    homeSub: {
      en: "See which buses are coming, which side to wait on, and how crowded the ride from here usually is.",
      hi: "देखें कौन सी बसें आ रही हैं, किस तरफ़ खड़े हों, और यहाँ से आगे की सवारी में आमतौर पर कितनी भीड़ रहती है।",
    },
    honest: {
      en: "Where we have no record, we say \"No data\". We never guess a crowd.",
      hi: "जहाँ रिकॉर्ड नहीं है, वहाँ हम \"जानकारी नहीं\" लिखते हैं, भीड़ का अंदाज़ा नहीं लगाते।",
    },
    stopTitle: { en: "At my stop", hi: "मेरे स्टॉप पर" },
    stopSub: { en: "Which buses are coming, and which side", hi: "कौन सी बस आ रही है, किस तरफ़" },
    planTitle: { en: "Plan a trip", hi: "यात्रा योजना" },
    planSub: { en: "From here to there, and the less crowded bus", hi: "कहाँ से कहाँ, और कम भीड़ वाली बस" },
    savedTitle: { en: "Saved", hi: "सहेजे गए" },
    savedSub: { en: "Your recent stops and trips", hi: "आपके हाल के स्टॉप और यात्राएँ" },
    savedStops: { en: "Recent stops", hi: "हाल के स्टॉप" },
    savedTrips: { en: "Recent trips", hi: "हाल की यात्राएँ" },
    savedPins: { en: "Pinned buses", hi: "पिन की गई बसें" },
    pinnedAt: { en: "at", hi: "पर" },
    savedEmpty: {
      en: "Nothing saved yet. The stops and trips you open will appear here.",
      hi: "अभी कुछ सहेजा नहीं गया। आप जो स्टॉप और यात्राएँ खोलेंगे, वे यहाँ दिखेंगी।",
    },
    savedNote: { en: "Saved only on this phone. Nothing is sent anywhere.", hi: "सिर्फ़ इस फ़ोन में सहेजा गया है। कुछ कहीं भेजा नहीं जाता।" },
    savedClear: { en: "Clear saved", hi: "सहेजा हुआ हटाएँ" },
    tagline: {
      en: "See how crowded each Delhi bus usually is, before you board.",
      hi: "बस में चढ़ने से पहले देखें कि दिल्ली की हर बस में आमतौर पर कितनी भीड़ रहती है।",
    },
    keyLabel: { en: "What the levels mean", hi: "भीड़ के स्तर का मतलब" },
    board: { en: "Board here", hi: "यहाँ चढ़ें" },
    changeHere: { en: "Change here", hi: "यहाँ बस बदलें" },
    alight: { en: "Get off here", hi: "यहाँ उतरें" },
    change: { en: "Change", hi: "बदलें" },
    from: { en: "From", hi: "कहाँ से" },
    to: { en: "To", hi: "कहाँ तक" },
    leave: { en: "Leave at", hi: "निकलने का समय" },
    weekday: { en: "Weekday", hi: "सोम–शुक्र" },
    weekend: { en: "Weekend", hi: "शनि–रवि" },
    plan: { en: "Plan", hi: "रास्ता देखें" },
    comfort: { en: "Comfort options", hi: "आराम के विकल्प" },
    profileMissing: {
      en: "This server did not apply that comfort option, so the list below is the usual one.",
      hi: "इस सर्वर ने वह विकल्प लागू नहीं किया, इसलिए नीचे की सूची सामान्य है।",
    },
    barTap: { en: "Tap the bar to see each stretch", hi: "हर हिस्सा देखने के लिए पट्टी दबाएँ" },
    barLabel: { en: "Crowding along the ride. Opens each stretch.", hi: "सफ़र में भीड़। हर हिस्सा खोलता है।" },
    stretchTitle: { en: "Each stretch of the ride", hi: "सफ़र का हर हिस्सा" },
    stretchLead: {
      en: "Usual crowding for each stretch between two stops, from October tickets.",
      hi: "दो स्टॉप के बीच के हर हिस्से की आमतौर पर भीड़, अक्टूबर के टिकटों से।",
    },
    stretchNo: { en: "Stretch", hi: "हिस्सा" },
    people: { en: "people on board", hi: "लोग बस में" },
    ratedFor: { en: "rated for", hi: "क्षमता" },
    seatsWord: { en: "seats", hi: "सीटें" },
    why: { en: "Why?", hi: "क्यों?" },
    map: { en: "Show map", hi: "नक्शा देखें" },
    close: { en: "Close", hi: "बंद करें" },
    mapTitle: { en: "Map", hi: "नक्शा" },
    walk: { en: "Walk", hi: "पैदल" },
    leaveAt: { en: "Leave", hi: "निकलें" },
    arriveAt: { en: "arrive", hi: "पहुँचें" },
    buses: { en: "Buses", hi: "बसें" },
    changes: { en: "Changes", hi: "बदलाव" },
    fare: { en: "Fare", hi: "किराया" },
    noChanges: { en: "No changes", hi: "बिना बदले" },
    seatBest: { en: "Your least crowded option", hi: "आपका सबसे कम भीड़ वाला विकल्प" },
    seatNone: { en: "No less-crowded option for this trip.", hi: "इस यात्रा के लिए कम भीड़ वाला विकल्प नहीं है।" },
    noBusNeeded: { en: "No bus needed.", hi: "बस की ज़रूरत नहीं।" },
    uncertain: {
      en: "Timetable times may be off at this hour.",
      hi: "इस समय बसों का समय-सारणी से अलग होना संभव है।",
    },
    finding: { en: "Finding journeys…", hi: "रास्ते खोज रहे हैं…" },
    pickTrip: { en: "Pick a trip", hi: "यात्रा चुनें" },
    badInput: {
      en: "Please check the place names and the time (like 18:00), then try again.",
      hi: "कृपया जगहों के नाम और समय (जैसे 18:00) जाँचें, फिर दोबारा कोशिश करें।",
    },
    offline: {
      en: "Could not reach the planner. Check your connection and try again.",
      hi: "प्लानर से संपर्क नहीं हो सका। कनेक्शन जाँचकर दोबारा कोशिश करें।",
    },
    didYouMean: { en: "Did you mean:", hi: "क्या आपका मतलब था:" },
    noOptions: { en: "No journey was found.", hi: "कोई रास्ता नहीं मिला।" },
    whyLead: { en: "Based on app tickets", hi: "ऐप टिकटों पर आधारित" },
    onBoard: { en: "People on board", hi: "बस में लोग" },
    routeNotes: { en: "About this route", hi: "इस रूट के बारे में" },
    mapFail: { en: "The map could not be loaded. The list above still works.", hi: "नक्शा लोड नहीं हो सका। ऊपर की सूची काम करती है।" },
    dataVersion: { en: "Data version", hi: "डेटा संस्करण" },
  };
  const FLAG_WORDS = {
    full: "On the busiest stretches the count stops at what a bus can hold, so a bus may be fuller than shown.",
    scaled_to_capacity: "Counts on this route were scaled down so they fit what its buses can carry.",
    low_app_use: "Few riders on this route use the app, so this is a rough guess.",
    schedule_mismatch: "Buses on this route ran differently from the timetable.",
    alighting_sensitive: "Near the end of the route, where people get off, the counts are less certain.",
    office_special: "This includes an office special service.",
    rho_fallback: "How often buses run here is estimated from similar routes.",
  };
  const FLAG_WORDS_HI = {
    full: "सबसे भीड़ वाले हिस्सों में गिनती बस की क्षमता पर रुक जाती है, इसलिए बस दिखाए गए से ज़्यादा भरी हो सकती है।",
    scaled_to_capacity: "इस रूट की गिनती घटाई गई है ताकि वह बसों की क्षमता के भीतर रहे।",
    low_app_use: "इस रूट पर कम यात्री ऐप इस्तेमाल करते हैं, इसलिए यह अंदाज़ा मोटा है।",
    schedule_mismatch: "इस रूट की बसें समय-सारणी से अलग चलीं।",
    alighting_sensitive: "रूट के आख़िर में, जहाँ लोग उतरते हैं, गिनती कम पक्की है।",
    office_special: "इसमें ऑफ़िस स्पेशल सेवा शामिल है।",
    rho_fallback: "यहाँ बसें कितनी बार चलती हैं, यह मिलते-जुलते रूटों से अनुमानित है।",
  };
  const BUS_TYPE = { "12m_ac": "12 m AC bus", "9m_devi": "9 m Devi (small) bus", "12m_nonac": "12 m non-AC bus" };
  const BUS_TYPE_HI = { "12m_ac": "12 मी AC बस", "9m_devi": "9 मी देवी (छोटी) बस", "12m_nonac": "12 मी बिना AC बस" };
  const WOMEN_SENTENCE = UI.WOMEN_SENTENCE;
  const WOMEN_SENTENCE_HI = UI.WOMEN_SENTENCE_HI;

  const PRESETS = [
    { from: "ISBT Anand Vihar", to: "Connaught Place", depart: "18:00", day: "weekday" },
    { from: "Connaught Place", to: "ISBT Anand Vihar", depart: "18:00", day: "weekday" },
    { from: "Ambedkar Nagar", to: "ITO", depart: "09:00", day: "weekday" },
    { from: "Chirag Delhi", to: "Shivaji Stadium Terminal", depart: "09:00", day: "weekday" },
    { from: "Ambedkar Nagar", to: "AIIMS", depart: "09:00", day: "weekday" },
  ];

  // ---------------------------------------------------------------- state and helpers

  const state = { lang: "en", q: null, data: null, seat: false, profile: "", req: 0, oneIn: null, opener: null, map: null, planStarted: false, view: "home", labels: {} };
  const $ = (id) => document.getElementById(id);
  // data.js: the browser's own fetch in API mode, the precomputed files in the static demo
  const CD = window.CrowdData || { static: false, fetch: window.fetch.bind(window) };
  const api = CD.fetch;

  const h = UI.h;

  function tx(key) { return T[key][state.lang]; }
  function pick(o) { return o[state.lang]; }
  function level(lv) { return LEVEL[lv] || LEVEL.no_data; }

  function mins(m) {
    const hi = state.lang === "hi";
    if (m >= 60) {
      const hr = Math.floor(m / 60), r = m - hr * 60;
      return hi ? `${hr} घंटा ${r} मिनट` : `${hr} h ${r} min`;
    }
    return hi ? `${m} मिनट` : `${m} min`;
  }

  // "Where to?" chips send ids ("stop:123", "place:205") with a label to show; a typed name is its own label
  const REF = /^(stop|place):/i;
  function labelOf(v) { return (REF.test(String(v)) && state.labels[v]) || v; }
  function refOf(text) {                                     // the form shows the label; a box left as is still means the id
    for (const k of Object.keys(state.labels)) if (state.labels[k] === text) return k;
    return text;
  }

  function dayLabel(day) { return tx(day === "weekend" ? "weekend" : "weekday"); }

  function storeLang(v) {
    try { localStorage.setItem("lang", v); } catch (e) { /* private mode: fine */ }
  }
  function savedLang() {
    try { return localStorage.getItem("lang"); } catch (e) { return null; }
  }

  // ---------------------------------------------------------------- trade-off line in Hindi

  function tradeoffPart(tail) {
    let k;
    if (tail === "no crowded stretch") return "कोई भारी भीड़ वाला हिस्सा नहीं";
    if ((k = /^(\d+) fewer crowded min$/.exec(tail))) return `${k[1]} मिनट कम भारी भीड़`;
    if ((k = /^(\d+) fewer standing min$/.exec(tail))) return `${k[1]} मिनट कम खड़े रहना`;
    if ((k = /^(\d+) min less walking$/.exec(tail))) return `${k[1]} मिनट कम पैदल`;
    if (tail === "similar crowding") return "भीड़ लगभग वैसी ही";
    if (tail === "fewer changes") return "कम बदलाव";
    if (tail === "a busier boarding stop") return "चढ़ने का स्टॉप ज़्यादा बसों वाला";
    if (tail === "more AC buses") return "ज़्यादा AC बसें";
    return tail;
  }

  function tradeoff(s) {
    if (state.lang !== "hi" || !s) return s;
    let m;
    if (s === "Fastest") return "सबसे तेज़";
    if (s === "Fastest and least crowded") return "सबसे तेज़ और सबसे कम भीड़";
    if (s === "Walk") return "पैदल";
    m = /^Leave (\d\d:\d\d) · usually (seats|standing|crowded) · arrive (\d\d:\d\d)$/.exec(s);
    if (m) return `${m[1]} पर निकलें · ${LEVEL[m[2]].hi} · ${m[3]} पर पहुँचें`;
    if (s === "Fastest, and the best match for this choice") return "सबसे तेज़, और इस पसंद के लिए सबसे अच्छा";
    m = /^(?:\+(\d+) min|Same time), (.*)$/.exec(s);
    if (m) {
      const lead = m[1] ? `+${m[1]} मिनट` : "उतना ही समय";
      return `${lead}, ${m[2].split(", ").map(tradeoffPart).join(", ")}`;
    }
    return s;
  }

  // ---------------------------------------------------------------- card pieces

  function chip(lv) {
    const L = level(lv);
    return h("p", "chip lvl-" + (LEVEL[lv] ? lv : "no_data"),
      h("span", "dots", L.dots), h("span", "", pick(L)));
  }
  // the first-screen key: the same words, dots and colours as the chips, built from the one LEVEL table
  function buildKey() {
    const box = $("key");
    box.setAttribute("aria-label", tx("keyLabel"));
    box.replaceChildren(...["seats", "standing", "crowded", "no_data"].map((lv) => {
      const L = LEVEL[lv];
      const dots = h("span", "dots", L.dots);
      dots.setAttribute("aria-hidden", "true");
      return h("span", "key-item lvl-" + lv, dots, h("span", "", pick(L)));
    }));
  }

  // aria: the dots are decoration; the word carries the meaning
  function chipEl(lv) {
    const el = chip(lv);
    el.firstChild.setAttribute("aria-hidden", "true");
    return el;
  }

  function stretchLine(head) {
    const st = head && head.stretch;
    if (!st) return null;
    const lv = level(head.level);
    return state.lang === "hi"
      ? `${lv.hi}: ${st.from} से ${st.to}, ${mins(st.minutes)}`
      : `${lv.en} from ${st.from} to ${st.to}, ${mins(st.minutes)}`;
  }

  function timeBar(opt, inButton) {
    const bar = h("div", "bar");
    if (!inButton) bar.setAttribute("role", "img");
    const parts = [];
    for (const leg of opt.legs || []) {
      if (leg.mode === "walk") {
        bar.append(piece("walk", leg.minutes));
        parts.push(`${tx("walk")} ${mins(leg.minutes)}`);
      } else {
        for (const s of leg.segments || []) {
          bar.append(piece("lvl-" + (LEVEL[s.level] ? s.level : "no_data"), s.minutes));
        }
        parts.push(`${leg.route}`);
      }
    }
    if (!inButton) bar.setAttribute("aria-label", parts.join(" · "));
    bar.dataset.parts = parts.join(" · ");
    return bar;
  }
  // the bar is a button: it opens a sheet with every stretch (names, minutes, level, evidence)
  function tappableBar(opt) {
    const bar = timeBar(opt, true);
    const btn = h("button", "bar-btn", bar);
    btn.type = "button";
    btn.setAttribute("aria-label", `${tx("barLabel")} ${bar.dataset.parts || ""}`.trim());
    btn.addEventListener("click", () => openStretches(opt, btn));
    return h("div", "bar-wrap", btn, h("p", "bar-hint", tx("barTap")));
  }

  function piece(cls, minutes) {
    const i = document.createElement("i");
    i.className = cls;
    i.style.flexGrow = String(Math.max(Number(minutes) || 0, 0.5));
    return i;
  }

  function segments(opt) {
    const out = [];
    for (const leg of opt.legs || []) if (leg.mode === "bus") out.push(...(leg.segments || []));
    return out;
  }
  function busLegs(opt) { return (opt.legs || []).filter((l) => l.mode === "bus"); }
  function hasFull(opt) { return segments(opt).some((s) => (s.flags || []).includes("full")); }

  function roleText(roles) {
    return (roles || []).map((r) => (ROLE[r] ? pick(ROLE[r]) : r)).join(" · ");
  }

  function changesText(n) {
    if (!n) return tx("noChanges");
    return state.lang === "hi" ? `${n} बार बदलना` : `${n} ${n === 1 ? "change" : "changes"}`;
  }

  function routePills(opt) {
    const legs = busLegs(opt);
    if (!legs.length) return null;
    const ul = h("ul", "routes", ...legs.map((l) => h("li", "route-pill", l.route)));
    ul.setAttribute("aria-label", tx("buses"));
    return ul;
  }

  function fact(label, value) { return h("div", "", h("dt", "", label), h("dd", "", value)); }

  function buildCard(opt, idx) {
    const walkOnly = !opt.headline;
    const isSeat = state.seat && (opt.roles || []).includes("less_crowded");
    const card = h("article", "card" + (isSeat ? " card--seat" : ""));
    card.dataset.roles = (opt.roles || []).join(" ");
    card.style.setProperty("--i", String(idx || 0));

    card.append(h("header", "card-head", h("h2", "role", roleText(opt.roles)), h("div", "dur", mins(opt.minutes))));
    card.append(h("p", "times", `${tx("leaveAt")} `, h("b", "", opt.depart), ` → ${tx("arriveAt")} `, h("b", "", opt.arrive)));
    if (isSeat) card.append(h("p", "stretch seat-best", tx("seatBest")));

    if (walkOnly) {
      const w = (opt.legs || []).find((l) => l.mode === "walk");
      const meters = w && w.meters ? ` (${w.meters} m)` : "";
      card.append(h("p", "stretch", `${tx("walk")} ${mins(opt.minutes)}${meters}. ${tx("noBusNeeded")}`));
      card.append(timeBar(opt));
      return card;
    }

    const head = opt.headline;
    const pills = routePills(opt);
    if (pills) card.append(pills);
    card.append(chipEl(head.level));
    const line = stretchLine(head);
    if (line) card.append(h("p", "stretch callout callout--" + (LEVEL[head.level] ? head.level : "no_data"), line));
    if (opt.tradeoff) card.append(h("p", "tradeoff", tradeoff(opt.tradeoff)));
    const pn = UI.pickStr(opt.profile_note, opt.profile_note_hi, state.lang);
    if (pn) card.append(h("p", "profile-line", pn));
    card.append(tappableBar(opt));
    if (head.evidence !== "none" && EVIDENCE[head.evidence]) card.append(h("p", "evidence", pick(EVIDENCE[head.evidence])));
    if (hasFull(opt)) card.append(h("p", "full-flag", pick(FULL)));
    if (opt.timetable_uncertain) card.append(h("p", "warn", tx("uncertain")));

    const dl = h("dl", "facts");
    dl.append(fact(tx("changes"), changesText(opt.changes)));
    dl.append(fact(tx("fare"), `₹${opt.fare_inr}`));
    card.append(dl);

    const why = h("button", "btn", tx("why"));
    why.type = "button";
    why.addEventListener("click", () => openWhy(opt, why));
    const map = h("button", "btn", tx("map"));
    map.type = "button";
    map.addEventListener("click", () => openMap(opt, map));
    card.append(h("div", "actions", why, map));
    return card;
  }

  // ---------------------------------------------------------------- results

  function orderOptions(opts) {
    const rank = (o) => Math.min(...(o.roles || []).map((r) => ROLE_ORDER.indexOf(r)).filter((i) => i >= 0), 9);
    return opts.slice().sort((a, b) => rank(a) - rank(b));
  }

  function renderResults(fresh) {
    const box = $("results");
    box.replaceChildren();
    const d = state.data;
    paintProfiles();
    if (!d) return;
    const opts = orderOptions(d.options || []);
    box.className = "results" + (opts.length === 1 ? " results--one" : "") + (fresh ? " results--enter" : "");
    opts.forEach((o, i) => box.append(buildCard(o, i)));
    if (!opts.length) box.append(h("p", "problem", tx("noOptions")));

    const notes = $("notes");
    const noteList = UI.pickParallel(d.notes || [], d.notes_hi, state.lang);
    notes.replaceChildren(...noteList.map((n) => h("p", "", n)));
    notes.hidden = !noteList.length;

    const hasLess = opts.some((o) => (o.roles || []).includes("less_crowded"));
    $("seat-note").textContent = state.seat && !hasLess ? tx("seatNone") : "";
    // a server that does not know the option answers without the echo: say so instead of pretending
    const missing = !!state.profile && d.profile !== state.profile;
    $("profile-note").textContent = state.profile ? `${pick(UI.PROFILES[state.profile].note)}${missing ? " " + tx("profileMissing") : ""}` : "";
    $("version").textContent = d.data_version ? `${tx("dataVersion")}: ${d.data_version}` : "";
  }

  function setStatus(msg) { $("status").textContent = msg || ""; }

  function showProblem(msg, suggestions) {
    const box = $("problem");
    box.replaceChildren(h("p", "", msg));
    if (suggestions && suggestions.length) {
      const row = h("div", "sugg");
      for (const s of suggestions) {
        const b = h("button", "", s);
        b.type = "button";
        b.addEventListener("click", () => useSuggestion(s));
        row.append(b);
      }
      box.append(h("p", "", tx("didYouMean")), row);
    }
    box.hidden = false;
    state.data = null;
    renderResults();
  }

  function useSuggestion(name) {
    const q = Object.assign({}, state.q);
    const detail = ($("problem").firstChild.textContent || "").toLowerCase();
    const inTo = q.to && detail.includes(q.to.trim().toLowerCase());
    const inFrom = q.from && detail.includes(q.from.trim().toLowerCase());
    if (inTo && !inFrom) q.to = name; else q.from = name;
    run(q);
  }

  // ---------------------------------------------------------------- query

  function updateSummary() {
    const q = state.q;
    $("summary-text").textContent = q ? `${labelOf(q.from)} → ${labelOf(q.to)} · ${dayLabel(q.day)} ${q.depart}` : tx("pickTrip");
  }

  function fillForm(q) {
    $("from").value = labelOf(q.from);
    $("to").value = labelOf(q.to);
    if (CD.static) { $("depart").value = `${q.day}|${q.depart}`; return; }
    $("depart").value = q.depart;
    setDay(q.day);
  }

  function setDay(day) {
    for (const b of document.querySelectorAll(".seg-btn")) b.setAttribute("aria-pressed", String(b.dataset.day === day));
  }
  function currentDay() {
    const b = document.querySelector('.seg-btn[aria-pressed="true"]');
    return b ? b.dataset.day : "weekday";
  }

  function syncUrl(q) {
    try {
      const p = new URLSearchParams({ from: q.from, to: q.to, depart: q.depart, day: q.day });
      if (REF.test(q.from) && state.labels[q.from]) p.set("fl", state.labels[q.from]);
      if (REF.test(q.to) && state.labels[q.to]) p.set("tl", state.labels[q.to]);
      if (state.profile) p.set("profile", state.profile);
      history.replaceState(null, "", "?" + p.toString() + "#/plan");
    } catch (e) { /* not essential */ }
  }

  function markPreset(q) {
    document.querySelectorAll(".preset").forEach((b, i) => {
      const p = PRESETS[i];
      const on = q && p.from === q.from && p.to === q.to && p.depart === q.depart && p.day === q.day;
      if (on) b.setAttribute("aria-current", "true"); else b.removeAttribute("aria-current");
    });
  }

  async function run(q) {
    const id = ++state.req;
    state.q = q;
    fillForm(q);
    updateSummary();
    markPreset(q);
    syncUrl(q);
    $("problem").hidden = true;
    closeForm();
    setStatus(tx("finding"));
    try {
      const params = new URLSearchParams({ from: q.from, to: q.to, depart: q.depart, day: q.day });
      if (state.profile && !CD.static) params.set("profile", state.profile);
      const res = await api("/v1/plan?" + params.toString());
      if (id !== state.req) return;
      UI.noteResponse(res);
      if (res.status === 404) {
        const body = await res.json().catch(() => ({}));
        setStatus("");
        showProblem(typeof body.detail === "string" ? body.detail : tx("badInput"), body.suggestions || []);
        return;
      }
      if (!res.ok) {
        setStatus("");
        showProblem(res.status === 422 ? tx("badInput") : tx("offline"));
        return;
      }
      state.data = await res.json();
      if (id !== state.req) return;
      setStatus("");
      const named = state.data.query || {};
      if (REF.test(q.from) && !state.labels[q.from] && named.from && named.from.name) state.labels[q.from] = named.from.name;
      if (REF.test(q.to) && !state.labels[q.to] && named.to && named.to.name) state.labels[q.to] = named.to.name;
      fillForm(q);
      updateSummary();
      UI.saveTrip(Object.assign({}, q, { from: labelOf(q.from), to: labelOf(q.to) }));    // saved as names a rider can read
      renderResults(true);
    } catch (e) {
      if (id !== state.req) return;
      setStatus("");
      showProblem(tx("offline"));
    }
  }

  function closeForm() {
    $("form").hidden = true;
    $("summary").setAttribute("aria-expanded", "false");
  }
  function toggleForm() {
    const open = $("form").hidden;
    $("form").hidden = !open;
    $("summary").setAttribute("aria-expanded", String(open));
    if (open) $("from").focus();
  }

  // ---------------------------------------------------------------- comfort options: chips that re-ask the planner

  function paintProfiles() {
    $("tools").hidden = CD.static || !state.q;
    const box = $("profiles");
    box.replaceChildren(...UI.PROFILE_ORDER.map((key) => {
      const b = h("button", "pchip", pick(UI.PROFILES[key].label));
      b.type = "button";
      b.dataset.profile = key;
      b.setAttribute("aria-pressed", String(state.profile === key));
      if (key === "night") b.lang = "hi";
      b.addEventListener("click", () => setProfile(state.profile === key ? "" : key));
      return b;
    }));
    $("profile-note").textContent = state.profile ? pick(UI.PROFILES[state.profile].note) : "";
  }

  function setProfile(key) {
    state.profile = UI.profileKey(key);
    state.seat = state.profile === "seat";          // the seat option also marks the least crowded card
    paintProfiles();
    if (state.q) run(state.q); else renderResults();
  }

  function buildPresets() {
    const row = $("presets");
    row.replaceChildren();
    PRESETS.forEach((p) => {
      const b = h("button", "preset", `${p.from} → ${p.to}`, h("small", "", `${dayLabel(p.day)} ${p.depart}`));
      b.type = "button";
      b.addEventListener("click", () => run(Object.assign({}, p)));
      row.append(b);
    });
    markPreset(state.q);
  }

  let suggestTimer = null;
  function suggestPlaces(input) {
    clearTimeout(suggestTimer);
    const q = input.value.trim();
    if (q.length < 2) return;
    suggestTimer = setTimeout(async () => {
      try {
        const res = await api("/v1/places/search?" + new URLSearchParams({ q, limit: "8" }).toString());
        if (!res.ok) return;
        const body = await res.json();
        $("places").replaceChildren(...(body.places || []).map((p) => {
          const o = document.createElement("option");
          o.value = p.name;
          if (p.name_hi) o.label = p.name_hi;      // the Devanagari name beside the English one; typing it matches too
          return o;
        }));
      } catch (e) { /* suggestions are optional */ }
    }, 200);
  }

  // the demo's departure menu carries the day with the time ("weekday|18:00"); the live form has a time box and a day switch
  function formTime() {
    if (!CD.static) return { depart: $("depart").value, day: currentDay() };
    const [day, depart] = $("depart").value.split("|");
    return { depart, day };
  }

  function submitForm(ev) {
    ev.preventDefault();
    const q = { from: refOf($("from").value.trim()), to: refOf($("to").value.trim()), ...formTime() };
    if (!q.from || !q.to || !/^([01]?\d|2[0-3]):[0-5]\d$/.test(q.depart)) {
      showProblem(tx("badInput"));
      return;
    }
    run(q);
  }

  // ---------------------------------------------------------------- sheet

  function focusables(root) {
    return Array.from(root.querySelectorAll("button, [href], input, [tabindex]:not([tabindex='-1'])")).filter((e) => !e.disabled);
  }

  function openSheet(title, bodyNodes, opener) {
    state.opener = opener || null;
    $("sheet-title").textContent = title;
    $("sheet-close").setAttribute("aria-label", tx("close"));
    $("sheet-body").replaceChildren(...bodyNodes);
    $("sheet").hidden = false;
    document.body.style.overflow = "hidden";
    $("sheet-close").focus();
  }

  function closeSheet() {
    if ($("sheet").hidden) return;
    $("sheet").hidden = true;
    document.body.style.overflow = "";
    if (state.map) { state.map.remove(); state.map = null; }
    $("sheet-body").replaceChildren();
    if (state.opener && state.opener.focus) state.opener.focus();
  }

  function onSheetKey(ev) {
    if ($("sheet").hidden) return;
    if (ev.key === "Escape") { closeSheet(); return; }
    if (ev.key !== "Tab") return;
    const f = focusables($("sheet"));
    if (!f.length) return;
    const first = f[0], last = f[f.length - 1];
    if (ev.shiftKey && document.activeElement === first) { ev.preventDefault(); last.focus(); }
    else if (!ev.shiftKey && document.activeElement === last) { ev.preventDefault(); first.focus(); }
  }

  // ---------------------------------------------------------------- stretch sheet (tap the bar)

  function stretchItem(r) {
    if (r.kind === "walk") {
      const m = r.meters ? ` (${r.meters} m)` : "";
      return h("li", "stretch-row stretch-row--walk", h("span", "stretch-names", `${tx("walk")}${m}`), h("span", "stretch-min", mins(r.minutes)));
    }
    const names = r.from && r.to ? `${r.from} → ${r.to}` : r.from ? `${r.from} →` : r.to ? `→ ${r.to}` : `${tx("stretchNo")} ${r.index} / ${r.of}`;
    const noRecord = r.level === "no_data" || r.evidence === "none";
    const ev = noRecord ? EVIDENCE.none : EVIDENCE[r.evidence];
    const li = h("li", "stretch-row", h("span", "stretch-names", names), h("span", "stretch-min", mins(r.minutes)));
    const meta = h("span", "stretch-meta", chipEl(noRecord ? "no_data" : r.level));
    if (ev) meta.append(h("span", "evword", pick(ev)));
    li.append(meta);
    if (noRecord) {
      li.append(h("p", "stretch-sub", pick(UI.NO_RECORD)));
    } else if (r.people) {
      const lo = Math.round(r.people.lo), hi = Math.round(r.people.hi);
      const range = lo === hi ? `${lo}` : state.lang === "hi" ? `${lo} से ${hi}` : `${lo} to ${hi}`;
      const bits = [`${state.lang === "hi" ? "लगभग" : "about"} ${range} ${tx("people")}`];
      if (r.seats !== null && r.rated !== null) bits.push(`${r.seats} ${tx("seatsWord")}, ${tx("ratedFor")} ${r.rated}`);
      li.append(h("p", "stretch-sub", bits.join(" · ")));
    }
    const near = state.lang === "hi" ? (r.why_hi || r.why) : r.why;      // "Nearby: ..." from OpenStreetMap, never a cause
    if (near) li.append(h("p", "stretch-sub stretch-near", near));
    return li;
  }

  function openStretches(opt, opener) {
    const rows = UI.stretchRows(opt);
    const body = [h("p", "why-lead", tx("stretchLead"))];
    let current = null, list = null;
    for (const r of rows) {
      const lead = r.kind === "walk" ? "walk" : r.route;
      if (lead !== current || !list) {
        current = lead;
        list = h("ul", "stretch-list");
        if (r.kind === "bus") body.push(h("h3", "", `${tx("onBoard")}: ${r.route}`));
        body.push(list);
      }
      list.append(stretchItem(r));
    }
    if (rows.some((r) => r.why || r.why_hi)) {
      body.push(h("p", "stretch-sub", state.lang === "hi"
        ? "आसपास की जगहें: © OpenStreetMap योगदानकर्ता (ODbL)। ये पास की जगहें हैं, भीड़ की वजह नहीं।"
        : "Nearby places: © OpenStreetMap contributors (ODbL). Places that are close by, not the reason for the crowd."));
    }
    openSheet(tx("stretchTitle"), body, opener);
  }

  // ---------------------------------------------------------------- why sheet

  function whyLead() {
    const n = state.oneIn;
    const ok = Number.isFinite(n) && n > 0;
    if (state.lang === "hi") {
      const paren = ok ? ` (लगभग हर ${n} यात्रियों में से 1)` : "";
      return `${tx("whyLead")}${paren}, फिर बस में सवार सभी लोगों का अनुमान लगाने के लिए बढ़ाई गई गिनती, जो कभी बस की क्षमता से ज़्यादा नहीं होती। ${WOMEN_SENTENCE_HI}`;
    }
    const paren = ok ? ` (about 1 in ${n} riders)` : "";
    return `Based on app tickets${paren}, scaled up to estimate everyone on board — never more than a bus can hold. ${WOMEN_SENTENCE}`;
  }

  function peopleText(leg) {
    const withData = (leg.segments || []).filter((s) => Array.isArray(s.people) && s.people[1] !== null && s.people[1] !== undefined);
    if (!withData.length) return state.lang === "hi" ? `${leg.route}: इस रूट का डेटा नहीं है।` : `No ticket data for route ${leg.route}.`;
    const s = withData.reduce((a, b) => (b.people[1] > a.people[1] ? b : a));
    const [lo, mid, hi] = s.people.map((v) => Math.round(v));
    const range = lo === hi ? `${mid}` : state.lang === "hi" ? `${lo} से ${hi}` : `${lo} to ${hi}`;
    return state.lang === "hi"
      ? `${leg.route} पर सबसे भीड़ वाला हिस्सा: बस में लगभग ${range} लोग (अनुमान ${mid})। बस में ${s.seats} सीटें हैं और ${s.rated_total} लोगों की क्षमता है।`
      : `Busiest stretch on route ${leg.route}: about ${range} people on board (best guess ${mid}). The bus has ${s.seats} seats and is rated for ${s.rated_total} people.`;
  }

  function openWhy(opt, opener) {
    const body = [h("p", "why-lead", whyLead())];
    const day = (state.data && state.data.query && state.data.query.day) || (state.q && state.q.day) || "weekday";
    const wk = day === "weekend";
    body.push(h("p", "why-period", state.lang === "hi"
      ? `अक्टूबर 2026 के ${wk ? "सप्ताहांत" : "कार्यदिवस"}, त्योहारों का मौसम`
      : `October 2026 ${wk ? "weekends" : "weekdays"}, festival season`));
    for (const leg of busLegs(opt)) {
      body.push(h("h3", "", `${tx("onBoard")}: ${leg.route} · ${(state.lang === "hi" ? BUS_TYPE_HI : BUS_TYPE)[leg.bus_type] || leg.bus_type || ""}`));
      body.push(h("p", "", peopleText(leg)));
    }
    const flags = new Set();
    for (const s of segments(opt)) for (const f of s.flags || []) flags.add(f);
    const fw = state.lang === "hi" ? FLAG_WORDS_HI : FLAG_WORDS;
    const words = Array.from(flags).filter((f) => fw[f]).map((f) => fw[f]);
    if (words.length) {
      body.push(h("h3", "", tx("routeNotes")));
      body.push(h("ul", "", ...words.map((w) => h("li", "", w))));
    }
    openSheet(tx("why"), body, opener);
  }

  // ---------------------------------------------------------------- map (Leaflet loads only on demand)

  let leafletPromise = null;
  function loadLeaflet() {
    if (window.L) return Promise.resolve(window.L);
    if (leafletPromise) return leafletPromise;
    leafletPromise = new Promise((resolve, reject) => {
      const css = document.createElement("link");
      css.rel = "stylesheet";
      css.href = "https://unpkg.com/leaflet@1.9.4/dist/leaflet.css";
      css.integrity = "sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY=";
      css.crossOrigin = "";
      document.head.append(css);
      const js = document.createElement("script");
      js.src = "https://unpkg.com/leaflet@1.9.4/dist/leaflet.js";
      js.integrity = "sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo=";
      js.crossOrigin = "";
      js.onload = () => (window.L ? resolve(window.L) : reject(new Error("no leaflet")));
      js.onerror = () => { leafletPromise = null; reject(new Error("leaflet failed")); };
      document.head.append(js);
    });
    return leafletPromise;
  }

  const PIN = { board: "▲", change: "◆", alight: "■" };
  const PIN_LABEL = { board: "board", change: "changeHere", alight: "alight" };

  // where the rider gets on, changes and gets off, read from the first and last drawn point of each bus leg
  function stopPoints(opt) {
    const legs = busLegs(opt), pts = [];
    legs.forEach((leg, i) => {
      const segs = (leg.segments || []).filter((s) => Array.isArray(s.coords) && s.coords.length);
      if (!segs.length) return;
      const start = segs[0].coords[0], end = segs[segs.length - 1].coords[segs[segs.length - 1].coords.length - 1];
      const prev = pts[pts.length - 1];
      const same = prev && prev.at[0] === start[0] && prev.at[1] === start[1];
      if (same) prev.kind = "change";
      else pts.push({ kind: i === 0 ? "board" : "change", at: start, name: leg.from && leg.from.name });
      pts.push({ kind: i === legs.length - 1 ? "alight" : "change", at: end, name: leg.to && leg.to.name });
    });
    return pts;
  }

  function pinIcon(L, kind) {
    const el = h("span", "pin pin--" + kind, PIN[kind]);
    el.setAttribute("aria-hidden", "true");
    return L.divIcon({ className: "pin-wrap", html: el, iconSize: [30, 30], iconAnchor: [15, 15] });
  }

  async function openMap(opt, opener) {
    const holder = h("div", "map");
    holder.id = "map";
    const legend = h("div", "legend");
    for (const lv of ["seats", "standing", "crowded", "no_data"]) legend.append(h("span", "l-" + lv, pick(LEVEL[lv])));
    const pinKey = h("div", "legend pin-key");
    for (const k of ["board", "change", "alight"]) pinKey.append(h("span", "pin-key-item", h("span", "pin pin--" + k, PIN[k]), pick(T[PIN_LABEL[k]])));
    openSheet(tx("mapTitle"), [legend, pinKey, holder], opener);
    let L;
    try {
      L = await loadLeaflet();
    } catch (e) {
      if (!$("sheet").hidden) $("sheet-body").replaceChildren(h("p", "problem", tx("mapFail")));
      return;
    }
    if ($("sheet").hidden || !holder.isConnected) return;
    const map = L.map(holder);
    state.map = map;
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    }).addTo(map);
    const all = [];
    for (const s of segments(opt)) {
      if (!Array.isArray(s.coords) || s.coords.length < 2) continue;
      const lv = LEVEL[s.level] ? s.level : "no_data";
      const line = L.polyline(s.coords, { color: LEVEL[lv].color, weight: 6, opacity: 0.9, dashArray: lv === "no_data" ? "4 8" : null });
      line.bindTooltip(h("span", "", pick(LEVEL[lv])));
      line.addTo(map);
      all.push(...s.coords);
    }
    const pins = stopPoints(opt);
    for (const pt of pins) {
      const m = L.marker(pt.at, { icon: pinIcon(L, pt.kind), keyboard: false, zIndexOffset: pt.kind === "change" ? 0 : 200 });
      m.bindTooltip(h("span", "", pt.name ? `${pick(T[PIN_LABEL[pt.kind]])}: ${pt.name}` : pick(T[PIN_LABEL[pt.kind]])), { direction: "top", offset: [0, -12] });
      m.addTo(map);
      all.push(pt.at);
    }
    if (all.length) map.fitBounds(L.latLngBounds(all), { padding: [36, 36], maxZoom: 16 }); else map.setView([28.6139, 77.209], 11);
    setTimeout(() => map.invalidateSize(), 50);
  }

  // ---------------------------------------------------------------- static demo: menus instead of typing

  function option(value, label) {
    const o = document.createElement("option");
    o.value = value;
    o.textContent = label;
    return o;
  }

  function slotLabels() {
    for (const o of document.querySelectorAll("#depart option")) {
      const [day, depart] = o.value.split("|");
      o.textContent = `${dayLabel(day)} ${depart}`;
    }
  }

  // swap the two place boxes and the time box for menus built from places.json; the day switch is no longer needed
  async function setupStatic() {
    const meta = await CD.meta();
    for (const id of ["from", "to"]) {
      const sel = document.createElement("select");
      sel.id = id;
      sel.name = id;
      sel.required = true;
      sel.append(...(meta.places || []).map((p) => option(p.name, p.name)));
      $(id).replaceWith(sel);
    }
    const when = document.createElement("select");
    when.id = "depart";
    when.name = "depart";
    when.required = true;
    when.append(...(meta.slots || []).map((sl) => option(`${sl.day}|${sl.depart}`, "")));
    $("depart").replaceWith(when);
    document.querySelector(".seg").hidden = true;
    $("places").remove();
    slotLabels();
    await CD.banner($("demo-banner"), "commuter", state.lang).catch(() => { /* the banner is optional */ });
  }

  // ---------------------------------------------------------------- home, saved and the little router

  const VIEWS = ["home", "stop", "saved", "plan"];
  const VIEW_TITLE = { home: "title", stop: "stopTitle", saved: "savedTitle", plan: "planTitle" };

  function parseHash() {
    const m = /^#\/(stop|plan|saved)(?:\/(.*))?$/.exec(location.hash || "");
    if (!m) return { view: "home", param: "" };
    let param = "";
    try { param = m[2] ? decodeURIComponent(m[2]) : ""; } catch (e) { param = ""; }
    return { view: m[1], param };
  }

  const other = (lang) => (lang === "hi" ? "en" : "hi");

  function buildHome() {
    const defs = [["entry-stop", "pin", "stopTitle", "stopSub"], ["entry-plan", "route", "planTitle", "planSub"], ["entry-saved", "star", "savedTitle", "savedSub"]];
    for (const [id, ic, title, sub] of defs) {
      const alt = h("span", "entry-alt", T[title][other(state.lang)]);
      alt.lang = other(state.lang);
      $(id).replaceChildren(
        h("span", "entry-icon", UI.icon(ic)),
        h("span", "entry-text", h("span", "entry-main", tx(title)), h("span", "entry-sub", tx(sub)), alt));
    }
    $("lang-choice").hidden = savedLang() !== null;
  }

  function buildSaved() {
    const v = UI.readSaved();
    const box = $("saved-root");
    const kids = [];
    const pins = UI.readPins();
    if (!v.stops.length && !v.trips.length && !pins.length) kids.push(h("p", "notice", tx("savedEmpty")));
    if (v.stops.length) {
      const ul = h("ul", "groups");
      for (const s of v.stops) {
        const a = h("a", "group-btn", h("span", "group-icon", UI.icon("pin")), h("span", "group-text", h("span", "group-name", s.name || s.stop_id),
          s.towards && s.towards.length ? h("span", "group-sub", state.lang === "hi" ? `${s.towards[0].split(" / ")[0]} की ओर` : `Towards ${s.towards[0].split(" / ")[0]}`) : null));
        a.href = "#/stop/" + encodeURIComponent(s.stop_id);
        ul.append(h("li", "", a));
      }
      kids.push(h("section", "saved-block", h("h3", "sub-h", tx("savedStops")), ul));
    }
    if (v.trips.length) {
      const ul = h("ul", "groups");
      for (const t of v.trips) {
        const b = h("button", "group-btn", h("span", "group-icon", UI.icon("route")), h("span", "group-text",
          h("span", "group-name", `${t.from} → ${t.to}`), h("span", "group-sub", `${dayLabel(t.day)} ${t.depart}`)));
        b.type = "button";
        b.addEventListener("click", () => { state.pendingTrip = t; location.hash = "#/plan"; });
        ul.append(h("li", "", b));
      }
      kids.push(h("section", "saved-block", h("h3", "sub-h", tx("savedTrips")), ul));
    }
    if (pins.length) {
      const ul = h("ul", "groups");
      for (const p of pins) {
        const a = h("a", "group-btn", h("span", "group-icon", UI.icon("star")), h("span", "group-text",
          h("span", "group-name", p.route), h("span", "group-sub", `${tx("pinnedAt")} ${p.name || p.stop_id}`)));
        a.href = "#/stop/" + encodeURIComponent(p.stop_id);
        ul.append(h("li", "", a));
      }
      kids.unshift(h("section", "saved-block", h("h3", "sub-h", tx("savedPins")), ul));
    }
    if (v.stops.length || v.trips.length) {
      const clear = h("button", "btn", tx("savedClear"));
      clear.type = "button";
      clear.addEventListener("click", () => { UI.clearSaved(); buildSaved(); });
      kids.push(clear);
    }
    kids.push(h("p", "hint", tx("savedNote")));
    box.replaceChildren(...kids);
  }

  // IST wall clock: the planner form starts at "now" and the weekend profile on weekends
  function nowIST() {
    try {
      const f = new Intl.DateTimeFormat("en-GB", { timeZone: "Asia/Kolkata", weekday: "short", hour: "2-digit", minute: "2-digit", hour12: false });
      const p = Object.fromEntries(f.formatToParts(new Date()).map((x) => [x.type, x.value]));
      return { depart: `${p.hour === "24" ? "00" : p.hour}:${p.minute}`, day: p.weekday === "Sat" || p.weekday === "Sun" ? "weekend" : "weekday" };
    } catch (e) { return { depart: "18:00", day: "weekday" }; }
  }

  function prefillName() {
    try { return new URLSearchParams(location.search).get("from"); } catch (e) { return null; }
  }

  // "Plan a trip from here" arrives as ?from=<place>#/plan: fill the From box, leave To for the rider
  function applyPrefill(name) {
    state.prefilled = name;
    const now = nowIST();
    if (!CD.static) { $("depart").value = now.depart; setDay(now.day); }
    $("from").value = name;
    $("to").value = "";
    $("form").hidden = false;
    $("summary").setAttribute("aria-expanded", "true");
    $("to").focus();
  }

  function startPlan() {
    const first = !state.planStarted;
    state.planStarted = true;
    if (state.pendingTrip) { const t = state.pendingTrip; state.pendingTrip = null; run(Object.assign({}, t)); return; }
    const full = queryFromUrl();
    const pre = prefillName();
    if (full && first) { run(full); return; }
    if (pre && pre !== state.prefilled && !full) { applyPrefill(pre); if (first) { updateSummary(); } return; }
    if (first) run(Object.assign({}, PRESETS[0]));
  }

  function route() {
    const { view, param } = parseHash();
    const prev = state.view;
    if (prev === "stop" && view !== "stop" && UI.screens.stop) UI.screens.stop.hide();
    state.view = view;
    if (prev !== view) UI.setOffline(false);            // the screen about to open says it itself if it shows saved results
    for (const v of VIEWS) $("view-" + v).hidden = v !== view;
    $("back").hidden = view === "home";
    if (view === "home") buildHome();
    else if (view === "saved") buildSaved();
    else if (view === "stop") {
      if (UI.screens.stop) UI.screens.stop.show(param);
      else $("stop-root").replaceChildren(h("p", "notice", tx("offline")));
    } else if (view === "plan") startPlan();
    document.title = view === "home" ? tx("title") : `${tx(VIEW_TITLE[view])} · ${tx("title")}`;
    if (prev !== view || view === "stop") {
      window.scrollTo(0, 0);
      const heading = document.querySelector(`#view-${view} [tabindex="-1"]`);
      if (heading) heading.focus({ preventScroll: true });
    }
  }

  // ---------------------------------------------------------------- language

  function applyLang(lang, remember) {
    state.lang = lang;
    if (remember !== false) storeLang(lang);
    document.documentElement.lang = lang === "hi" ? "hi" : "en";
    document.body.dataset.lang = lang;
    document.querySelectorAll("[data-t]").forEach((el) => { el.textContent = tx(el.dataset.t); });
    document.querySelectorAll(".lang-btn").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.lang === lang)));
    $("sheet-close").setAttribute("aria-label", tx("close"));
    if (CD.static) slotLabels();
    updateSummary();
    buildPresets();
    buildKey();
    renderResults();
    buildHome();
    if (state.view === "saved") buildSaved();
    UI.setLang(lang);
    document.title = state.view === "home" ? tx("title") : `${tx(VIEW_TITLE[state.view])} · ${tx("title")}`;
    if (CD.static) CD.banner($("demo-banner"), "commuter", state.lang).catch(() => { /* the banner is optional */ });
  }

  // ---------------------------------------------------------------- start

  async function loadHealth() {
    try {
      const res = await api("/v1/health");
      if (!res.ok) return;
      const body = await res.json();
      const n = body.app_riders_one_in;
      state.oneIn = Number.isFinite(n) && n > 0 ? n : null;
    } catch (e) { /* the parenthetical is simply left out */ }
  }

  function queryFromUrl() {
    try {
      const p = new URLSearchParams(location.search);
      const q = { from: p.get("from"), to: p.get("to"), depart: p.get("depart"), day: p.get("day") };
      if (q.from && q.to && /^\d\d?:\d\d$/.test(q.depart || "") && ["weekday", "weekend"].includes(q.day)) {
        for (const [k, lab] of [["from", "fl"], ["to", "tl"]]) {
          const name = (p.get(lab) || "").trim().slice(0, 120);
          if (name && REF.test(q[k])) state.labels[q[k]] = name;
        }
        const pr = UI.profileKey(p.get("profile"));
        if (pr && !CD.static) { state.profile = pr; state.seat = pr === "seat"; }
        return q;
      }
    } catch (e) { /* ignore */ }
    return null;
  }

  async function init() {
    if (CD.static) {
      try { await setupStatic(); } catch (e) { showProblem(tx("offline")); return; }
    }
    document.querySelectorAll(".lang-btn").forEach((b) => b.addEventListener("click", () => applyLang(b.dataset.lang)));
    document.querySelectorAll("[data-pick-lang]").forEach((b) => b.addEventListener("click", () => { applyLang(b.dataset.pickLang); buildHome(); }));
    document.querySelectorAll(".seg-btn").forEach((b) => b.addEventListener("click", () => setDay(b.dataset.day)));
    $("summary").addEventListener("click", toggleForm);
    $("form").addEventListener("submit", submitForm);
    if (!CD.static) {
      $("from").addEventListener("input", (e) => suggestPlaces(e.target));
      $("to").addEventListener("input", (e) => suggestPlaces(e.target));
    }
    document.querySelectorAll("[data-close]").forEach((el) => el.addEventListener("click", closeSheet));
    document.addEventListener("keydown", onSheetKey);

    // an old link with a full planner query (and no hash) still opens the planner
    if (!location.hash && (queryFromUrl() || prefillName())) {
      try { history.replaceState(null, "", location.pathname + location.search + "#/plan"); } catch (e) { /* fine */ }
    }
    const saved = savedLang();
    const onHome = parseHash().view === "home";
    const nav = (navigator.language || "").toLowerCase().startsWith("hi") ? "hi" : "en";
    // first run on the home screen: Hindi first, with the choice shown; deep links follow the browser language
    applyLang(saved === "hi" || saved === "en" ? saved : (onHome ? "hi" : nav), false);
    window.addEventListener("hashchange", route);
    loadHealth();
    route();
  }

  init();
})();
