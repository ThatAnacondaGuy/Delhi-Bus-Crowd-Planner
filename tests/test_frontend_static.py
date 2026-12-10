"""Static checks on the commuter screen (no browser is installed here; the controller does the real browser run)."""
import re
from pathlib import Path

import pytest

from tests.test_api import client, toy  # noqa: F401  (fixtures: the toy-data app)

FRONT = Path(__file__).resolve().parents[1] / "frontend"
FILES = {n: (FRONT / n) for n in ("index.html", "app.css", "app.js", "common.js", "stop.js", "stop.css", "sw.js")}
FORBIDDEN = re.compile(r"κ|kappa|mcraptor|pareto|sigmoid|\bscore\b", re.I)
COPY = [("No crowd seen", "भीड़ नहीं दिखी"),
        ("Usually standing", "आमतौर पर खड़े होकर जाना पड़ता है"),
        ("Usually crowded", "आमतौर पर भारी भीड़"),
        ("No data", "जानकारी नहीं"),
        ("Seen often in tickets", "टिकटों में अक्सर दिखा"),
        ("Rough guess", "अंदाज़ा"),
        ("Full buses may not stop", "भरी बस शायद न रुके")]
CREDIT = "Data: Transport Stack / IIIT Delhi; ticketing from ONDC e-ticketing."


def text(name: str) -> str:
    return FILES[name].read_text(encoding="utf-8")


def scripts() -> str:
    """The commuter scripts together: the shared table lives in common.js, the planner in app.js, the stop screen in stop.js."""
    return "\n".join(text(n) for n in ("common.js", "app.js", "stop.js"))


def everything() -> str:
    return "\n".join(text(n) for n in FILES)


def test_files_exist():
    assert all(p.is_file() for p in FILES.values())


def test_no_tailwind_cdn_no_chartjs_leaflet_pinned():
    allt = everything()
    assert "cdn.tailwindcss.com" not in allt
    assert not re.search(r"chart\.?js", allt, re.I)
    assert "leaflet@1.9.4/dist/leaflet.js" in allt and "leaflet@1.9.4/dist/leaflet.css" in allt
    assert not re.search(r"leaflet@(?!1\.9\.4)", allt)


def test_leaflet_is_lazy():
    assert "leaflet" not in text("index.html").lower()          # only app.js loads it, on the Show map tap


def test_all_copy_strings_present():
    allt = everything()
    for en, hi in COPY:
        assert en in allt, en
        assert hi in allt, hi


def test_credit_line():
    assert CREDIT in text("index.html")


def test_no_forbidden_words():
    for n in FILES:
        assert not FORBIDDEN.search(text(n)), n


def test_no_percent_next_to_a_level():
    # the time bar uses flex weights, so neither the page nor the script contains a percent sign at all
    for n in ("index.html", "app.js", "common.js", "stop.js"):
        assert "%" not in text(n), n
    assert not re.search(r"content:[^;}]*%", text("app.css"))


def test_levels_pair_word_dots_colour():
    js, css = scripts(), text("app.css")
    for dots in ("●○○", "●●○", "●●●"):
        assert dots in js
    for lv in ("seats", "standing", "crowded", "no_data"):
        assert f".lvl-{lv}" in css
    assert re.search(r"\.lvl-no_data[^{]*\{[^}]*dashed", css)


def test_api_strings_never_go_through_innerhtml():
    js = scripts()
    assert "innerHTML" not in js and "insertAdjacentHTML" not in js and "document.write" not in js
    assert "outerHTML" not in js and "eval(" not in js


def test_base_size_and_tap_targets():
    css = text("app.css")
    assert re.search(r"font-size:\s*16px", css) and "48px" in css
    assert "Noto Sans Devanagari" in css + text("index.html")
    assert 'name="viewport"' in text("index.html")


def test_presets_in_order():
    js = text("app.js")
    spots = [js.index(p) for p in ("ISBT Anand Vihar", "Ambedkar Nagar", "Chirag Delhi")]
    assert spots == sorted(spots)
    assert js.count("Ambedkar Nagar") >= 2 and "AIIMS" in js and "Shivaji Stadium Terminal" in js


def test_hindi_labels_for_roles_and_buttons():
    js = scripts()
    for hi in ("सबसे तेज़", "कम भीड़", "थोड़ा बाद निकलें", "क्यों?", "नक्शा देखें", "मुझे सीट चाहिए",
               "सोम–शुक्र", "शनि–रवि", "रास्ता देखें"):
        assert hi in js, hi


def test_why_sheet_text_and_dynamic_n():
    js = scripts()
    assert "Women riding free and pass holders are not in this data, so buses can be fuller than shown." in js
    assert "app_riders_one_in" in js and "never more than a bus can hold" in js
    assert not re.search(r"1 in 40|1 in 44", js)             # N comes from /v1/health, never hard-coded


def test_card_renders_no_data():
    """Structural: no browser here. no_data maps to the No data copy and the grey dashed chip; a null headline
    (walk-only option) is handled; the api's no_data headline (evidence none) gets no evidence line."""
    js, css = scripts(), text("app.css")
    assert re.search(r"no_data\s*:\s*\{[^}]*en:\s*\"No data\"", js, re.S)
    assert "chip lvl-" in js or "lvl-${" in js or '"lvl-" +' in js
    assert re.search(r"\.lvl-no_data[^{]*\{[^}]*(grey|gray|#[0-9a-f]{3,6})[^}]*dashed|\.lvl-no_data[^{]*\{[^}]*dashed", css)
    assert re.search(r"headline\s*(===|==)\s*null|!\s*\w+\.headline|headline\s*\?", js)
    assert "walk" in js and "evidence" in js


# ---------------------------------------------------------------- operator view (Task 18)

OP_FILES = {n: (FRONT / n) for n in ("operator.html", "operator.js")}


def optext(name: str) -> str:
    return OP_FILES[name].read_text(encoding="utf-8")


def op_everything() -> str:
    return "\n".join(optext(n) for n in OP_FILES) + "\n" + text("app.css") + "\n" + (FRONT / "operator.css").read_text(encoding="utf-8")


def test_operator_files_exist():
    assert all(p.is_file() for p in OP_FILES.values())


def test_operator_standard_terms_and_title():
    html = optext("operator.html")
    for s in ("Extra trips that help most", "maximum load section", "load factor"):
        assert s in html, s
    assert "Cluster (DIMTS)" in optext("operator.js") + html


def test_operator_links_csv_and_apis():
    allt = optext("operator.html") + optext("operator.js")
    assert "/v1/operator/trips.csv" in allt
    for api in ("/v1/operator/trips", "/v1/corridors", "/v1/crowding"):
        assert api in optext("operator.js"), api


def test_operator_no_forbidden_words_no_tailwind_leaflet_pinned():
    for n in OP_FILES:
        assert not FORBIDDEN.search(optext(n)), n
    allt = op_everything()
    assert "cdn.tailwindcss.com" not in allt
    assert not re.search(r"chart\.?js", allt, re.I)
    assert "leaflet@1.9.4/dist/leaflet.js" in allt and "leaflet@1.9.4/dist/leaflet.css" in allt
    assert not re.search(r"leaflet@(?!1\.9\.4)", allt)
    assert "sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo=" in allt     # same SRI as the commuter map
    assert "tile.openstreetmap.org" in allt and "OpenStreetMap" in allt


def test_operator_css_has_no_forbidden_words():
    css = (FRONT / "operator.css").read_text(encoding="utf-8")
    assert not FORBIDDEN.search(css)
    assert "/static/operator.css" in optext("operator.html") and "/static/app.css" in optext("operator.html")


def test_operator_credit_line_and_viewport():
    html = optext("operator.html")
    assert CREDIT in html and 'name="viewport"' in html


def test_operator_api_strings_never_go_through_innerhtml():
    js = optext("operator.js")
    assert "innerHTML" not in js and "insertAdjacentHTML" not in js and "document.write" not in js


def test_operator_day_switch_defaults_weekday_and_slider_steps():
    html, js = optext("operator.html"), optext("operator.js")
    assert re.search(r'data-day="weekday"[^>]*aria-pressed="true"', html)
    assert re.search(r'data-day="weekend"[^>]*aria-pressed="false"', html)
    assert 'type="range"' in html                                   # the corridor time slider
    assert re.search(r"weekday\s*:\s*30", js) and re.search(r"weekend\s*:\s*60", js)   # 30-min and 60-min steps


def test_operator_legends_pair_words_with_colour():
    js, html = optext("operator.js"), optext("operator.html")
    for word in ("No crowd seen", "Standing", "Crowded", "No data"):
        assert word in js, word
    assert "Seats:" not in js and "seats are usually free" not in js.lower()
    assert "aria-label" in js                                        # heat-strip cells carry a text label
    assert "buses that ran" in (js + html).lower() and "estimate" in js.lower()


# ---------------------------------------------------------------- polish pass (Task 17b)

def test_first_screen_explains_itself():
    html, js, css = text("index.html"), text("app.js"), text("app.css")
    assert 'id="tagline"' in html and 'data-t="tagline"' in html and 'id="key"' in html
    assert "tagline:" in js and "buildKey" in js
    assert ".key" in css
    # the key reuses the same level table as the chips, so word + dots + colour cannot drift apart
    assert re.search(r"function buildKey[^}]*pick\(L\)", js, re.S) or "pick(level(" in js


def test_cards_have_route_pills_callout_and_focus_ring():
    js, css = text("app.js"), text("app.css")
    assert "route-pill" in js and ".route-pill" in css
    assert "callout" in js and ".callout" in css
    assert css.count(":focus-visible") >= 2


def test_motion_is_gentle_and_switched_off_for_reduced_motion():
    css = text("app.css")
    assert "@keyframes" in css
    m = re.search(r"@media \(prefers-reduced-motion: reduce\)\s*\{(.*?)\n\}", css, re.S)
    assert m and "animation: none" in m.group(1) and "transition" in m.group(1)
    for ms in re.findall(r"animation:[^;]*?(\d+)ms", css):
        assert 150 <= int(ms) <= 400, ms


def test_map_has_stop_markers_and_a_marker_legend():
    js = text("app.js")
    for word in ("board", "change", "alight"):
        assert word in js
    assert "divIcon" in js and "maxZoom" in js and ".pin" in text("app.css")


def test_hindi_for_why_lead_flag_words_and_demo_banner():
    js = scripts()
    assert "FLAG_WORDS_HI" in js and "WOMEN_SENTENCE_HI" in js
    for hi in ("ऐप टिकटों पर आधारित", "भरी बस", "महिला"):
        assert hi in js
    data = (FRONT / "data.js").read_text(encoding="utf-8")
    assert "लाइव डेमो" in data and "lang" in data
    assert "banner(" in js and re.search(r"banner\(.*state\.lang", js)


def test_operator_tiles_slider_ticks_wrapped_notes_and_sticky_header():
    html, js, css = optext("operator.html"), optext("operator.js"), (FRONT / "operator.css").read_text(encoding="utf-8")
    assert 'id="tiles"' in html and "renderTiles" in js
    assert "reduce" in js                                  # the tiles are sums over the rows already loaded
    assert re.search(r"\.op-table thead th\s*\{[^}]*position:\s*sticky", css)
    assert re.search(r"\.op-flags\s*\{[^}]*min-width:\s*(?:1[5-9]|2\d)\dpx", css) and "white-space: normal" in css
    assert 'id="ticks"' in html and "renderTicks" in js
    assert "prefers-reduced-motion" in css or "transition" not in css


# ---------------------------------------------------------------- the compact demo banner (Task 21b)

def test_demo_banner_is_one_short_line_on_phones_with_the_full_sentence_behind_a_tap():
    data = (FRONT / "data.js").read_text(encoding="utf-8")
    css = text("app.css")
    assert "demo-short" in data and "demo-full" in data and "demo-more" in data
    assert "Full planner on GitHub ›" in data and "Demo trips" in data      # honest and short
    assert 'setAttribute("aria-expanded"' in data and "demo-open" in data  # the tap opens the full sentence
    base = re.search(r"\.demo-banner\s*\{([^}]*)\}", css).group(1)
    assert re.search(r"font-size:\s*(1[6-9]|2\d)px", base), "phone banner text must be at least 16px"
    assert re.search(r"\.demo-short\s*\{[^}]*white-space:\s*nowrap", css)   # one line, never wraps
    assert re.search(r"\.demo-full\s*\{[^}]*display:\s*none", css)           # hidden on phones until tapped
    wide = re.search(r"@media \(min-width: 600px\)\s*\{\s*\.demo-banner[^}]*\}\s*\.demo-banner \.demo-short\s*\{\s*display:\s*none", css)
    assert wide, "from 600px the full sentence replaces the short line"


# ---------------------------------------------------------------- shared pure helpers (run in node when it is installed)

import json
import shutil
import subprocess

NODE = shutil.which("node")


def node_eval(expr: str):
    code = f"const c = require({json.dumps(str(FRONT / 'common.js'))}); console.log(JSON.stringify({expr}));"
    out = subprocess.run([NODE, "-e", code], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_route_base_and_filter_ignore_direction_suffixes():
    assert node_eval('["578DOWN","578UP","534STL","764","D-3UP"," 12 up "].map(c.routeBase)') == ["578", "578", "534", "764", "D-3", "12"]
    assert node_eval('[c.matchRoute("578DOWN","57"), c.matchRoute("578UP","578up"), c.matchRoute("764","57"), c.matchRoute("764","")]') == [True, True, False, True]


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_eta_is_always_a_band_or_now_and_towards_is_cut_at_slash():
    assert node_eval('[c.etaText({lo_min:4,hi_min:7},"en"), c.etaText({lo_min:4,hi_min:7},"hi"), c.etaText({lo_min:0,hi_min:0},"en"), c.etaText(null,"en")]') == [
        "4–7 min", "4–7 मिनट", "Now", ""]
    assert node_eval('c.towardsShort("Anand Vihar ISBT / Kaushambi")') == "Anand Vihar ISBT"


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_distance_and_route_count_helpers():
    assert node_eval('[c.distText(347,"en"), c.distText(1234,"en"), c.distText(null,"en"), c.distText(5,"hi")]') == ["350 m", "1.2 km", "", "10 मी"]
    assert node_eval('c.routeCount({sides:[{routes:["578UP","764"]},{routes:["578DOWN"]}]})') == 2


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_unknown_level_is_shown_as_no_data_never_as_a_level():
    assert node_eval('[c.levelKey("seats"), c.levelKey("weird"), c.levelKey(undefined)]') == ["seats", "no_data", "no_data"]


# ---------------------------------------------------------------- finals: new look, Hindi-first home, At my stop

def css_rules(css: str) -> dict[str, str]:
    """selector list -> declarations, for the flat (non-nested) rules in the file."""
    out = {}
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    for m in re.finditer(r"(?<![\w-])([^{}@;]+?)\s*\{([^{}]*)\}", css):
        out[" ".join(m.group(1).split())] = m.group(2)
    return out


def test_theme_tokens_cream_saffron_maroon_and_fonts():
    css = text("app.css")
    assert re.search(r"--bg:\s*#FBF3E4", css, re.I)
    assert re.search(r"--saffron:\s*#F4B400", css, re.I)
    assert re.search(r"--maroon:\s*#8C1515", css, re.I)
    top = css_rules(css)[".top"]
    assert "var(--saffron)" in top and "color: var(--ink)" in top        # saffron header with DARK text
    assert re.search(r"\.primary\s*\{[^}]*background:\s*var\(--maroon\)", css)
    for page in ("index.html", "operator.html"):
        html = (FRONT / page).read_text(encoding="utf-8")
        assert "fonts.googleapis.com/css2" in html and "Poppins" in html and "Noto+Sans+Devanagari" in html, page
    assert "Poppins" in css and "Noto Sans Devanagari" in css


def test_card_radius_is_16_to_24_with_a_soft_shadow():
    css = text("app.css")
    r = int(re.search(r"--radius:\s*(\d+)px", css).group(1))
    assert 16 <= r <= 24
    assert re.search(r"--shadow:\s*[^;]*rgba", css)
    assert re.search(r"\.card\s*\{[^}]*border-radius:\s*var\(--radius\)[^}]*box-shadow:\s*var\(--shadow\)", css, re.S)


def test_level_colours_stay_inside_cards():
    """The four level colours may be used by the chips, bars and map; never by the page chrome (header, entries, tabs,
    buttons, banners)."""
    rules = {}
    for n in ("app.css", "stop.css"):
        rules.update(css_rules(text(n)))
    chrome = (".top", ".entry", ".entry--stop", ".tab", ".primary", ".toggle", ".banner", ".banner--ok", ".banner--warn",
              ".lang-btn", ".back", ".btn", ".btn--maroon", ".morebtn", ".group-btn", ".view-title", ".home-title")
    for sel in chrome:
        body = rules.get(sel, "")
        assert not re.search(r"--(seats|standing|crowded)\b", body), sel


def test_no_seat_selling_copy_anywhere():
    allt = everything() + "\n" + "\n".join((FRONT / n).read_text(encoding="utf-8") for n in ("operator.html", "operator.js", "data.js"))
    low = allt.lower()
    for banned in ("शायद सीट", "Probably seats", "Usually seats", "आमतौर पर सीट", "Based on many tickets", "chance of a seat",
                   "seats are usually free"):
        assert banned.lower() not in low, banned
    assert "green" not in text("app.css").lower() and "green" not in text("stop.css").lower()
    assert re.search(r"--seats:\s*#0f766e", text("app.css"))            # teal, as before; not a green "go" colour
    assert "Your least crowded option" in text("app.js")


def test_home_is_hindi_first_with_three_big_entries_and_a_first_run_language_choice():
    html, js = text("index.html"), text("app.js")
    for href in ("#/stop", "#/plan", "#/saved"):
        assert f'href="{href}"' in html
    assert html.count('class="entry ') == 3
    for hi, en in (("मेरे स्टॉप पर", "At my stop"), ("यात्रा योजना", "Plan a trip"), ("सहेजे गए", "Saved")):
        assert hi in js and en in js
    assert 'data-pick-lang="hi"' in html and 'data-pick-lang="en"' in html and "हिन्दी" in html and "English" in html
    assert 'id="lang-choice"' in html and re.search(r"lang-choice[^;]*hidden\s*=\s*savedLang\(\)\s*!==\s*null", js)
    assert re.search(r'data-lang="hi"[^>]*aria-pressed="true"', html)                # Hindi is the first button and the default
    assert html.index('data-lang="hi"') < html.index('data-lang="en"')


def test_saved_is_local_recent_stops_and_trips_only():
    common, js = text("common.js"), text("app.js")
    assert "localStorage" in common and "saveStop" in common and "saveTrip" in common and "clearSaved" in common
    assert "fetch" not in common                                                      # nothing about "saved" is sent anywhere
    assert "Saved only on this phone" in js and "सिर्फ़ इस फ़ोन में सहेजा गया" in js
    assert "UI.saveTrip" in js and "UI.saveStop" in text("stop.js")


def test_stop_screen_follows_the_contract():
    js = text("stop.js")
    for path in ("/v1/stops/near", "/v1/stops/search", "/next", "/v1/places/search"):
        assert path in js, path
    for key in ("distance_m", "sides", "stop_id", "towards", "routes", "feed_age_s", "route_id", "source",
                "lo_min", "hi_min", "time", "level", "evidence", "how_sure", "next_stops", "notes", "at", "day"):
        assert re.search(rf"\b{key}\b", js + text("common.js")), key
    for status in ("live", "stale", "offline"):
        assert f'"{status}"' in js, status
    assert '"timetable"' in js and '"live"' in js


def test_stop_screen_behaviour_constants_and_entries():
    js = text("stop.js")
    assert re.search(r"POLL_MS\s*=\s*20000", js)                                       # the server reads the feed every 20 s at most
    assert re.search(r"STALE_AFTER_S\s*=\s*60", js)
    assert "TAP_GUARD_MS" in js and "visibilitychange" in js and "geolocation" in js
    # three ways in
    for k in ("tabNear", "tabSearch", "tabBus"):
        assert k in js
    assert "getCurrentPosition" in js and 'inputMode = "numeric"' in js
    assert '"A", "B", "D-", "E"' in js
    for word in ("Live now", "Timetable", "Which side are you on?", "Plan a trip from here", "Next stops", "How sure"):
        assert word in js, word
    for hi in ("अभी चल रही", "समय-सारणी", "आप किस तरफ़ खड़े हैं?", "यहाँ से यात्रा की योजना", "अगले स्टॉप", "कितना पक्का"):
        assert hi in js, hi
    # the plan link is shown only when the stop's name is a place the planner resolves
    assert re.search(r"placeName", js) and re.search(r"\.toLowerCase\(\)\s*===\s*name\.toLowerCase\(\)", js)


def test_stop_rows_pair_word_dots_colour_and_never_show_a_level_for_no_record():
    js = text("stop.js")
    assert 'r.level === "no_data" || r.evidence === "none"' in js
    assert "UI.EVIDENCE.none" in js and "UI.NO_RECORD" in js
    assert "chip(lv)" in js                                                           # the same chip as the planner
    css = text("stop.css")
    assert re.search(r"\.srow-main\s*\{[^}]*min-height:\s*72px", css)
    assert re.search(r"\.lkey\s*\{[^}]*min-height:\s*48px", css) and re.search(r"\.input\s*\{[^}]*min-height:\s*5\dpx", css)
    assert re.search(r"\.group-btn\s*\{[^}]*min-height:\s*(6\d|[7-9]\d)px", text("app.css"))


def test_stop_screen_fixture_values_are_all_handled():
    """The contract fixture (written by the live track) uses only levels, evidence words and sources the screen knows."""
    fx = Path(__file__).resolve().parent / "fixtures" / "stop_next_example.json"
    if not fx.is_file():
        pytest.skip("fixture not written yet")
    body = json.loads(fx.read_text(encoding="utf-8"))
    common = text("common.js")
    for key in ("stop", "generated_at", "live", "rows", "notes"):
        assert key in body, key
    assert body["live"]["status"] in ("live", "stale", "offline")
    for r in body["rows"]:
        assert r["source"] in ("live", "timetable")
        assert r["level"] in ("seats", "standing", "crowded", "no_data")
        assert r["evidence"] in ("firm", "rough", "none")
        assert f"{r['level']}:" in common and f"{r['evidence']}:" in common
        assert (r["eta"] is not None) == (r["source"] == "live")
        assert (r["time"] is not None) == (r["source"] == "timetable")


def test_no_new_hosts_beyond_fonts_and_pinned_leaflet():
    allowed = {"fonts.googleapis.com", "fonts.gstatic.com", "unpkg.com", "tile.openstreetmap.org", "www.openstreetmap.org",
               "github.com", "www.w3.org"}
    blob = everything() + "\n" + "\n".join((FRONT / n).read_text(encoding="utf-8") for n in ("operator.html", "operator.js", "operator.css", "data.js"))
    hosts = set(re.findall(r"https?://([A-Za-z0-9.\-]+)", blob))
    assert hosts <= allowed, hosts - allowed


def test_static_build_ships_every_asset_the_index_page_loads():
    sys_path = str(Path(__file__).resolve().parents[1])
    import sys
    if sys_path not in sys.path:
        sys.path.insert(0, sys_path)
    from deploy.build_static import ASSETS
    shipped = set(ASSETS) | {"config.js"}
    for page in ("index.html", "operator.html"):
        html = (FRONT / page).read_text(encoding="utf-8")
        for name in re.findall(r'(?:src|href)="/static/([^"]+)"', html):
            assert name in shipped, f"{page} loads {name} but the static build does not ship it"


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_every_script_parses():
    for name in ("common.js", "app.js", "stop.js", "data.js", "operator.js", "sw.js"):
        out = subprocess.run([NODE, "--check", str(FRONT / name)], capture_output=True, text=True, timeout=30)
        assert out.returncode == 0, f"{name}: {out.stderr}"


def test_views_and_hash_routes_exist():
    js, html = text("app.js"), text("index.html")
    for v in ("view-home", "view-stop", "view-saved", "view-plan"):
        assert f'id="{v}"' in html
    assert re.search(r"hashchange", js) and "#/plan" in js
    # an old planner link (full query, no hash) still opens the planner
    assert re.search(r"queryFromUrl\(\)\s*\|\|\s*prefillName\(\)", js)


# ---------------------------------------------------------------- finals extras: comfort chips, stretch sheet, pins, reports, population map, offline

def node_sw(expr: str):
    code = f"const c = require({json.dumps(str(FRONT / 'sw.js'))}); console.log(JSON.stringify({expr}));"
    out = subprocess.run([NODE, "-e", code], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def run_sw_scenario(body: str):
    """Run `networkFirst` under node with a fake cache and fetch; `body` is JS that ends by printing a JSON result."""
    pre = """
    const c = require(%s);
    class Cache { constructor(o){ this.m = new Map(); this.failPut = !!(o && o.failPut); this.deleted = 0; }
      async match(k){ return this.m.get(k); }
      async put(k, v){ if (this.failPut) throw new Error("quota"); this.m.set(k, v); }
      async delete(k){ this.deleted++; return this.m.delete(k); }
      async keys(){ return [...this.m.keys()]; } }
    let cache = new Cache();
    globalThis.caches = { open: async () => cache };
    const req = { url: "http://x.test/v1/plan?a=1" };
    const ok = (t) => new Response(t, { status: 200 });
    (async () => { %s })().then((v) => console.log(JSON.stringify(v)));
    """ % (json.dumps(str(FRONT / "sw.js")), body)
    out = subprocess.run([NODE, "-e", pre], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_sw_waits_for_a_slow_answer_when_nothing_is_saved():
    # no saved copy: the 8 s race is off, so a slow success is returned
    r = run_sw_scenario("""
      const slow = (_, o) => new Promise((res, rej) => {
        if (o && o.signal) o.signal.addEventListener("abort", () => rej(new Error("aborted")));
        setTimeout(() => res(ok("late")), 150); });
      globalThis.fetch = slow;
      const res = await c.networkFirst(req, "api");
      return { status: res.status, body: await res.text(), raced: false };
    """)
    assert r["status"] == 200 and r["body"] == "late"


def test_sw_serves_the_saved_copy_when_the_network_fails_and_never_caches_errors():
    r = run_sw_scenario("""
      globalThis.fetch = async () => ok("fresh");
      await c.networkFirst(req, "api");
      globalThis.fetch = async () => { throw new TypeError("offline"); };
      const off = await c.networkFirst(req, "api");
      globalThis.fetch = async () => new Response("boom", { status: 500 });
      const bad = await c.networkFirst(req, "api");
      return { off: await off.text(), hdr: off.headers.get("X-Served-Offline"), bad: bad.status, kept: [...cache.m.keys()].length };
    """)
    assert r == {"off": "fresh", "hdr": "1", "bad": 500, "kept": 1}


def test_sw_without_a_saved_copy_rethrows_the_network_error():
    r = run_sw_scenario("""
      globalThis.fetch = async () => { throw new TypeError("offline"); };
      try { await c.networkFirst(req, "api"); return "no"; } catch (e) { return e.message; }
    """)
    assert r == "offline"


def test_sw_a_failed_save_neither_fails_the_request_nor_drops_the_old_copy():
    r = run_sw_scenario("""
      globalThis.fetch = async () => ok("old");
      await c.networkFirst(req, "api");
      cache.failPut = true;
      globalThis.fetch = async () => ok("new");
      const res = await c.networkFirst(req, "api");
      const kept = await (await cache.match([...cache.m.keys()][0])).text();
      return { status: res.status, body: await res.text(), kept, deleted: cache.deleted };
    """)
    assert r == {"status": 200, "body": "new", "kept": "old", "deleted": 0}


def test_comfort_chips_use_the_four_profiles_and_ask_the_planner():
    js, com, html = text("app.js"), text("common.js"), text("index.html")
    for key in ("seat", "night", "elderly", "ac"):
        assert re.search(rf"\b{key}:\s*\{{\s*label", com), key
    for label in ("Need a seat", "रात में (महिलाएँ)", "Less walking", "Prefer AC"):
        assert label in com, label
    assert 'id="profiles"' in html and 'params.set("profile"' in js
    assert 'role="group"' in html and "aria-pressed" in js
    # the night option promises no safety, and the AC note stays honest about fares
    assert "not a safety rating" in com.lower() and "AC fares are usually higher" in com
    assert not re.search(r"\bsafe(r|ty)?\b", com.replace("not a safety rating", ""), re.I)
    # server Hindi strings are used in Hindi mode
    assert "notes_hi" in js and "profile_note_hi" in js and "how_sure_hi" in text("stop.js") and "notes_hi" in text("stop.js")
    # a server that does not echo the profile is said so, never faked
    assert "profileMissing" in js and "d.profile !== state.profile" in js


def test_comfort_chips_are_48px_taps_with_the_theme_colours():
    rules = css_rules(text("app.css"))
    body = rules[".pchip"]
    assert "min-height: 48px" in body and "var(--maroon)" in body
    assert not re.search(r"--(seats|standing|crowded)\b", body)
    assert not re.search(r"--(seats|standing|crowded)\b", rules[".pchip[aria-pressed=\"true\"]"])


def test_tapping_the_crowding_bar_opens_a_sheet_with_every_stretch():
    js = text("app.js")
    assert "tappableBar" in js and "openStretches" in js and 'h("button", "bar-btn"' in js
    for word in ("stretchRows", "people on board", "rated for"):
        assert word in js or word in text("common.js")
    assert "min-height: 48px" in css_rules(text("app.css"))[".bar-btn"]
    assert "textContent" not in js or "innerHTML" not in js


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_stretch_rows_name_stretches_from_the_plan_and_never_invent_names():
    opt = {"legs": [
        {"mode": "walk", "minutes": 4, "meters": 300},
        {"mode": "bus", "route": "405UP", "from": {"name": "A"}, "to": {"name": "C"},
         "segments": [{"minutes": 3, "level": "standing", "evidence": "firm", "people": [30, 40, 50], "seats": 35, "rated_total": 63},
                      {"minutes": 2, "level": "weird", "evidence": "none", "people": None, "from_name": "B", "to_name": "C"}]}]}
    rows = node_eval(f"c.stretchRows({json.dumps(opt)})")
    assert rows[0] == {"kind": "walk", "minutes": 4, "meters": 300}
    a, b = rows[1], rows[2]
    assert (a["from"], a["to"]) == ("A", None) and a["level"] == "standing" and a["people"] == {"lo": 30, "mid": 40, "hi": 50}
    assert (b["from"], b["to"]) == ("B", "C") and b["level"] == "no_data" and b["people"] is None      # unknown level is no data


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_parallel_hindi_lists_fall_back_to_english_per_item():
    assert node_eval('c.pickParallel(["a","b"], ["x"], "hi")') == ["x", "b"]
    assert node_eval('c.pickParallel(["a","b"], ["x","y"], "en")') == ["a", "b"]
    assert node_eval('c.pickParallel(["a"], null, "hi")') == ["a"]
    assert node_eval('[c.pickStr("e","h","hi"), c.pickStr("e","","hi"), c.pickStr("e","h","en")]') == ["h", "e", "e"]


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_pinned_routes_come_first_and_keep_their_order():
    pins = [{"stop_id": "7", "route": "B"}, {"stop_id": "8", "route": "C"}]
    rows = [{"route": "A"}, {"route": "B"}, {"route": "C"}, {"route": "B2"}]
    got = node_eval(f"c.pinFirst({json.dumps(rows)}, '7', {json.dumps(pins)})")
    assert [r["route"] for r in got["pinned"]] == ["B"] and [r["route"] for r in got["rest"]] == ["A", "C", "B2"]
    assert node_eval(f"[c.isPinned('7','B',{json.dumps(pins)}), c.isPinned('7','C',{json.dumps(pins)})]") == [True, False]


def test_pin_button_and_saved_pins():
    js, css, saved = text("stop.js"), text("stop.css"), text("app.js")
    assert "pin-btn" in js and "UI.togglePin" in js and 'groupBlock("pinned"' in js
    assert re.search(r"\.pin-btn\s*\{[^}]*width:\s*48px[^}]*height:\s*48px", css, re.S)
    assert "pins.v1" in text("common.js") and "readPins" in saved


def test_report_buttons_are_three_chips_apart_from_the_model():
    js, css = text("stop.js"), text("stop.css")
    assert "Rider reports (not in the model)" in js and "सवारियों की रिपोर्ट (मॉडल में शामिल नहीं)" in js
    assert '"/v1/reports"' in js and "/v1/reports/summary" in js and 'method: "POST"' in js
    assert "REPORT_ORDER" in js and "replay" in js.lower()
    rules = css_rules(css)
    for sel in (".rr", ".rr-btn"):
        assert not re.search(r"--(seats|standing|crowded|nodata)\b", rules[sel]), sel      # never dressed as a model level
    assert "min-height: 56px" in rules[".rr-btn"]
    levels = json.loads(subprocess.run([NODE, "-e", f"console.log(JSON.stringify(Object.keys(require({json.dumps(str(FRONT / 'common.js'))}).REPORT_LEVELS)))"],
                                      capture_output=True, text=True).stdout) if NODE else ["seats", "standing", "packed"]
    assert levels == ["seats", "standing", "packed"]


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_report_summary_line():
    s = {"count": 3, "by_level": {"seats": 0, "standing": 1, "packed": 2}, "last_at": "2026-12-10T08:15:00+05:30"}
    assert node_eval(f"c.reportSummaryText({json.dumps(s)}, 'en', 'Asia/Kolkata')") == "3 reports today: 1 standing, 2 packed · last at 08:15"
    assert "आज 3 रिपोर्ट" in node_eval(f"c.reportSummaryText({json.dumps(s)}, 'hi', 'Asia/Kolkata')")
    assert node_eval("c.reportSummaryText({count: 0}, 'en')") == "No reports yet today."
    assert node_eval("c.reportSummaryText(null, 'en')") == "No reports yet today."


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_quantile_classes_for_the_population_map():
    assert node_eval("c.quantileBreaks([1,2,3,4,5,6,7,8], 4)") == [2.75, 4.5, 6.25]
    assert node_eval("c.quantileBreaks([5,5,5,5], 4)") == [5]                      # ties collapse, never empty classes
    assert node_eval("c.quantileBreaks([], 4)") == [] and node_eval("c.quantileBreaks([null, NaN], 4)") == []
    cuts = [2.75, 4.5, 6.25]
    assert node_eval(f"[1, 2.75, 5, 9, null, undefined].map((v) => c.binOf(v, {json.dumps(cuts)}))") == [0, 1, 2, 3, None, None]


def test_population_map_card_credit_legend_and_leaflet_pin():
    html, js, css = (FRONT / "operator.html").read_text(encoding="utf-8"), (FRONT / "operator.js").read_text(encoding="utf-8"), (FRONT / "operator.css").read_text(encoding="utf-8")
    assert "Population: WorldPop (CC BY 4.0)" in html and 'id="pop-map"' in html and 'id="pop-legend"' in html
    assert "/static/common.js" in html                                    # quantileBreaks / binOf
    assert "/v1/findings/cells" in js and "quantileBreaks(vals, 4)" in js
    for word in ("Fewest residents per bus", "Most residents per bus", "Grey: not ranked"):
        assert word in js                                                    # colours always come with words
    assert 'status !== "ranked"' in js                                       # only ranked cells are coloured
    assert "leaflet@1.9.4/dist/leaflet.js" in js and not re.search(r"leaflet@(?!1\.9\.4)", js + html + css)
    assert "innerHTML" not in js
    assert "pop-map" in css


def test_service_worker_is_network_first_and_never_keeps_positions_or_reports():
    sw = text_of("sw.js")
    assert "X-Served-Offline" in sw and "X-Saved-At" in sw and "event.respondWith(networkFirst" in sw
    assert 'req.method !== "GET"' in sw                                       # POSTs (reports) are never touched
    assert "nosw" in text("common.js")                                        # the kill switch
    assert "serviceWorker.register(\"/sw.js\"" in text("common.js")
    assert "Offline — showing saved results" in text("common.js") and "ऑफ़लाइन" in text("common.js")
    assert 'id="offline-banner"' in text("index.html") and 'id="offline-banner"' in (FRONT / "operator.html").read_text(encoding="utf-8")
    assert not re.search(r"https?://", re.sub(r'"use strict";|/\*.*?\*/', "", sw, flags=re.S))      # no host of its own


def text_of(name: str) -> str:
    return (FRONT / name).read_text(encoding="utf-8")


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_service_worker_classifies_what_it_may_keep():
    got = node_sw('["/", "/operator", "/static/app.js", "/v1/plan", "/v1/stops/2651/next", "/v1/stops/search", "/v1/stops/near", '
                  '"/v1/reports", "/v1/reports/summary", "/v1/findings/cells", "/v1/other"].map(c.classify)')
    assert got == ["shell", "shell", "shell", "api", "api", "api", None, None, None, "api", None]
    key = node_sw('[c.cacheKey(new URL("http://h/?from=A#/plan"), "shell"), c.cacheKey(new URL("http://h/v1/plan?from=A"), "api")]')
    assert key == ["http://h/", "http://h/v1/plan?from=A"]


def test_service_worker_is_served_from_the_root_with_a_root_scope(client):
    r = client.get("/sw.js")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/javascript")
    assert r.headers["service-worker-allowed"] == "/" and r.headers["cache-control"] == "no-cache"
    assert "networkFirst" in r.text


def test_static_demo_has_no_comfort_chips_or_service_worker():
    assert "CD.static || !state.q" in text("app.js")                         # chips hidden in the static demo
    assert "window.CROWD_STATIC" in text("common.js")                        # the demo never registers a worker


def test_stop_screen_credits_openstreetmap_where_nearby_places_show():
    """'Nearby: ...' on a stop row comes from OpenStreetMap: the screen carries the ODbL credit and the 'not the reason' line."""
    js = text("stop.js")
    assert "OpenStreetMap contributors (ODbL)" in js and "not the reason for the crowd" in js
    assert "OpenStreetMap योगदानकर्ता (ODbL)" in js
    assert re.search(r"osmCredit\.hidden\s*=\s*!all\.some\(\(r\) => r\.why \|\| r\.why_hi\)", js)
