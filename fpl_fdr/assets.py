"""Original VORTEX marks and official club badges embedded for offline output."""
from __future__ import annotations

import base64
import hashlib
import io
import json
import os
from pathlib import Path

from PIL import Image


def data_uri(data: bytes, mime: str = "image/png") -> str:
    """Embed an image without adding runtime network dependencies to HTML."""
    return f"data:{mime};base64," + base64.b64encode(data).decode()


def verified_background_png(data: bytes) -> bytes:
    """Decode the checksum-verified original; preserve its pixels and never redraw."""
    with Image.open(io.BytesIO(data)) as checked:
        if checked.format not in ('PNG', 'JPEG') or checked.width * 9 != checked.height * 16:
            raise ValueError('Approved background must be a 16:9 PNG or JPEG')
        checked.verify()
    with Image.open(io.BytesIO(data)) as original:
        if original.format == 'PNG':
            return data
        result = io.BytesIO()
        original.convert('RGB').save(result, format='PNG')
        return result.getvalue()


def load(client, root: Path, teams: list[dict], config: dict, *, drive=None) -> dict:
    """Verify original artwork and cache badges; missing badges use a labelled abbreviation."""
    root.mkdir(parents=True, exist_ok=True)
    path = root / "approved_master.png"
    data = path.read_bytes() if path.exists() else b""
    if hashlib.sha256(data).hexdigest() != config["artwork_sha256"]:
        data = client.request(config["artwork_url"], binary=True)
        if hashlib.sha256(data).hexdigest() != config["artwork_sha256"]:
            raise ValueError("Approved VORTEX artwork checksum mismatch")
        path.write_bytes(data)
    artwork = Image.open(io.BytesIO(data)).convert("RGBA")
    assets, receipt = {}, {"master_sha256": config["artwork_sha256"], "master_source": config["artwork_url"], "badges": []}
    for key, box in (("vortex", config["vortex_crop"]), ("epl", config["epl_crop"])):
        crop = artwork.crop(tuple(round(v * (artwork.width if i % 2 == 0 else artwork.height)) for i, v in enumerate(box)))
        buf = io.BytesIO()
        crop.save(buf, format="PNG")
        assets[key] = data_uri(buf.getvalue())
    # Permanent user-approved artwork is outside the annual output folder.
    # Do not silently publish a different background if the asset is unavailable.
    expected = config.get('background_template_sha256')
    if expected:
        template = root / config['background_template_name']
        explicit = os.getenv('FPL_FDR_BACKGROUND_TEMPLATE')
        if explicit:
            template_bytes = Path(explicit).read_bytes()
        elif drive is not None:
            template_bytes = drive.execute(drive.files.get_media(fileId=config['background_template_drive_id']))
        elif template.exists():
            template_bytes = template.read_bytes()
        else:
            raise RuntimeError('Approved background missing; set FPL_FDR_BACKGROUND_TEMPLATE for offline runs')
        if not isinstance(template_bytes, bytes) or hashlib.sha256(template_bytes).hexdigest() != expected:
            raise ValueError('Approved background template checksum mismatch')
        render_bytes = verified_background_png(template_bytes)
        template.write_bytes(template_bytes)
        assets['background'] = data_uri(render_bytes)
        receipt['background_sha256'] = expected
        receipt['background_source'] = config['background_template_name']
    assets["badges"] = {}
    for team in teams:
        url = f"https://resources.premierleague.com/premierleague/badges/50/t{int(team['code'])}.png"
        cached = root / f"badge-{team['code']}.png"
        try:
            badge = cached.read_bytes() if cached.exists() else client.request(url, binary=True)
            Image.open(io.BytesIO(badge)).verify()
            cached.write_bytes(badge)
            assets["badges"][str(team["id"])] = data_uri(badge)
            receipt["badges"].append({"team_id": team["id"], "url": url, "sha256": hashlib.sha256(badge).hexdigest()})
        except (RuntimeError, OSError, ValueError):
            receipt["badges"].append({"team_id": team["id"], "url": url, "status": "abbreviation fallback"})
    (root / "asset_receipt.json").write_text(json.dumps(receipt, indent=2))
    return assets
