"""Independent, no-key fixture listings; no betting-market calls.

ESPN scoreboard supplies dated events beyond the odds listing horizon. The FA
official fixture tables take precedence for domestic FA Cup ties. Neither
provider's empty result is evidence that a club has no other matches.
"""
from datetime import datetime, timedelta
from html.parser import HTMLParser
import re
from urllib.parse import urlencode
from zoneinfo import ZoneInfo
from .schedule import instant, _club_key, _club_lookup

ESPN = "https://site.api.espn.com/apis/site/v2/sports/soccer"
FA = "https://www.thefa.com/competitions/thefacup/fixtures"
LEAGUES = {
    "eng.fa": ("FA_CUP", "FAC"),
    "eng.league_cup": ("LEAGUE_CUP", "EFL"),
    "uefa.champions": ("EUROPE", "UCL"),
    "uefa.europa": ("EUROPE", "UEL"),
    "uefa.europa.conf": ("EUROPE", "UEC"),
    "eng.charity": ("COMMUNITY_SHIELD", "FCS"),
    "fifa.cwc": ("CLUB_WORLD_CUP", "CWC"),
}
# Opponent names are not fuzzy matched. Exact aliases cover provider variants.
def entries(teams, kind, code, eid, home, away, when, url, provider, observed, neutral=False):
    clubs = _club_lookup(teams)
    hc, ac = clubs.get(_club_key(home)), clubs.get(_club_key(away))
    if hc and hc == ac:
        raise ValueError("Cup match resolves to the same club twice")
    for club, opponent, other, venue in ((hc,away,ac,"H"),(ac,home,hc,"A")):
        if club:
            row = dict(id=f"{provider}:{code}:{eid}:{club}", type=kind,
                       competition_code=code, team_codes=[club], start_utc=when.isoformat(),
                       opponent=opponent, venue="N" if neutral else venue,
                       source=url, source_provider=provider, retrieved_at_utc=observed)
            if other:
                row["opponent_code"] = other
            yield row

def validate_scoreboard(data, slug):
    if not isinstance(data, dict) or not isinstance(data.get("events"), list):
        raise ValueError("Invalid scoreboard")
    leagues = data.get("leagues") or []
    names={"eng.fa":{"english fa cup","fa cup"},
           "eng.league_cup":{"english carabao cup","english league cup","carabao cup"},
           "uefa.champions":{"uefa champions league"},
           "uefa.europa":{"uefa europa league"},
           "uefa.europa.conf":{"uefa conference league","uefa europa conference league"},
           "eng.charity":{"english community shield","fa community shield"},
           "fifa.cwc":{"fifa club world cup"}}
    accepted={slug}|names.get(slug,set())
    if leagues and not any(str(l.get(k,"")).casefold().replace("-"," ") in accepted for l in leagues for k in ("slug","name","abbreviation")):
        raise ValueError("Wrong scoreboard competition")
    if len(data["events"]) >= 100:
        raise ValueError("Scoreboard response may be truncated")
    ids = set()
    for event in data["events"]:
        if not event.get("id") or event["id"] in ids or len(event.get("competitions", [])) != 1:
            raise ValueError("Invalid scoreboard event identity")
        ids.add(event["id"])
        c = event["competitions"][0]
        if c.get("date"):
            instant(c["date"])

def espn_events(client, teams, now, *, days=63):
    rows, status = [], {}
    for slug, (kind, code) in LEAGUES.items():
        good, failed, count = 0, 0, 0
        # Three-week windows avoid API result limits and cover the six-match horizon.
        for offset in range(0,days,21):
            first = now.date()+timedelta(days=offset)
            last = now.date()+timedelta(days=min(days-1,offset+20))
            dates=f"{first:%Y%m%d}-{last:%Y%m%d}"
            url=f"{ESPN}/{slug}/scoreboard"
            try:
                feed=client.feed(f"schedule_espn_{slug}_{dates}",url,"schedule",
                    lambda d:validate_scoreboard(d,slug),
                    params={"dates":dates,"limit":100},allow_stale=False,force_refresh=True)
                if feed.stale:
                    raise ValueError("Stale scoreboard")
                chunk=[]
                for e in feed.data["events"]:
                    c=e["competitions"][0]
                    state=c.get("status",{}).get("type",{})
                    if state.get("completed") or state.get("state") not in (None,"pre"):
                        continue
                    if state.get("name") in ("STATUS_POSTPONED","STATUS_CANCELED","STATUS_CANCELLED","STATUS_SUSPENDED"):
                        continue
                    if c.get("timeValid") is False or c.get("date") is None:
                        continue
                    when=instant(c["date"])
                    if when<=now or not first<=when.date()<=last:
                        continue
                    sides={x["homeAway"]:x["team"]["displayName"] for x in c["competitors"]}
                    if set(sides)!={"home","away"} or len(c["competitors"])!=2:
                        raise ValueError("Ambiguous scoreboard club identity")
                    chunk.extend(entries(teams,kind,code,e["id"],sides["home"],sides["away"],
                                 when,url+"?"+urlencode({"dates":dates,"limit":100}),"ESPN",feed.as_of_utc,
                                 neutral=c.get("neutralSite") is True))
                rows.extend(chunk); count+=len(chunk);good+=1
            except (RuntimeError, ValueError, KeyError, TypeError, AttributeError):
                failed+=1
                # A failed first window must not hide future rounds.
                continue
        status[code]=f"{count} club entries; {good} windows read, {failed} failed"
    return rows,status

class FixtureTable(HTMLParser):
    """Extract actual table cells only; never infer times from prose."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows=[];self.row=None;self.cell=None
    def handle_starttag(self, tag, attrs):
        if tag=="tr":
            self.row=[]
        elif tag in ("td","th") and self.row is not None:
            self.cell=[]
    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)
    def handle_endtag(self, tag):
        if tag in ("td","th") and self.cell is not None:
            self.row.append(" ".join("".join(self.cell).split()));self.cell=None
        elif tag=="tr" and self.row is not None:
            self.rows.append(self.row);self.row=None

DATE = re.compile(r"\b(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\s+(\d{1,2}\s+[A-Za-z]+\s+\d{4})\b")
def parse_fa(raw, teams, now, url, observed):
    parser=FixtureTable();parser.feed(raw.decode("utf-8-sig"))
    day=None;rows=[];matches=0
    for cells in parser.rows:
        joined=" ".join(cells)
        m=DATE.search(joined)
        if m:
            day=datetime.strptime(m.group(1),"%d %B %Y").date()
            continue
        if len(cells)<5 or cells[3].upper()!="VS":
            continue
        if day is None or not re.fullmatch(r"\d{1,2}:\d{2}",cells[0]) or not cells[1].isdigit():
            continue
        when=datetime.combine(day,datetime.strptime(cells[0],"%H:%M").time(),
                              tzinfo=ZoneInfo("Europe/London"))
        matches+=1
        if when>now:
            eid=f"{day.isoformat()}:{cells[1]}"
            rows.extend(entries(teams,"FA_CUP","FAC",eid,cells[2],cells[4],when,url,
                                "The FA",observed))
    if not matches:
        raise ValueError("No recognised official FA fixture rows")
    return rows

def fa_events(client,teams,now):
    rows=[];good=0
    for url in (FA,"https://www.thefa.com/Competitions/Fixtures/Fixtures?competitionId=1&page=2"):
        try:
            raw=client.request(url,binary=True)
            rows.extend(parse_fa(raw,teams,now,url,datetime.now(now.tzinfo).isoformat()))
            good+=1
        except (RuntimeError,ValueError,UnicodeError,KeyError,TypeError,AttributeError):
            continue
    return rows,f"{len(rows)} club entries; {good}/2 official FA pages read"

def merge_listings(*sources):
    """Priority ordered; reconcile the same tie from multiple providers."""
    result=[]
    def opponent_key(e):
        if e.get("opponent_code"):
            return e["opponent_code"].casefold()
        value=_club_key(str(e.get("opponent") or ""))
        return re.sub(r"(?:afc|fc)$","",value)
    for source in sources:
        for e in source:
            duplicate=any(x["competition_code"]==e["competition_code"]
                         and x["team_codes"]==e["team_codes"]
                         and opponent_key(x)==opponent_key(e)
                         and abs((instant(x["start_utc"])-instant(e["start_utc"])).total_seconds())<=72*3600
                         for x in result)
            if not duplicate and not any(x["id"]==e["id"] for x in result):
                result.append(e)
    return result
