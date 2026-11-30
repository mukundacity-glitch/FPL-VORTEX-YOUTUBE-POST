from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable

from day3.live_evidence import VERSION, SourceChanged, assert_snapshot_current, digest, get_json, save_snapshot, scoped_source_state
from day3.video_evidence import video_scope


RENDER_WORK_ROOT = Path("/content/FPL_VORTEX_DAY3_WORK")
OUTPUT_OWNER_MARKER = ".fpl-vortex-day3-output"
OUTPUT_OWNER_CONTENT = "FPL-VORTEX-DAY3-OUTPUT-V1\n"


def assert_video_is_16x9(path: Path) -> dict[str, Any]:
    if not path.is_file() or path.stat().st_size <= 0:
        raise RuntimeError(f"Final video is missing or incomplete: {path}")
    try:
        result = subprocess.run(
            [
                "ffprobe", "-v", "error", "-select_streams", "v:0",
                "-show_entries", "stream=codec_type,width,height,avg_frame_rate,r_frame_rate",
                "-of", "json", str(path),
            ],
            check=True, capture_output=True, text=True, timeout=45,
        )
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
        raise RuntimeError(f"Final video is missing, incomplete or invalid: {path}") from error
    payload = json.loads(result.stdout)
    stream = next(
        (item for item in payload.get("streams", []) if item.get("codec_type") == "video"),
        None,
    )
    if not stream:
        raise RuntimeError(f"Final video has no video stream: {path.name}")
    width, height = int(stream.get("width") or 0), int(stream.get("height") or 0)
    if width <= 0 or height <= 0 or abs((width / height) - (16 / 9)) > 0.003:
        raise RuntimeError(
            f"Day 3 final video must be horizontal 16:9; received {width}x{height}"
        )
    frame_rate = str(stream.get("avg_frame_rate") or stream.get("r_frame_rate") or "")
    if frame_rate not in ("30/1", "30000/1001"):
        raise RuntimeError(f"Day 3 final video must be 30fps; received {frame_rate}")
    print(f"[DAY 3] Final MP4 format verified: {width}x{height}, 16:9, {frame_rate} fps")
    return stream


def file_hash(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()


def finalize_evidence_bundle(namespace: dict[str, Any]) -> None:
    snapshot = namespace["DAY3_EVIDENCE"]
    output_root = Path(namespace["OUTPUT_ROOT"])
    directory = output_root / "DATA"
    exports = namespace["vx_export_narration_scripts"](available_only=False)
    scripts = {Path(filename).name: Path(filename).read_text(encoding="utf-8") for filename in exports}
    if not scripts or any(not text.strip() for text in scripts.values()):
        raise RuntimeError("A selected scene lacks a newly generated narration export")
    videos = list((output_root / "MP4").glob("*COMBINED*.mp4"))
    if len(videos) != 1:
        raise RuntimeError("Exactly one assembled video is required to seal current evidence")
    assert_video_is_16x9(videos[0])
    if not snapshot.get("frozen_endpoint_hash"):
        raise RuntimeError("Official FPL inputs were never sealed before rendering")
    snapshot["video_scope"] = video_scope(namespace, scripts)
    snapshot["video_source_state"] = scoped_source_state(
        snapshot["_bootstrap"], snapshot["fixtures"], snapshot["video_scope"], snapshot["next_gw"],
    )
    save_snapshot(snapshot, directory)
    payload = {
        "version": VERSION, "cutoff": snapshot["cutoff"], "next_gw": snapshot["next_gw"],
        "run_id": os.environ.get("GITHUB_RUN_ID", "local"),
        "source_hash": snapshot["source_hash"], "scripts": scripts, "scripts_hash": digest(scripts),
        "snapshot_sha256": file_hash(directory / "day3_live_evidence.json"),
        "video": videos[0].name, "video_sha256": file_hash(videos[0]),
    }
    (directory / "day3_script_evidence.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    (directory / "Day3_Complete_Narration.txt").write_text(
        "\n\n".join(filename + "\n" + text for filename, text in scripts.items()), encoding="utf-8")
    print(f"Sealed {len(scripts)} regenerated scene scripts and final video against {snapshot['source_hash'][:12]}")
    print(f"[DAY 3] Upload evidence covers {len(snapshot['video_source_state']['player'])} players "
          f"and {len(snapshot['video_source_state']['fixture'])} fixtures.")


def verify_bundle(
    output_root: Path, loader: Callable[[str], Any] = get_json, *, expected_target: tuple[int, str] | None = None,
) -> None:
    folder = output_root / "DATA"
    snapshot_file = folder / "day3_live_evidence.json"
    snapshot = json.loads(snapshot_file.read_text(encoding="utf-8"))
    evidence = json.loads((folder / "day3_script_evidence.json").read_text(encoding="utf-8"))
    if evidence.get("version") != VERSION or snapshot.get("version") != VERSION:
        raise RuntimeError("Old narration implementation cannot pass the evidence gate")
    if evidence["run_id"] != os.environ.get("GITHUB_RUN_ID", "local"):
        raise RuntimeError("Narration belongs to a different workflow run")
    if evidence["source_hash"] != snapshot["source_hash"] or evidence["next_gw"] != snapshot["next_gw"]:
        raise RuntimeError("Narration and source snapshot disagree")
    if (not snapshot.get("frozen_endpoint_hash") or "video_scope" not in snapshot
            or evidence.get("snapshot_sha256") != file_hash(snapshot_file)):
        raise RuntimeError("Day 3 video evidence snapshot was changed or was never sealed")
    if expected_target and (snapshot["next_gw"], snapshot["deadline"]) != expected_target:
        raise RuntimeError("Regenerated Day 3 video belongs to a different planning Gameweek or deadline")
    if digest(evidence["scripts"]) != evidence["scripts_hash"]:
        raise RuntimeError("Narration evidence manifest was changed")
    for filename, script in evidence["scripts"].items():
        if Path(filename).name != filename or not filename.endswith(".txt"):
            raise RuntimeError("Invalid narration export path")
        if (folder / filename).read_text(encoding="utf-8") != script:
            raise RuntimeError("A narration export changed after the video was assembled")
    filename = evidence["video"]
    if Path(filename).name != filename or not filename.endswith(".mp4"):
        raise RuntimeError("Invalid final video path")
    final_video = output_root / "MP4" / filename
    assert_video_is_16x9(final_video)
    if file_hash(final_video) != evidence["video_sha256"]:
        raise RuntimeError("Final video does not match the sealed narration run")
    assert_snapshot_current(snapshot, loader)
    print("Day 3 upload evidence verified: current sources, matching scripts, matching final video")


def prepare_output(output_root: Path) -> None:
    candidate = Path(output_root).expanduser()
    absolute_root = Path(os.path.abspath(candidate))
    if absolute_root == Path("/") or len(absolute_root.parts) < 3:
        raise RuntimeError(f"Unsafe Day 3 output path: {absolute_root}")

    # Check path components before resolving: a symlink must not redirect cleanup.
    current = Path(absolute_root.anchor)
    for part in absolute_root.parts[1:]:
        current = current / part
        if current.is_symlink():
            raise RuntimeError(f"Unsafe Day 3 output path contains a symlink: {current}")
    if absolute_root.exists() and not absolute_root.is_dir():
        raise RuntimeError(f"Day 3 output root is not a directory: {absolute_root}")
    absolute_root.mkdir(parents=True, exist_ok=True)

    marker = absolute_root / OUTPUT_OWNER_MARKER
    if marker.is_symlink():
        raise RuntimeError(f"Unsafe Day 3 output ownership marker symlink: {marker}")
    if marker.exists():
        if not marker.is_file() or marker.read_text(encoding="utf-8") != OUTPUT_OWNER_CONTENT:
            raise RuntimeError(f"Unrecognised Day 3 output ownership marker: {marker}")
    else:
        existing_items = list(absolute_root.iterdir())
        if existing_items:
            raise RuntimeError(
                "Refusing to clear an existing Day 3 output directory without its ownership "
                f"marker: {absolute_root}. Choose a dedicated empty directory or back up and "
                "move existing files before initialising it."
            )
        marker.write_text(OUTPUT_OWNER_CONTENT, encoding="utf-8")

    for name in ("MP4", "MP3", "SLIDE", "DATA"):
        folder = absolute_root / name
        if folder.is_symlink():
            raise RuntimeError(f"Unsafe Day 3 output directory symlink: {folder}")
        if folder.exists() and not folder.is_dir():
            raise RuntimeError(f"Day 3 managed output path is not a directory: {folder}")
        folder.mkdir(parents=True, exist_ok=True)
        try:
            with tempfile.TemporaryFile(dir=folder):
                pass
        except OSError as error:
            raise RuntimeError(f"Day 3 output directory is not writable: {folder}") from error
        for child in folder.iterdir():
            if child.is_symlink() or not child.is_dir():
                child.unlink()
            else:
                shutil.rmtree(child)


def verify_with_recovery(output_root: Path, rerender: Callable[[tuple[int, str]], None]) -> None:
    try:
        verify_bundle(output_root)
    except SourceChanged as changed:
        print(f"[DAY 3] {changed}. Regenerating GW{changed.target[0]} once from a fresh snapshot.", flush=True)
        rerender(changed.target)
        verify_bundle(output_root, expected_target=changed.target)



def main() -> None:
    parser = argparse.ArgumentParser(description="Reject stale or mismatched Day 3 narration before upload")
    parser.add_argument("--output-root", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--prepare-output", action="store_true")
    mode.add_argument("--rerender-notebook", type=Path)
    arguments = parser.parse_args()
    if arguments.prepare_output:
        prepare_output(arguments.output_root)
        print("Previous Day 3 render outputs cleared")
    elif arguments.rerender_notebook:
        notebook = arguments.rerender_notebook.resolve()

        def rerender(target: tuple[int, str]) -> None:
            if not notebook.is_file():
                raise FileNotFoundError(notebook)
            if RENDER_WORK_ROOT.resolve() != RENDER_WORK_ROOT:
                raise RuntimeError(f"Unsafe Day 3 render work directory: {RENDER_WORK_ROOT}")
            prepare_output(arguments.output_root)
            if RENDER_WORK_ROOT.exists():
                shutil.rmtree(RENDER_WORK_ROOT)
            env = dict(os.environ, DAY3_RECOVERY_GW=str(target[0]), DAY3_RECOVERY_DEADLINE=target[1])
            subprocess.run([sys.executable, "-m", "day3.run_notebook", str(notebook)], check=True, env=env)

        verify_with_recovery(arguments.output_root, rerender)
    else:
        verify_bundle(arguments.output_root.resolve())


if __name__ == "__main__":
    main()
