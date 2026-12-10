"""Hindi versions of the server's own sentences (plan notes, At-my-stop notes and 'how sure' lines).

The English text stays the source of truth; every dynamic part (stop names, times, counts) is carried over as is.
`note_hi` returns the English sentence unchanged when it has no template, so a new English note can never make
the answer wrong or empty, and the tests fail until it is translated. Place and stop names stay as the data
has them.
"""
from __future__ import annotations

import re

_PATTERNS: list[tuple[re.Pattern, str]] = []


def _p(pattern: str, hindi: str) -> None:
    _PATTERNS.append((re.compile(pattern, re.S), hindi))


# ---- plan notes (src/routing/planner.py)
_p(r"Several places are called '(?P<a>.*)'; using the one with most bus routes\.",
   "'{a}' नाम की कई जगहें हैं; सबसे ज़्यादा बस रूट वाली जगह चुनी गई है।")
_p(r"Using '(?P<a>.*)' for '(?P<b>.*)'\.", "'{b}' के लिए '{a}' चुना गया है।")
_p(r"These places are within walking distance; no bus needed\.", "ये जगहें पैदल दूरी पर हैं; बस की ज़रूरत नहीं है।")
_p(r"No scheduled service at (?P<t>\S+) near (?P<n>.*?)\. Buses near (?P=n) run about (?P<a>\S+) to (?P<b>\S+)\.",
   "{n} के पास {t} पर कोई निर्धारित बस सेवा नहीं है। {n} के पास बसें लगभग {a} से {b} तक चलती हैं।")
_p(r"No scheduled service at (?P<t>\S+) near (?P<n>.*)\.", "{n} के पास {t} पर कोई निर्धारित बस सेवा नहीं है।")
_p(r"No bus journey with up to (?P<k>\d+) buses was found at (?P<t>\S+); try another time\.",
   "{t} पर {k} बसों तक की कोई यात्रा नहीं मिली; कोई और समय आज़माएँ।")
_p(r"No live frequency data for route (?P<r>.+) at (?P<h>\d\d):00; the wait is estimated from the timetable\.",
   "रूट {r} के लिए {h}:00 बजे का लाइव आवृत्ति डेटा नहीं है; इंतज़ार का समय समय-सारणी से अनुमानित है।")
_p(r"Waits are estimated from the timetable; live frequency data is not loaded\.",
   "इंतज़ार का समय समय-सारणी से अनुमानित है; लाइव आवृत्ति डेटा लोड नहीं है।")

# ---- At my stop notes (src/live/service.py)
_p(r"Replay: real buses recorded on (?P<d>\S+), at the same time of day\. They are not running now\.",
   "रीप्ले: {d} को रिकॉर्ड हुई असली बसें, दिन के उसी समय की। ये अभी नहीं चल रही हैं।")
_p(r"The live feed is not available right now; these are timetable times only\.",
   "लाइव फ़ीड अभी उपलब्ध नहीं है; ये सिर्फ़ समय-सारणी के समय हैं।")
_p(r"Live positions are about (?P<n>\d+) min old\.", "लाइव लोकेशन लगभग {n} मिनट पुरानी हैं।")
_p(r"Showing the timetable for (?P<t>\S+); live buses are shown only for the time now\.",
   "{t} की समय-सारणी दिखाई जा रही है; लाइव बसें सिर्फ़ अभी के समय के लिए दिखती हैं।")
_p(r"Fewer buses report live at night, and many scheduled night trips do not run; timetable rows are marked as such\.",
   "रात में कम बसें लाइव दिखती हैं और कई निर्धारित रात की फेरियाँ चलती नहीं हैं; समय-सारणी वाली पंक्तियों पर यह लिखा होता है।")
_p(r"A live position shows where a bus is, not how full it is\. The crowd level is what is usual on this ride at "
   r"this hour\.",
   "लाइव लोकेशन बताती है कि बस कहाँ है, यह नहीं कि कितनी भरी है। भीड़ का स्तर इस सफ़र का, इस घंटे का आम स्तर है।")
_p(r"Live positions: Delhi Open Transit Data\.", "लाइव लोकेशन: दिल्ली ओपन ट्रांज़िट डेटा।")
_p(r"Recorded positions: Delhi Open Transit Data\.", "रिकॉर्ड की गई लोकेशन: दिल्ली ओपन ट्रांज़िट डेटा।")
_p(r"Timetable rows are scheduled times; in October only about (?P<n>\d+) in 10 scheduled weekday trips were seen "
   r"running\.",
   "समय-सारणी वाली पंक्तियाँ निर्धारित समय हैं; अक्टूबर में हफ़्ते के दिनों की निर्धारित फेरियों में से "
   "10 में लगभग {n} ही चलती दिखीं।")
_p(r"Timetable rows are scheduled times; in October many scheduled trips were not seen running\.",
   "समय-सारणी वाली पंक्तियाँ निर्धारित समय हैं; अक्टूबर में कई निर्धारित फेरियाँ चलती नहीं दिखीं।")
_p(r"Buses waiting at the first stop or not moving are not shown with minutes\.",
   "पहले स्टॉप पर खड़ी या रुकी हुई बसें मिनटों के साथ नहीं दिखाई जातीं।")
_p(r"No buses found for this stop at this time\.", "इस स्टॉप पर इस समय कोई बस नहीं मिली।")
_p(r"No bus route matches at this stop\.", "इस स्टॉप पर कोई बस रूट मेल नहीं खाता।")

# ---- comfort-option notes (planner profile_note)
_p(r"We cannot promise a seat\. Picked for the least time crowded or standing \(upper estimate\)\.",
   "सीट की गारंटी नहीं दी जा सकती। सबसे कम भीड़ या खड़े रहने का समय (ऊपरी अनुमान) देखकर चुना गया।")
_p(r"We cannot promise a seat\. The fastest option is also the one with the least crowded or standing time "
   r"\(upper estimate\)\.",
   "सीट की गारंटी नहीं दी जा सकती। सबसे तेज़ विकल्प में ही भीड़ या खड़े रहने का समय सबसे कम है (ऊपरी अनुमान)।")
_p(r"Picked for fewer crowded stretches, shorter walks and busier stops\. This is not a safety rating\.",
   "कम भीड़ वाले हिस्से, कम पैदल चलना और ज़्यादा बसों वाले स्टॉप देखकर चुना गया। यह सुरक्षा की रेटिंग नहीं है।")
_p(r"The fastest option is also the best match for fewer crowded stretches, shorter walks and busier stops\. "
   r"This is not a safety rating\.",
   "सबसे तेज़ विकल्प ही कम भीड़ वाले हिस्से, कम पैदल चलना और ज़्यादा बसों वाले स्टॉप के लिए सबसे अच्छा है। "
   "यह सुरक्षा की रेटिंग नहीं है।")
_p(r"Picked for less walking and fewer changes, then less crowding\.",
   "कम पैदल चलना और कम बदलाव देखकर चुना गया, फिर कम भीड़।")
_p(r"The fastest option is also the best match for less walking and fewer changes\.",
   "सबसे तेज़ विकल्प ही कम पैदल चलने और कम बदलाव के लिए सबसे अच्छा है।")
_p(r"Picked for more AC buses: about (?P<n>\d+)% of the buses on these routes are AC\. You may still get a non-AC "
   r"bus\. AC fares are usually higher\.",
   "ज़्यादा AC बसों के लिए चुना गया: इन रूटों की लगभग {n}% बसें AC हैं। फिर भी नॉन-AC बस मिल सकती है। "
   "AC का किराया आमतौर पर ज़्यादा होता है।")
_p(r"The fastest option already has the most AC buses we found: about (?P<n>\d+)% of the buses on these routes "
   r"are AC\. AC fares are usually higher\.",
   "सबसे तेज़ विकल्प में ही सबसे ज़्यादा AC बसें हैं: इन रूटों की लगभग {n}% बसें AC हैं। "
   "AC का किराया आमतौर पर ज़्यादा होता है।")
_p(r"No route with AC buses was found for this journey\. AC fares are usually higher\.",
   "इस यात्रा के लिए AC बसों वाला कोई रूट नहीं मिला। AC का किराया आमतौर पर ज़्यादा होता है।")
_p(r"No other route fit this choice, so this is the only option shown\.",
   "इस पसंद के लिए कोई और रूट ठीक नहीं बैठा, इसलिए यही एकमात्र विकल्प दिखाया गया है।")


def note_hi(en: str) -> str:
    """The Hindi sentence for an English server note (the English text itself when there is no template)."""
    for rx, hindi in _PATTERNS:
        m = rx.fullmatch(en)
        if m:
            return hindi.format(**m.groupdict())
    return en


def notes_hi(notes: list[str]) -> list[str]:
    """Parallel list: the same length and order as `notes`."""
    return [note_hi(n) for n in notes]


def has_template(en: str) -> bool:
    return any(rx.fullmatch(en) for rx, _h in _PATTERNS)


def how_sure_hi(level: str, evidence: str, stretch: dict | None, live: bool) -> str:
    """Hindi twin of src/live/service._how_sure (same branches)."""
    if level == "no_data" or evidence == "none":
        text = "इस घंटे इस सफ़र का टिकटों में कोई भरोसेमंद रिकॉर्ड नहीं है।"
    elif evidence == "firm":
        text = "इस घंटे इस सफ़र पर टिकटों में अक्सर यही दिखा है।"
    elif level == "seats":
        text = "अंदाज़ा: टिकटों में भीड़ नहीं दिखी, पर टिकट कम या मिले-जुले हैं, इसलिए पक्का नहीं कह सकते।"
    else:
        text = "अंदाज़ा: इसके पीछे के टिकट कम या मिले-जुले हैं, इसलिए पक्का नहीं कह सकते।"
    if level in ("standing", "crowded") and stretch:
        text += f" सबसे ज़्यादा भीड़ {stretch['from']} से {stretch['to']} तक।"
    if live and level != "no_data":
        text += " यह इस सफ़र की आम भीड़ है, इसी बस की नहीं।"
    return text
