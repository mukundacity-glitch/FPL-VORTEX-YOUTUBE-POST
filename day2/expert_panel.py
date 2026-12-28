"""Editorial research intake: third-party public opinions, never statistical inputs."""
from datetime import datetime, timezone
import re
from collections import defaultdict

SOURCE = "https://crowdfpl.com/experts/"
SECTIONS = ("BUY", "SELL", "HOLD")
TIERS = (100, 80, 70, 60, 50, 40, 30)
MAX_AGE = 28800
SUPPORT_PATTERN = r"(?<!\d)(\d+) experts?, (\d+) firm, (\d+) conditional(?!\w)"


def tier(count):
    return next((v for v in TIERS if count >= v), None)


def collect():
    """Read the public transfer-only view; no login, CAPTCHA bypass, or paid API."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            response=page.goto(SOURCE, wait_until="domcontentloaded", timeout=30000)
            if response is None or response.status>=400:
                raise RuntimeError(f"Expert source unavailable: HTTP {response.status if response else 'unknown'}")
            page.get_by_role("heading", name=re.compile(r"GW\d+ transfer calls")).wait_for(timeout=30000)
            page.get_by_role("button", name="Calls for Transfers & chips").click()
            page.get_by_role("radio", name=re.compile("Transfers only")).click()
            result = {}
            for category in SECTIONS:
                page.get_by_role("tab", name=category.title(), exact=True).click()
                page.get_by_role("button", name="Calls for Transfers only").wait_for()
                rows = page.get_by_role("button", name=re.compile(SUPPORT_PATTERN))
                rows.first.wait_for(timeout=30000)
                show = page.get_by_role("button", name=re.compile(r"Show \d+ more players"))
                if show.count():
                    before = rows.count()
                    show.click()
                    page.wait_for_function(r"""before => [...document.querySelectorAll('main button')].filter(b=>
                      /\d+ experts?, \d+ firm, \d+ conditional/.test(b.innerText.replace(/\s+/g,' ')) ||
                      [...b.querySelectorAll('[aria-label]')].some(n=>/\d+ firm, \d+ conditional/.test(n.getAttribute('aria-label')))
                    ).length > before""", arg=before, timeout=30000)
                result[category] = page.evaluate("""() => ({
                  heading: document.querySelector('main h1')?.innerText,
                  time: document.querySelector('main time')?.getAttribute('datetime'),
                  count: [...document.querySelectorAll('main a')].find(x=>x.innerText.includes('Calls from'))?.innerText,
                  rows: [...document.querySelectorAll('main button')].map(b=>({
                    text:b.innerText,
                    labels:[...b.querySelectorAll('[aria-label]')].map(x=>x.getAttribute('aria-label'))
                  })).filter(r=>r.labels.some(x=>/\\d+ firm, \\d+ conditional/.test(x)) ||
                    /\\d+ experts?, \\d+ firm, \\d+ conditional/.test(r.text.replace(/\\s+/g,' ')))
                })""")
            return result
        finally:
            browser.close()


def parse_panel(panel, boot, gw, *, now=None):
    now = now or datetime.now(timezone.utc)
    if set(panel) != set(SECTIONS):
        raise ValueError("Expert panel missing a decision section")
    teams = {x["id"]: x["short_name"] for x in boot["teams"]}
    pos = {x["id"]: x["singular_name_short"] for x in boot["element_types"]}
    identities = defaultdict(list)
    for p in boot["elements"]:
        identities[(p["web_name"].casefold(), teams[p["team"]], pos[p["element_type"]])].append(p["id"])
    counts, dates, by_player, unknown = set(), set(), defaultdict(dict), []
    for category in SECTIONS:
        section = panel[category]
        if section["heading"] != f"GW{gw} transfer calls":
            raise ValueError("Expert panel belongs to a different Gameweek")
        n = int(re.fullmatch(r"Calls from (\d+) experts", section["count"])[1])
        updated = datetime.fromisoformat(section["time"].replace("Z", "+00:00"))
        if not 0 <= (now-updated).total_seconds() <= MAX_AGE:
            raise ValueError("Expert opinion panel stale or future-dated")
        counts.add(n); dates.add(updated.isoformat())
        for raw in section["rows"]:
            text = raw["text"].splitlines()
            key = next((re.fullmatch(r"([A-Z]{3}) · ([A-Z]{3}) · £[\d.]+m", r) for r in text if " · " in r), None)
            support = {m.groups() for label in raw["labels"]
                       if (m := re.fullmatch(SUPPORT_PATTERN, label))}
            support.update(m.groups() for m in re.finditer(SUPPORT_PATTERN, ' '.join(raw['text'].split())))
            if not key or len(support) != 1:
                raise ValueError("Changed expert row schema")
            total, firm, conditional = map(int, support.pop())
            if total != firm + conditional or not 1 <= total <= n:
                raise ValueError("Invalid aggregate expert counts")
            ids = identities.get((text[0].casefold(), key[1], key[2]), [])
            if len(ids) != 1:
                unknown.append((category, text[0], key[1]))
                continue
            pid = ids[0]
            if category in by_player[pid]:
                raise ValueError("Duplicate expert aggregate row")
            by_player[pid][category] = {"support":total, "firm":firm, "conditional":conditional}
    if len(counts) != 1 or len(dates) != 1:
        raise ValueError("Expert panel changed while collecting; rerun from a consistent snapshot")
    n = counts.pop()
    if tier(n) is None:
        raise ValueError("Under 30 current reported experts; no release")
    return {"source":SOURCE, "source_kind":"public aggregate, not an independently reviewed individual-call roster",
            "reported_experts":n, "fallback_tier":tier(n), "updated_at":dates.pop(),
            "gameweek":gw, "context":"transfers only", "players":dict(by_player), "unmatched":unknown}


def shortlist(evidence):
    """Maximise actual support across 30 exclusive section slots, never invent a call."""
    import numpy as np
    from scipy.optimize import linear_sum_assignment
    rows = sorted(evidence["players"])
    if len(rows) < 30:
        raise ValueError("Fewer than 30 eligible distinct players")
    slots = [s for s in SECTIONS for _ in range(10)]
    cost = np.full((30, len(rows)), 1_000_000, dtype=np.int64)
    for i, section in enumerate(slots):
        for j, player in enumerate(rows):
            calls = evidence["players"][player]
            if section in calls:
                call = calls[section]
                # Count plus firmness. Penalize choosing a weaker contradictory section.
                rival = max((v["support"] for k,v in calls.items() if k!=section),default=0)
                cost[i,j] = -1000*call["support"]-10*call["firm"]+1400*max(0,rival-call["support"])
    a,b = linear_sum_assignment(cost)
    if len(a)!=30 or any(cost[i,j]>=1_000_000 for i,j in zip(a,b)):
        raise ValueError("Cannot assign 10 actual candidates per section")
    result = {s:[] for s in SECTIONS}
    for i,j in zip(a,b):
        pid=rows[j]; s=slots[i]; result[s].append((pid,evidence["players"][pid][s]))
    return [(pid,s) for s in SECTIONS for pid,_ in sorted(result[s], key=lambda r:(-r[1]["support"],-r[1]["firm"],r[0]))]
