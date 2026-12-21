"""Native 4K visual proof from settled MY-FPL-DATA observations. No publisher."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
import subprocess
import tempfile

from PIL import Image, ImageDraw, ImageFont

from day2.data import MAX_AGE, get

WIDTH, HEIGHT, FPS = 3840, 2160, 30


def load_verified(root):
    manifest = json.loads((root / "data_manifest.json").read_text())
    now = datetime.now(timezone.utc)
    for field in ("generated_at", "source_snapshot_at"):
        made = datetime.fromisoformat(manifest[field].replace("Z", "+00:00"))
        if made.utcoffset() is None or not 0 <= (now-made).total_seconds() <= MAX_AGE:
            raise ValueError(f"Staged {field} is stale, future-dated or missing a timezone")
    if datetime.fromisoformat(manifest["target_deadline"]) <= now:
        raise ValueError("Staged data no longer targets an upcoming deadline")
    if manifest["embedded_forecast_admitted"] is not False:
        raise ValueError("This preview cannot present unapproved forecast values")
    result = {}
    for name in ("bootstrap", "fixtures", "history"):
        raw = (root / f"{name}.json").read_bytes()
        if hashlib.sha256(raw).hexdigest() != manifest["files"][name]:
            raise ValueError(f"Staged {name} does not match the verified manifest")
        result[name] = json.loads(raw)
    return manifest, result


def series(history, player_id, field):
    """Preserve absent players/metrics, real zeroes, and official GW totals."""
    values = []
    for key in sorted(history, key=int):
        row = next((p for p in history[key] if p["id"] == player_id), {})
        value = row.get("stats", {}).get(field)
        if value is None:
            values.append((int(key), None))
        else:
            number = float(value)
            if not math.isfinite(number):
                raise ValueError(f"Non-finite {field} for player {player_id}, GW{key}")
            values.append((int(key), number))
    return values


def recent_appearances(history, fixtures, player_id, field):
    """Select the last five settled appearances without trimming hub history."""
    fixture_by_id = {fixture["id"]: fixture for fixture in fixtures}
    matches = {}
    for key, players in history.items():
        gw = int(key)
        player = next((p for p in players if p["id"] == player_id), None)
        if player is None:
            continue
        appearances = []
        for entry in player.get("explain", []):
            stats = {stat["identifier"]: stat["value"] for stat in entry["stats"]}
            minutes = stats.get("minutes", 0)
            if not minutes:
                continue
            fid = entry["fixture"]
            fixture = fixture_by_id.get(fid)
            if (fixture is None or fixture["event"] != gw or fid in matches
                    or any(prior[0] == fid for prior in appearances)
                    or not (fixture["finished"] or fixture["finished_provisional"])
                    or minutes < 0):
                raise ValueError(f"Invalid historical appearance: player {player_id}, fixture {fid}")
            kickoff = datetime.fromisoformat(fixture["kickoff_time"].replace("Z", "+00:00"))
            if kickoff.utcoffset() is None:
                raise ValueError(f"Missing kickoff timezone for fixture {fid}")
            appearances.append((fid, kickoff, minutes, stats))
        weekly = player["stats"]
        if sum(item[2] for item in appearances) != weekly["minutes"]:
            raise ValueError(f"Historical fixture minutes do not reconcile for player {player_id}, GW{gw}")
        for fid, kickoff, _, stats in appearances:
            value = stats.get(field)
            # The observed GW total belongs to this match only if the player
            # appeared in exactly one fixture. Never split a double by guessing.
            if value is None and len(appearances) == 1:
                value = weekly.get(field)
            if value is not None:
                value = float(value)
                if not math.isfinite(value) or value < 0:
                    raise ValueError(f"Invalid {field} for player {player_id}, fixture {fid}")
            matches[fid] = (kickoff, gw, fid, value)
    return [(gw, fid, value) for _, gw, fid, value in sorted(matches.values())[-5:]]


def appearance_subtitle(name, matches):
    count = len(matches)
    return f"{name}  /  LAST FIVE APPEARANCES" if count == 5 else (
        f"{name}  /  {count} COMPLETED {'APPEARANCE' if count == 1 else 'APPEARANCES'}"
    )


def fixture_rows(fixtures, teams, team_id, target):
    entries = []
    for gw in range(target, min(target + 5, 39)):
        candidates = sorted((f for f in fixtures if f["event"] == gw and
                             team_id in (f["team_h"], f["team_a"])),
                            key=lambda f: (f["kickoff_time"] or "", f["id"]))
        labels = []
        for fixture in candidates:
            home = fixture["team_h"] == team_id
            other = fixture["team_a"] if home else fixture["team_h"]
            labels.append(f"{teams[other]['short_name']} {'H' if home else 'A'}")
        entries.append((gw, labels))
    return entries


def ease(p):
    p = min(1, max(0, p))
    return 1 - (1 - p) ** 3


class Art:
    def __init__(self, assets):
        self.assets = assets
        self.color = json.loads((assets / "tokens.json").read_text())["colors"]
        self.base = Image.new("RGB", (WIDTH, HEIGHT))
        d = ImageDraw.Draw(self.base)
        top, bottom = (7, 13, 31), (11, 27, 58)
        for y in range(HEIGHT):
            d.line((0, y, WIDTH, y), fill=tuple(round(a+(b-a)*y/HEIGHT)
                                              for a,b in zip(top, bottom)))
        for x in range(160, 3700, 176):
            d.line((x, 150, x, 1980), fill="#142641", width=2)

    @lru_cache(maxsize=64)
    def font(self, size, title=False):
        return ImageFont.truetype(self.assets / ("Bebas.ttf" if title else "Barlow.ttf"), size)

    def text(self, d, p, s, size=59, color=None, title=False, anchor=None):
        d.text(p, str(s), font=self.font(size, title), fill=color or self.color["white"], anchor=anchor)

    def box(self, d, coords, fill="#0D2039", edge="#2A415F", radius=36):
        d.rounded_rectangle(coords, radius=radius, fill=fill, outline=edge, width=4)

    def image(self, im, name, bounds, center=False):
        x, y, w, h = bounds
        if not name:
            raise ValueError("Missing required identity asset")
        with Image.open(self.assets / name) as src:
            asset = src.convert("RGBA")
        scale = min(w / asset.width, h / asset.height)
        asset = asset.resize((max(1,round(asset.width*scale)),max(1,round(asset.height*scale))),
                             Image.Resampling.LANCZOS)
        im.paste(asset, (x + (w-asset.width)//2 if center else x, y + (h-asset.height)//2), asset)

    def frame(self, scene, manifest, coverage):
        im = self.base.copy()
        d = ImageDraw.Draw(im)
        g, c, muted = self.color["gold"], self.color["cyan"], self.color["grey_text"]
        d.rectangle((160, 164, 230, 173), fill=g)
        self.text(d, (250, 136), "DAY 2    /    PLAYER LAB", 65, c)
        self.text(d, (158, 275), scene["title"], 195, title=True)
        self.text(d, (166, 515), scene["subtitle"], 67, muted)
        self.image(im, "logo.png", (3115, 143, 565, 150), center=True)
        d.line((160, 1890, 3680, 1890), fill="#344A65", width=4)
        self.text(d, (165, 1917), f"MY-FPL-DATA    /    {manifest['season']}    /    {coverage}", 55, muted)
        self.text(d, (3680, 1917), "PRIVATE  /  DESIGN PROOF", 55, g, anchor="ra")
        self.box(d, (160, 683, 1460, 1795), fill="#0A1A30")
        self.box(d, (1510, 683, 3680, 1795))
        row = scene["player"]
        self.text(d, (214, 733), f"{scene['club']['name'].upper()}   /   {scene['position']}", 54, c)
        d.rectangle((222, 826, 307, 833), fill=g)
        self.image(im, scene["portrait"], (440, 849, 770, 670), center=True)
        self.image(im, scene["crest"], (234, 913, 228, 228), center=True)
        name = f"{row['first_name']} {row['second_name']}".upper()
        size = 145
        while self.font(size, True).getlength(name) > 1175:
            size -= 2
        self.text(d, (217, 1500), name, size, title=True)
        self.text(d, (219, 1665), f"£{row['now_cost']/10:.1f}m   /   FPL PRICE", 61, muted)
        return im

    def animated(self, plate, scene, t):
        im = plate.copy()
        d = ImageDraw.Draw(im)
        c, g, muted = self.color["cyan"], self.color["gold"], self.color["grey_text"]
        if "fixtures" in scene:
            self.text(d, (1570, 730), "UPCOMING FIXTURES", 93, title=True)
            self.text(d, (1572, 860), "Next five Gameweeks  /  H home • A away", 58, muted)
            for i, (gw, teams) in enumerate(scene["fixtures"]):
                x = 1570+i*410
                if t < .26 + .12*i:
                    continue
                self.box(d,(x,994,x+380,1390),fill="#122A46")
                self.text(d,(x+190,1030),f"GW{gw}",59,c,anchor="ma")
                for j, label in enumerate(teams or ["BLANK"]):
                    self.text(d,(x+190,1130+80*j),label,84 if len(teams)<2 else 62,
                              title=True,anchor="ma")
            self.text(d,(1572,1470),"FORECAST METRICS NOT SHOWN",84,g,title=True)
            self.text(d,(1572,1600),"Awaiting approved V6 xPts, minutes, start and haul estimates.",57,muted)
            self.text(d,(1572,1680),"Fixtures shown without an unverified FDR rating.",57,muted)
            return im
        values = scene["values"]
        maximum = scene["axis"]
        self.text(d,(1570,730),scene["measure"],91,title=True)
        self.text(d,(1574,853),scene["stat"],60,g)
        x0,x1,y0,base = 1675,3586,1025,1560
        for i in range(4):
            y=base-(base-y0)*i/3
            d.line((x0-25,y,x1,y), fill="#324A66",width=4)
            self.text(d,(x0-38,y),f"{maximum*i/3:g}",48,muted,anchor="rm")
        step=(x1-x0)/max(5, len(values))
        repeated = {gw for gw, _, _ in values if sum(row[0] == gw for row in values) > 1}
        if "threshold" in scene:
            threshold=base-(base-y0)*scene["threshold"]/maximum
            for dash in range(x0,x1,54):
                d.line((dash,threshold,min(dash+24,x1),threshold),fill="#8B744B",width=4)
        for index,(gw, fid, value) in enumerate(values):
            x=x0+step*(index+.5)
            p=ease((t-.21-index*1.45/len(values))/.45)
            bar=min(step*.70,180)
            highlight = fid==scene["focus"] and t>=1.75
            col=g if highlight else c
            label = f"GW{gw}" if gw not in repeated else f"GW{gw} · #{fid}"
            self.text(d,(x,1594),label,48,col if highlight else muted,anchor="ma")
            if p<=0:
                continue
            if value is None:
                self.text(d,(x,base-25),"—",48,muted,anchor="mb")
                continue
            height=(base-y0)*value/maximum*p
            if height>1:
                d.rounded_rectangle((x-bar/2,base-height,x+bar/2,base), radius=8,fill=col)
            elif p==1:
                d.line((x-bar/2,base-4,x+bar/2,base-4),fill=col,width=6)
            if highlight:
                self.text(d,(x,base-height-23),f"{value:g}",58,g,anchor="mb")
        if not values:
            self.text(d,(1574,1245),"No completed appearances in the verified archive.",60,muted)
        self.text(d,(1574,1700),"COMPLETED MATCHES  /  — METRIC NOT AVAILABLE",53,muted)
        return im


def make_scenes(manifest, data):
    players = {p["id"]:p for p in data["bootstrap"]["elements"]}
    teams = {t["id"]:t for t in data["bootstrap"]["teams"]}
    positions = {p["id"]:p["singular_name_short"] for p in data["bootstrap"]["element_types"]}
    history = data["history"]
    settled = manifest["finished_gameweeks"]
    target = manifest["next_gameweek"]
    if not settled or sorted(map(int, history)) != settled:
        raise ValueError("The input archive must retain the full settled range")
    def scene(pid):
        p=players[pid]
        club=teams[p["team"]]
        return {"player":p,"club":club,"position":positions[p["element_type"]],
                "portrait":f"player-{p['code']}.png","crest":f"crest-{club['code']}.png"}
    one=scene(13)
    defcon_history=series(history,13,"defensive_contribution")
    first=recent_appearances(history,data["fixtures"],13,"defensive_contribution")
    hit=sum(value is not None and value>=10 for _,value in defcon_history)
    defcon_max=max((v for _,_,v in first if v is not None),default=0)
    one.update(title="WHERE THE POINTS COME FROM",subtitle=appearance_subtitle("DEFCON evidence",first),
               measure="DEFENSIVE CONTRIBUTIONS",values=first,axis=max(12,math.ceil(defcon_max/3)*3),
               threshold=10,focus=next((fid for _,fid,v in reversed(first) if v is not None and v>=10),None),
               stat=f"Season to date: {hit} settled rounds with ten or more defensive contributions")
    two=scene(453)
    xg_history=series(history,453,"expected_goals")
    second=recent_appearances(history,data["fixtures"],453,"expected_goals")
    peak=max(((v,fid) for _,fid,v in second if v is not None),default=(0,None))
    two.update(title="WHERE THE CHANCES COME FROM",subtitle=appearance_subtitle("Chance quality",second),
               measure="EXPECTED GOALS • OBSERVED",values=second,axis=max(1.5,math.ceil(peak[0]/1.5)*1.5),
               focus=peak[1],stat=f"Season to date: {sum(v for _,v in xg_history if v is not None):.2f} xG across settled rounds")
    three=scene(453)
    three.update(title=f"LOOK AHEAD TO GW{target}",subtitle="Fixture view  /  separate from historical performance",
                 fixtures=fixture_rows(data["fixtures"],teams,three["player"]["team"],target))
    return [one,two,three]



def fetch_identities(scenes, assets):
    """Use the Day 2 resolver's official 500px endpoint and canonical player/team codes."""
    assets.mkdir(parents=True, exist_ok=True)
    sources = {}
    for scene in scenes:
        p, t = scene["player"]["code"], scene["club"]["code"]
        sources[scene["portrait"]] = (
            f"https://resources.premierleague.com/premierleague25/photos/players/500x500/{p}.png", 500)
        sources[scene["crest"]] = (
            f"https://resources.premierleague.com/premierleague25/badges/{t}.png", 256)
    receipt = {}
    for filename, (url, minimum) in sources.items():
        import io
        payload = get(url, tries=2)
        with Image.open(io.BytesIO(payload)) as img:
            if img.format != "PNG" or min(img.size) < minimum:
                raise ValueError(f"Invalid identity asset: {filename}")
            img.verify()
        (assets / filename).write_bytes(payload)
        receipt[filename] = {"url": url, "sha256": hashlib.sha256(payload).hexdigest()}
    (assets / "identity_sources.json").write_text(json.dumps(receipt, indent=2))


def cmd(*args):
    return subprocess.check_output(list(map(str,args)),text=True)


def render(art, scenes, manifest, voices, output):
    cwd=output.parent
    cwd.mkdir(parents=True,exist_ok=True)
    coverage=f"DATA THROUGH SETTLED GW{manifest['finished_gameweeks'][-1]}"
    with tempfile.TemporaryDirectory(prefix="day2-",dir=cwd) as tmp:
        folder=Path(tmp)
        entries=[]
        for i,(scene,voice) in enumerate(zip(scenes,voices,strict=True),1):
            sec=float(cmd("ffprobe","-v","error","-show_entries","format=duration",
                          "-of","default=nw=1:nk=1",voice))
            if not 2<=sec<=40:
                raise ValueError(f"Unexpected narration duration for scene {i}: {sec}")
            animation=round(2.2*FPS)
            length=math.ceil((sec+.65)*FPS)/FPS
            target=folder/f"{i}.mp4"
            plate=art.frame(scene,manifest,coverage)
            args=["ffmpeg","-hide_banner","-loglevel","error","-y","-f","rawvideo","-pix_fmt","rgb24",
                  "-s",f"{WIDTH}x{HEIGHT}","-r",str(FPS),"-i","pipe:0","-i",str(voice),
                  "-vf",f"tpad=stop_mode=clone:stop_duration={length-animation/FPS:.6f},format=yuv420p",
                  "-af","adelay=240:all=1,apad,volume=-1dB","-t",str(length),
                  "-map","0:v:0","-map","1:a:0","-c:v","libx264","-threads","4","-preset","ultrafast",
                  "-crf","20","-c:a","aac","-ar","48000","-ac","2","-b:a","160k",str(target)]
            with subprocess.Popen(args,stdin=subprocess.PIPE) as process:
                assert process.stdin is not None
                for frame in range(animation):
                    process.stdin.write(art.animated(plate,scene,frame/FPS).tobytes())
                process.stdin.close()
                if process.wait():
                    raise RuntimeError(f"FFmpeg failed for scene {i}")
            entries.append(f"file '{target.name}'")
        concat=folder/"clips.txt"
        concat.write_text("\n".join(entries)+"\n")
        subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-y","-f","concat","-safe","1",
                        "-i",str(concat),"-c","copy","-movflags","+faststart",str(output)],check=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",type=Path,required=True)
    p.add_argument("--assets",type=Path,required=True)
    p.add_argument("--voices",type=Path,nargs=3,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--fetch-identities",action="store_true")
    a=p.parse_args()
    m,d=load_verified(a.input)
    scenes=make_scenes(m,d)
    if a.fetch_identities:
        fetch_identities(scenes,a.assets)
    render(Art(a.assets),scenes,m,a.voices,a.output.resolve())
