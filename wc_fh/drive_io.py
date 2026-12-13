from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

NOTEBOOK_ID = "1RVyrEGhHg77h4ek7ASowfRHIeYFDl2aB"
ASSET_FOLDER_ID = "1h3Loznr5RnsMyh-kUd-zMxEgOf98uFSt"
REMOTE_ROOT = "FPL_VORTEX/WC_FH_GITHUB"
LOCAL_ROOT = Path("/content/drive/MyDrive") / REMOTE_ROOT
CLIP_NAMES = ("opening.mp4", "outro.mp4", "popup.mp4", "Background_music.mp3")

MEDIA_ROOT = "https://cdn.creativeclaw.co/u/49ca4ab6/audio"
APPROVED_ART = (
    "https://raw.githubusercontent.com/mukundacity-glitch/Vortexnews-bot-Xpost/"
    "4be24d3dbcc5ba158bc02a04240228544c722165/assets/branding/"
    "file_000000000bac81f99f529f38efcd282a.png",
    "67b52ffaefbe6530420f9857d818e75252a9b50baf4b49660e42e98f9129ad03",
)
OUTRO_AUDIO = (
    f"{MEDIA_ROOT}/fe539d51-2024-41e6-bdc2-221e92234201.mp3",
    "9e0a84bc61d40fa618b7f471fcee651b1ce1d0e01a7c24505c49745f4dafcb16",
)


def output_root() -> Path:
    configured = Path(os.environ["WC_FH_OUTPUT_ROOT"]).resolve()
    expected_parent = (LOCAL_ROOT / "runs").resolve()
    if configured.parent != expected_parent or not re.fullmatch(r"\d+_\d+", configured.name):
        raise ValueError("WC- FH outputs must use their isolated runs/<run_id>_<attempt> directory.")
    return configured


def run(*arguments: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(arguments, check=False, capture_output=True, text=True)
    if check and result.returncode:
        raise RuntimeError(f"{arguments[0]} failed (exit {result.returncode}): {result.stderr[-1800:]}")
    return result


def configure() -> None:
    names = ("GOOGLE_OAUTH_CLIENT_ID", "GOOGLE_OAUTH_CLIENT_SECRET", "GOOGLE_OAUTH_REFRESH_TOKEN")
    values = {name: str(os.environ.get(name, "")).strip() for name in names}
    missing = [name for name, value in values.items() if not value]
    if missing:
        raise RuntimeError("Missing existing repository secrets: " + ", ".join(missing))
    body = urllib.parse.urlencode(dict(client_id=values[names[0]], client_secret=values[names[1]],
                                       refresh_token=values[names[2]], grant_type="refresh_token")).encode()
    request = urllib.request.Request("https://oauth2.googleapis.com/token", data=body,
                                     headers={"Content-Type": "application/x-www-form-urlencoded"})
    for attempt in range(1, 4):
        try:
            with urllib.request.urlopen(request, timeout=40) as response:
                refreshed = json.load(response)
            break
        except urllib.error.HTTPError as error:
            if error.code not in {408, 429, 500, 502, 503, 504} or attempt == 3:
                raise RuntimeError(f"Drive OAuth refresh failed with HTTP {error.code} on attempt {attempt}.") from error
            delay = 2 ** attempt
            retry_after = error.headers.get("Retry-After", "")
            if retry_after.isdecimal():
                delay = max(delay, int(retry_after))
            print(f"Drive OAuth refresh returned HTTP {error.code}; retry {attempt + 1}/3 in {delay}s.", flush=True)
            time.sleep(delay)
    if not refreshed.get("access_token"):
        raise ValueError("Drive OAuth refresh response is missing access_token.")
    token = dict(access_token=refreshed["access_token"], token_type="Bearer", refresh_token=values[names[2]],
                 expiry=(datetime.now(timezone.utc) + timedelta(seconds=max(60, int(refreshed.get("expires_in", 3600)) - 60))).isoformat().replace("+00:00", "Z"))
    directory = Path(os.environ["RUNNER_TEMP"]) / "wc-fh-credentials"
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    config = directory / "rclone.conf"
    sections = []
    for remote, folder_id in [("wc-fh-drive", None), ("wc-fh-assets", ASSET_FOLDER_ID)]:
        sections.extend([f"[{remote}]", "type = drive", f"client_id = {values[names[0]]}",
                         f"client_secret = {values[names[1]]}", "scope = drive", f"token = {json.dumps(token)}"])
        if folder_id:
            sections.append(f"root_folder_id = {folder_id}")
        sections.append("")
    config.write_text("\n".join(sections), encoding="utf-8")
    config.chmod(0o600)
    with Path(os.environ["GITHUB_ENV"]).open("a", encoding="utf-8") as handle:
        handle.write(f"RCLONE_CONFIG={config}\n")
    print("WC- FH: private Drive connection configured; credentials stay outside outputs.")


def copy_optional(remote: str, local: Path) -> bool:
    exists = run("rclone", "lsf", f"wc-fh-drive:{remote}", "--max-depth", "1", check=False)
    if exists.returncode == 3:
        print(f"Optional cache absent: {remote}")
        return False
    if exists.returncode:
        raise RuntimeError(f"Cannot check Drive cache {remote} (rclone exit {exists.returncode}): {exists.stderr.strip()[-1800:]}")
    local.mkdir(parents=True, exist_ok=True)
    run("rclone", "copy", f"wc-fh-drive:{remote}", str(local), "--transfers", "4")
    return True


def _valid_png(path: Path) -> bool:
    from PIL import Image

    try:
        with Image.open(path) as image:
            if image.format != "PNG":
                return False
            image.load()
    except OSError:
        return False
    return True


def _download_approved(source: tuple[str, str], path: Path) -> None:
    url, digest = source
    request = urllib.request.Request(url, headers={"User-Agent": "FPL-VORTEX-WC-FH"})
    with urllib.request.urlopen(request, timeout=45) as response, path.open("wb") as target:
        shutil.copyfileobj(response, target)
    with path.open("rb") as received:
        if hashlib.file_digest(received, "sha256").hexdigest() != digest:
            raise ValueError(f"WC-FH media checksum changed: {path.name}")


def _load_approved_art(directory: Path):
    from PIL import Image

    source = directory / "approved.png"
    _download_approved(APPROVED_ART, source)
    with Image.open(source) as image:
        if image.format != "PNG" or abs(image.width / image.height - 16 / 9) > 0.003:
            raise ValueError("WC-FH approved artwork must be a landscape 16:9 PNG.")
        return image.convert("RGB").resize((3840, 2160), Image.Resampling.LANCZOS)


def _restore_branding(assets: Path) -> None:
    # Keep valid original images. Crop only missing slots from the approved 16:9 art.
    logos = ("logo1.png", "logo.png", "pl.png")
    missing = [name for name in logos if not _valid_png(assets / name)]
    if not missing:
        return
    with TemporaryDirectory(prefix="wc-fh-brand-", dir=assets) as directory:
        staging = Path(directory)
        master = _load_approved_art(staging)
        crest = master.crop((30, 20, 1392, 330))
        league = master.crop((3170, 22, 3810, 268))
        for name in missing:
            replacement = staging / name
            (league if name == "pl.png" else crest).save(replacement)
            replacement.replace(assets / name)


def _render_outro(staging: Path, output: Path) -> None:
    from PIL import ImageEnhance

    image = staging / "outro.png"
    audio = staging / "outro.mp3"
    master = _load_approved_art(staging)
    ImageEnhance.Color(master).enhance(0.65).save(image)
    _download_approved(OUTRO_AUDIO, audio)
    run(
        "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
        "-loop", "1", "-framerate", "24", "-i", str(image), "-i", str(audio),
        "-map", "0:v:0", "-map", "1:a:0", "-vf",
        "setsar=1,format=yuv420p,fade=t=out:st=7.65:d=0.35",
        "-af", "apad,atrim=duration=8,afade=t=out:st=7.45:d=0.55",
        "-t", "8", "-c:v", "libx264", "-preset", "ultrafast", "-threads", "4",
        "-crf", "21", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(output),
    )


def recover_missing_outro(assets: Path) -> dict[str, str] | None:
    """Keep all existing clips; recover only the missing original outro slot."""
    target = assets / "outro.mp4"
    if target.is_file() and target.stat().st_size > 0:
        return None
    # Prefer the established shared assets folder before regenerating the approved ident.
    with TemporaryDirectory(prefix="wc-fh-outro-", dir=assets) as directory:
        staging = Path(directory)
        recovered = staging / target.name
        backup = "wc-fh-drive:FPL_VORTEX/Assets/outro.mp4"
        result = run("rclone", "copyto", backup, str(recovered), check=False)
        if result.returncode not in (0, 3, 4):
            raise RuntimeError(f"Could not check the original shared outro (rclone exit {result.returncode}).")
        if result.returncode == 0 and recovered.is_file() and recovered.stat().st_size > 0:
            source = backup
        else:
            _render_outro(staging, recovered)
            source = "approved GitHub artwork + existing Creative Claw audio (regenerated ident)"
        for stream in ("v:0", "a:0"):
            probe = run("ffprobe", "-v", "error", "-select_streams", stream, "-show_entries",
                        "stream=codec_name", "-of", "csv=p=0", str(recovered), check=False)
            if probe.returncode or not probe.stdout.strip():
                raise ValueError(f"Recovered outro has no valid {stream} stream")
        digest = hashlib.sha256(recovered.read_bytes()).hexdigest()
        recovered.replace(target)
    print("WC- FH outro restored: " + source, flush=True)
    return {"asset": "outro.mp4", "source": source, "sha256": digest}


def restore() -> None:
    root = output_root()
    root.mkdir(parents=True, exist_ok=True)
    notebook = Path(os.environ["WC_FH_NOTEBOOK_PATH"])
    notebook.parent.mkdir(parents=True, exist_ok=True)
    try:
        run("rclone", "backend", "copyid", "wc-fh-drive:", NOTEBOOK_ID, str(notebook))
        if not isinstance(json.loads(notebook.read_bytes()).get("cells"), list):
            raise ValueError("No notebook cells")
    except (RuntimeError, ValueError, OSError):
        print("Drive notebook unavailable. Using the verified local WC/FH revision.")
        shutil.copyfile(Path(__file__).parent / "v3" / "WC_FH_source.ipynb", notebook)
    cache = root / "analysis" / "model_inputs"
    try:
        if not copy_optional(f"{REMOTE_ROOT}/cache/model_inputs", cache):
            copy_optional("FPL_VORTEX/Analysis/wc_fh/model_inputs", cache)
    except RuntimeError:
        print("Optional evidence cache unavailable. Rebuilding projections locally.")
    if os.environ.get("WC_FH_TASK") != "Refresh player picker":
        assets = Path(os.environ["FPL_MEDIA_ASSET_DIR"])
        assets.mkdir(parents=True, exist_ok=True)
        run("rclone", "copy", "wc-fh-assets:", str(assets), "--transfers", "4")
        recovery = recover_missing_outro(assets)
        if recovery is not None:
            (root / "analysis").mkdir(parents=True, exist_ok=True)
            (root / "analysis" / "media_recovery.json").write_text(json.dumps(recovery, indent=2), encoding="utf-8")
        missing = [name for name in CLIP_NAMES if not (assets / name).is_file() or not (assets / name).stat().st_size]
        if missing:
            raise FileNotFoundError("Missing original approved media: " + ", ".join(missing))
        for name in CLIP_NAMES:
            path = assets / name
            stream = "a:0" if path.suffix == ".mp3" else "v:0"
            probe = run("ffprobe", "-v", "error", "-select_streams", stream, "-show_entries",
                        "stream=codec_name", "-of", "csv=p=0", str(path), check=False)
            if probe.returncode or not probe.stdout.strip():
                raise ValueError(f"Invalid approved media {path}: expected stream {stream}. {probe.stderr.strip()}")
        _restore_branding(assets)
    print(f"WC- FH: notebook restored; output is {root}")


def publish() -> None:
    root = output_root()
    if not root.is_dir():
        print("WC- FH: no outputs to save.")
        return
    remote = f"{REMOTE_ROOT}/runs/{root.name}"
    run("rclone", "copy", str(root), f"wc-fh-drive:{remote}", "--transfers", "4")
    cache = root / "analysis" / "model_inputs"
    if cache.is_dir():
        run("rclone", "copy", str(cache), f"wc-fh-drive:{REMOTE_ROOT}/cache/model_inputs", "--transfers", "4")
    print(f"WC- FH: saved outputs and metadata to My Drive/{remote}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="WC- FH-only Drive connection, inputs and outputs.")
    parser.add_argument("command", choices=("configure", "restore", "publish"))
    command = parser.parse_args().command
    {"configure": configure, "restore": restore, "publish": publish}[command]()
