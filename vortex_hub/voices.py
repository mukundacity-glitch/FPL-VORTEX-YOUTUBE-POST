"""Private outside calls (Buy / Sell / Hold / Avoid). Nothing here reaches the video."""
import csv
import html
import json
import re
import unicodedata
from collections import Counter
from datetime import datetime
from email.utils import parsedate_to_datetime
from time import sleep
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET

YT = "https://www.googleapis.com/youtube/v3/"
# Order matters: a negated phrase must claim its words before the plain action does.
ACTIONS = ("avoid", "hold", "sell", "buy")
PATTERNS = {
    "avoid": r"\b(avoid|don'?t buy|do not buy|not a buy|not worth buying|steer clear)\b",
    "hold": r"\b(hold|keep|keeping|don'?t sell|do not sell|not a sell)\b",
    "sell": r"\b(sell|selling|ship out|get rid of|transfer(?:ring)? out)\b",
    "buy": r"\b(buy|buying|bring(?:ing)? in|transfer(?:ring)? in)\b",
}
LETTERS = str.maketrans({"ß": "ss", "ø": "o", "Ø": "O", "đ": "d", "ł": "l", "æ": "ae"})


def fetch(url, raw=False):
    request = Request(url, headers={"User-Agent": "Mozilla/5.0 FPL-Vortex", "Accept": "*/*"})
    with urlopen(request, timeout=30) as response:
        body = response.read(30_000_000)
    return body if raw else json.loads(body)


def plain(text):
    text = unicodedata.normalize("NFKD", html.unescape(str(text or "")).translate(LETTERS))
    return "".join(c for c in text if not unicodedata.combining(c)).lower().replace("\u2019", "'")


def name_index(players):
    """Only names that point to exactly one player."""
    seen = Counter(plain(p["web_name"]) for p in players)
    return {plain(p["web_name"]): p["id"] for p in players
            if seen[plain(p["web_name"])] == 1 and len(p["web_name"]) >= 4}


def read_calls(text, names):
    """Each name takes the nearest action before it in the sentence, else the first after it."""
    calls = {}
    if not names:
        return calls
    finder = re.compile(r"(?<!\w)(" + "|".join(map(re.escape, sorted(names, key=len, reverse=True))) + r")(?!\w)")
    for sentence in re.split(r"[.!?;|\n]+", plain(re.sub(r"<[^>]*>", " ", str(text or "")))):
        taken, marks = [], []
        for action in ACTIONS:
            for m in re.finditer(PATTERNS[action], sentence):
                if not any(a < m.end() and m.start() < b for a, b in taken):
                    taken.append(m.span())
                    marks.append((m.start(), action))
        if not marks:
            continue
        marks.sort()
        for m in finder.finditer(sentence):
            before = [a for at, a in marks if at < m.start()]
            calls[names[m[1]]] = before[-1] if before else marks[0][1]
    return calls


def _fresh(title, published, gw, since):
    return published >= since and re.search(rf"\b(gw\s?{gw}|gameweek\s?{gw})\b", plain(title)) is not None


def _when(text):
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return parsedate_to_datetime(text)


def youtube(queries, key, gw, since, get=fetch):
    ids = []
    for query in queries:
        found = get(YT + "search?" + urlencode(dict(
            part="id", type="video", maxResults=50, order="relevance", q=query.format(gw=gw),
            publishedAfter=since.strftime("%Y-%m-%dT%H:%M:%SZ"), key=key)))
        ids += [i["id"]["videoId"] for i in found.get("items", [])]
    ids = list(dict.fromkeys(ids))
    for start in range(0, len(ids), 50):
        page = get(YT + "videos?" + urlencode(dict(part="snippet", id=",".join(ids[start:start + 50]), key=key)))
        for item in page.get("items", []):
            s = item["snippet"]
            if _fresh(s["title"], _when(s["publishedAt"]), gw, since):
                yield "yt:" + s["channelId"], s["title"] + "\n" + s.get("description", "")


def feeds(urls, gw, since, get=fetch):
    for url in urls:
        try:
            root = ET.fromstring(get(url, raw=True))
        except Exception as error:
            print("Feed skipped:", url, type(error).__name__)
            continue
        for item in root.iter("item"):
            title, date = item.findtext("title", ""), item.findtext("pubDate", "")
            if date and _fresh(title, _when(date), gw, since):
                body = " ".join((e.text or "") for e in item
                                if e.tag.endswith(("description", "encoded", "summary")))
                yield "feed:" + url, title + "\n" + body


def manual(path, names):
    """CSV columns: voice,player,action. For calls you read yourself (X, CrowdFPL, podcasts)."""
    with open(path, newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            pid = names.get(plain(row.get("player")).strip())
            action = (row.get("action") or "").strip().lower()
            voice = (row.get("voice") or "").strip()
            if pid and voice and action in ACTIONS:
                yield "manual:" + voice, pid, action
            else:
                print("Manual row skipped:", row)


def opinions(config, players, gw, since, *, youtube_key="", manual_csv="", get=fetch):
    """Real outside opinions only, one set of calls per voice. Never topped up."""
    names, voices = name_index(players), {}
    for voice, pid, action in (manual(manual_csv, names) if manual_csv else ()):
        voices.setdefault(voice, {})[pid] = action
    texts = list(feeds(config["feeds"], gw, since, get=get))
    if youtube_key:
        try:
            texts += list(youtube(config["youtube_queries"], youtube_key, gw, since, get=get))
        except Exception as error:  # never print the request URL: it holds the key
            print("YouTube skipped:", type(error).__name__)
    for voice, text in texts:
        calls = read_calls(text, names)
        if calls:
            voices.setdefault(voice, {}).update(calls)
    return dict(list(voices.items())[:config["opinion_target"]])


def top_managers(count, gw, fpl, get=fetch, pause=0.25):
    """Moves and squads of the leading overall managers in the latest locked Gameweek."""
    entries, page = [], 1
    while len(entries) < count:
        rows = get(f"{fpl}leagues-classic/314/standings/?page_standings={page}")["standings"]["results"]
        if not rows:
            break
        entries += [r["entry"] for r in rows]
        page += 1
    managers = {}
    for entry in entries[:count]:
        sleep(pause)
        try:
            squad = get(f"{fpl}entry/{entry}/event/{gw}/picks/")
            if squad.get("active_chip") == "freehit":
                continue
            calls = {p["element"]: "hold" for p in squad["picks"]}
            sleep(pause)
            for t in get(f"{fpl}entry/{entry}/transfers/"):
                if t["event"] == gw:
                    calls[t["element_out"]] = "sell"
                    if t["element_in"] in calls:
                        calls[t["element_in"]] = "buy"
        except (OSError, ValueError, KeyError) as error:
            print("Manager skipped:", type(error).__name__)
            continue
        managers[f"mgr:{entry}"] = calls
    return managers
