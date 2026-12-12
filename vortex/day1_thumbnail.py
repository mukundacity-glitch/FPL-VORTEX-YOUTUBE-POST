"""Day 1 private thumbnail: content-bound, CPU neural artwork, no paid API.
ONNX Mosaic fast neural style (BSD-3-Clause upstream); see model URL/hash.
Only authentic FPL portraits are used as source; AI stylization is illustrative.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
from pathlib import Path
import re

from PIL import Image, ImageDraw, ImageFont, ImageOps

MODEL_URL = "https://huggingface.co/onnxmodelzoo/mosaic-9/resolve/9a267ba8540fba8fb12bc78f3770e0fd9c923c56/mosaic-9.onnx"
MODEL_SHA = "fa646dedade881243f8d5a2ceb7de2b93675b21fc24f7482894ac4851a9a0a47"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
SIZE = (1920, 1080)
MAX_BYTES = 2_000_000


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def select_content(package, hook, board):
    gw = package["metadata"]["preview_gw"]
    if type(gw) is not int or not 1 <= gw <= 38 or hook.get("gameweek") != gw or board.get("nextGameweek") != gw:
        raise ValueError("Thumbnail source gameweeks do not match final episode")
    title = package["metadata"]["title"]
    if not re.search(rf"\bGW{gw}\b", title):
        raise ValueError("Thumbnail title and gameweek mismatch")
    captains = [p for p in board["starters"] if p.get("captain") is True]
    if len(captains) != 1:
        raise ValueError("Thumbnail requires exactly one verified Value Board captain")
    captain = captains[0]
    players = []
    action = hook.get("action")
    name = str(hook.get("name") or "").strip()
    is_hook = action in {"buy", "sell"} and name and f"Time to {action.title()} {name}?" in title
    if is_hook:
        players.append({"id": int(hook["player_id"]), "name": name, "role": "hook"})
        question = f"{action.upper()} {name.upper()}?"
    else:
        question = "TIME TO RETHINK?"
    if not players or players[0]["id"] != captain["id"]:
        players.append({"id": int(captain["id"]), "name": captain["name"], "role": "captain"})
    return gw, question, players


def fetch_bytes(url, limit, *, session=None):
    import requests
    client = session or requests
    with client.get(url, stream=True, timeout=(10, 45), headers={"User-Agent": "FPL-VORTEX/1.0"}) as res:
        res.raise_for_status()
        buf = bytearray()
        for chunk in res.iter_content(65536):
            buf.extend(chunk)
            if len(buf) > limit:
                raise ValueError("Thumbnail source exceeds size limit")
        return bytes(buf)


def episode_portrait(player, records):
    # Reuse exact resolver output from this episode. No new download or name guessing.
    row = records.get(str(player["id"]), {})
    if row.get("id") != player["id"] or row.get("name") != player["name"]:
        raise ValueError("Thumbnail player does not match rendered episode identity")
    if row.get("photo_kind") != "player":
        raise ValueError("No authentic source portrait for verified player")
    uri = row.get("portrait", "")
    prefix = "data:image/png;base64,"
    if not uri.startswith(prefix) or len(uri) > 10_000_000:
        raise ValueError("Missing or oversized verified episode portrait")
    payload = base64.b64decode(uri[len(prefix):], validate=True)
    with Image.open(io.BytesIO(payload)) as source:
        source.load()
        if min(source.size) < 100:
            raise ValueError("Episode portrait too small")
        return source.convert("RGBA"), row.get("source_url")


def model_session():
    import onnxruntime as ort
    payload = fetch_bytes(MODEL_URL, 10_000_000)
    if hashlib.sha256(payload).hexdigest() != MODEL_SHA:
        raise ValueError("Neural art model checksum mismatch")
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    return ort.InferenceSession(payload, sess_options=options, providers=["CPUExecutionProvider"])


def neural_art(image, session):
    import numpy as np
    # Preserve source transparency and blend neural output with original likeness.
    original = ImageOps.contain(image.convert("RGBA"), (512, 512))
    padded = Image.new("RGBA", (512, 512))
    padded.alpha_composite(original, ((512-original.width)//2, (512-original.height)//2))
    rgb = Image.new("RGB", padded.size, (25, 13, 43))
    rgb.paste(padded, mask=padded.getchannel("A"))
    input_spec = session.get_inputs()[0]
    shape = getattr(input_spec, "shape", None) or (1, 3, 224, 224)
    height, width = shape[-2:]
    if not isinstance(height, int) or not isinstance(width, int):
        height = width = 224
    if not (64 <= height <= 1024 and 64 <= width <= 1024):
        raise ValueError("Unsupported neural model input shape")
    small = rgb.resize((width, height), Image.Resampling.LANCZOS)
    x = np.asarray(small, dtype=np.float32).transpose(2, 0, 1)[None, ...]
    y = session.run(None, {input_spec.name: x})[0]
    if y.shape != x.shape or not np.isfinite(y).all():
        raise ValueError("Invalid neural artwork output")
    styled = Image.fromarray(np.clip(y[0].transpose(1, 2, 0), 0, 255).astype("uint8"))
    result = Image.blend(rgb, styled.resize(rgb.size, Image.Resampling.LANCZOS), .48).convert("RGBA")
    result.putalpha(padded.getchannel("A"))
    return result


def fit_text(draw, text, width, max_size, min_size=36):
    for size in range(max_size, min_size-1, -2):
        font = ImageFont.truetype(FONT, size)
        if draw.textlength(text, font=font) <= width:
            return font
    raise ValueError("Thumbnail text does not fit")


def compose(gw, question, players, artwork, logo_path):
    if len(players) != len(artwork) or not 1 <= len(players) <= 2:
        raise ValueError("Missing thumbnail artwork")
    canvas = Image.new("RGBA", SIZE, "#120b25")
    draw = ImageDraw.Draw(canvas)
    for y in range(SIZE[1]):
        t = y / SIZE[1]
        draw.line((0, y, 1920, y), fill=(int(29+18*t), int(14+6*t), int(57+23*t), 255))
    draw.polygon([(1150,0),(1920,0),(1920,1080),(910,1080)], fill="#251446")
    draw.line((1110,0,900,1080), fill="#e7b657", width=8)
    with Image.open(logo_path) as logo:
        brand = ImageOps.contain(logo.convert("RGBA"), (260, 150))
    canvas.alpha_composite(brand, (70, 45))
    draw.rounded_rectangle((70, 245, 500, 367), radius=22, fill="#e7b657")
    draw.text((98, 259), f"FPL GW{gw}", font=fit_text(draw, f"FPL GW{gw}", 370, 82), fill="#150b25")
    draw.text((70, 397), "EARLY", font=ImageFont.truetype(FONT, 147), fill="white")
    draw.text((70, 550), "THOUGHTS", font=fit_text(draw, "THOUGHTS", 850, 145), fill="white")
    draw.text((70, 745), question, font=fit_text(draw, question, 850, 94), fill="#e7b657")
    draw.text((75, 964), "FPL VORTEX", font=ImageFont.truetype(FONT, 40), fill="#eeeeff")
    for i, (player, art) in enumerate(zip(players, artwork)):
        x = 1080 if len(players)==1 else 1020 + i*420
        size = (790, 790) if len(players)==1 else (460, 740)
        portrait = ImageOps.contain(art, size)
        px = x + (size[0]-portrait.width)//2
        py = 140 + (size[1]-portrait.height)//2
        canvas.alpha_composite(portrait, (px, py))
        name = player["name"].upper()
        font = fit_text(draw, name, size[0]-28, 66)
        draw.rounded_rectangle((x, 882, x+size[0]-12, 975), radius=15, fill="#100a22")
        draw.text((x+12, 894), name, font=font, fill="white")
    draw.text((1390, 1015), "AI-STYLISED PORTRAITS", font=ImageFont.truetype(FONT, 28), fill="#d9cde9")
    return canvas.convert("RGB")


def save_thumbnail(image, path):
    if image.size != SIZE:
        raise ValueError("Thumbnail resolution mismatch")
    for quality in (95, 90, 85, 75):
        buf = io.BytesIO()
        image.save(buf, format="JPEG", quality=quality, optimize=True)
        data = buf.getvalue()
        if len(data) <= MAX_BYTES:
            path.write_bytes(data)
            return hashlib.sha256(data).hexdigest()
    raise ValueError("Thumbnail exceeds 2 MB safety cap")


def generate_and_upload(root, *, generate_only=False):
    from .youtube_private_upload import _youtube_service, _verify_channel, _confirm_private, _write_json_atomic
    data = root / "DATA"
    package = read_json(data / "youtube_video_1_of_3_package.json")
    hook = read_json(data / "day1_title_hook.json")
    board = read_json(data / "scene05_value_board.json")
    gw, question, players = select_content(package, hook, board)
    records = {}
    audit_dir = Path("/content/FPL_VORTEX_FIRST_DAY_WORK/wc_fh_official_images")
    audit = read_json(audit_dir / "wildcard_player_media_audit.json")
    for player in players:
        if player["role"] != "hook":
            continue
        row = audit.get(str(player["id"]), {})
        if row.get("player_id") != player["id"] or row.get("name") != player["name"] or row.get("photo_kind") != "player":
            raise ValueError("No verified episode photograph for title player")
        source = Path(row["photo"]).resolve()
        if not source.is_relative_to(audit_dir.resolve()) or not source.is_file():
            raise ValueError("Invalid episode portrait path")
        records[str(player["id"])] = {"id": player["id"], "name": player["name"],
            "photo_kind": "player", "source_url": row.get("source_url"),
            "portrait": "data:image/png;base64," + base64.b64encode(source.read_bytes()).decode("ascii")}
    if any(p["role"] == "captain" for p in players):
        captain = read_json(data / "day1_thumbnail_captain.json")
        if captain.get("gameweek") != gw:
            raise ValueError("Thumbnail captain snapshot is from a different gameweek")
        records[str(captain["id"])] = captain
    session = model_session()
    images, sources = [], []
    for player in players:
        original, url = episode_portrait(player, records)
        images.append(neural_art(original, session))
        sources.append({**player, "source_url": url})
    logo = Path(__file__).resolve().parents[1] / "1.png"
    path = data / f"day1_gw{gw:02d}_thumbnail.jpg"
    digest = save_thumbnail(compose(gw, question, players, images, logo), path)
    receipt = {"gameweek": gw, "title": package["metadata"]["title"], "players": sources,
               "model": "mosaic-9 neural style transfer", "model_sha256": MODEL_SHA,
               "thumbnail_sha256": digest, "file": str(path), "status": "generated"}
    report_path = data / "day1_thumbnail_receipt.json"
    _write_json_atomic(report_path, receipt)
    if generate_only:
        return receipt
    upload = read_json(data / "youtube_private_upload.json")
    video_id = upload.get("youtube", {}).get("video_id")
    if (upload.get("status") not in {"already_uploaded", "private_upload_complete"}
            or upload.get("preview_gw") != gw
            or upload.get("render_revision") != package.get("render_revision")
            or upload.get("youtube", {}).get("privacy_status") != "private"
            or not re.fullmatch(r"[A-Za-z0-9_-]{11}", str(video_id))):
        raise RuntimeError("Thumbnail cannot be attached: private upload receipt mismatch")
    youtube = _youtube_service()
    channel = _verify_channel(youtube)
    if channel["id"] != upload.get("channel", {}).get("id"):
        raise RuntimeError("Thumbnail channel differs from video receipt")
    _confirm_private(youtube, video_id)
    from googleapiclient.http import MediaFileUpload
    response = youtube.thumbnails().set(videoId=video_id, media_body=MediaFileUpload(str(path), mimetype="image/jpeg")).execute(num_retries=3)
    if not response.get("items"):
        raise RuntimeError("YouTube did not acknowledge thumbnail")
    _confirm_private(youtube, video_id)
    receipt.update(status="uploaded", video_id=video_id, studio_url=f"https://studio.youtube.com/video/{video_id}/edit")
    _write_json_atomic(report_path, receipt)
    print(f"[DAY1 THUMBNAIL] GW{gw} private thumbnail uploaded: {video_id}")
    return receipt


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("/content/drive/MyDrive/FPL_VORTEX/FIRST VIDEO"))
    parser.add_argument("--generate-only", action="store_true")
    args = parser.parse_args()
    generate_and_upload(args.root, generate_only=args.generate_only)


if __name__ == "__main__":
    main()
