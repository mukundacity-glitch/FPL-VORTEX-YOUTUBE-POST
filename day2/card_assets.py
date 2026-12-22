"""Stage exact approved hub design and official identities only."""
import hashlib, io, json, types
from pathlib import Path
from PIL import Image
from .data import get, REPO
from .player_images import WC_FH_IMAGE_SOURCE, _install_day2_portrait_recovery

def stage(cards, boot, folder, revision):
    folder=Path(folder); folder.mkdir(parents=True,exist_ok=True)
    files={"tokens.json":"design_system/premium_4k/tokens.json","Bebas.ttf":"design_system/premium_4k/fonts/bebasneue/BebasNeue-Regular.ttf","Barlow.ttf":"design_system/premium_4k/fonts/barlowcondensed/BarlowCondensed-SemiBold.ttf","logo.png":"assets/logo.png"}
    receipt={}
    for file, path in files.items():
        url=REPO+revision+"/"+path
        raw=get(url);(folder/file).write_bytes(raw)
        receipt[file]={"source":url,"sha256":hashlib.sha256(raw).hexdigest()}
    m=types.ModuleType("day2_card_resolver")
    exec(WC_FH_IMAGE_SOURCE,m.__dict__); _install_day2_portrait_recovery(m)
    for c in cards:
        p,t=c["player"],c["club"]
        rec=m.resolve_media([p["id"]],folder,boot)[p["id"]]
        if rec["photo_kind"]!="player" or not rec.get("photo"):
            raise ValueError(f"Official portrait unavailable for player {p['id']}")
        raw=Path(rec["photo"]).read_bytes()
        (folder/c["portrait"]).write_bytes(raw)
        receipt[c["portrait"]]={"source":rec["source_url"],"sha256":hashlib.sha256(raw).hexdigest()}
        name=c["crest"]
        if name in receipt:continue
        for url in (f"https://resources.premierleague.com/premierleague25/badges/{t['code']}.png",f"https://resources.premierleague.com/premierleague/badges/t{t['code']}.png",f"https://resources.premierleague.com/premierleague/badges/100/t{t['code']}.png"):
            try:
                raw=get(url,tries=2)
                with Image.open(io.BytesIO(raw)) as im:
                    if im.width!=im.height or im.width<64:raise ValueError("Crest dimensions")
                    im.convert("RGBA").save(folder/name)
                receipt[name]={"source":url,"sha256":hashlib.sha256((folder/name).read_bytes()).hexdigest()}
                break
            except (OSError,RuntimeError,ValueError):
                continue
        if name not in receipt:raise ValueError(f"Official crest unavailable for team {t['id']}")
    (folder/"identity_sources.json").write_text(json.dumps(receipt,indent=2))
    return receipt
