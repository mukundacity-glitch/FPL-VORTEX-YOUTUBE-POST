from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import sys
import traceback
import types
from pathlib import Path
from typing import Any, Callable

from .catalog import build_catalog, save_catalog
from .controls import (CHIPS, POSITIONS, TASKS, chip_slug, controls_for_chip,
                       request_controls, requested_chips, save_selection, selected_squad)
from .render_qa import close_renderer, verify_exported_visuals
from .forecast_compat import patch_forecast_loader
from .tts_compat import patch_narration_loader
from .masterplan_capture import patch_masterplan_capture


def replace_assignments(source: str, replacements: dict[str, Any]) -> str:
    lines = source.splitlines(keepends=True)
    found: set[str] = set()
    changes = []
    for node in ast.parse(source).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name in replacements:
                if name in found:
                    raise ValueError(f"Ambiguous notebook assignment: {name}")
                found.add(name)
                changes.append((node.lineno - 1, node.end_lineno, f"{name} = {replacements[name]!r}\n"))
    missing = replacements.keys() - found
    if missing:
        raise ValueError("Notebook control contract changed; missing assignments: " + ", ".join(sorted(missing)))
    for start, stop, replacement in reversed(changes):
        lines[start:stop] = [replacement]
    return "".join(lines)


def patch_setup(source: str, controls: dict[str, Any]) -> str:
    source = replace_assignments(source, dict(VX_VIDEO_MODE="Final", VX_CHIPS="Both",
        VX_SELECTION_MODE="Auto", VX_FINAL_FPS=24, VX_RENDER_VIDEOS=True,
        VX_INTRO_PREVIEW_ONLY=False, VX_INCLUDE_POPUPS=True, VX_BACKGROUND_MUSIC_VOLUME=0.03))
    lines = source.splitlines(keepends=True)
    functions = [node for node in ast.parse(source).body
                 if isinstance(node, ast.FunctionDef) and node.name == "configure_outputs"]
    if len(functions) != 1:
        raise ValueError("Notebook configure_outputs contract changed.")
    node = functions[0]
    replacement = '''def configure_outputs():
    root = Path(os.environ["WC_FH_OUTPUT_ROOT"]).resolve()
    work = Path(os.environ["RUNNER_TEMP"]) / "wc-fh-work"
    analysis = root / "analysis"
    for directory in (root / "mp4", root / "data", root / "slide", root / "audio", work, analysis):
        directory.mkdir(parents=True, exist_ok=True)
    return root, work, analysis
'''
    lines[node.lineno - 1:node.end_lineno] = [replacement]
    return "".join(lines)


def polish_narration_cue(text: str) -> str:
    """Only trim stock filler; keep every number, player, fixture and decision."""
    return (text.replace(" Here's how I look at it.", "")
                .replace("Well, before you hit that button, there's something worth considering.",
                         "Before using the chip, consider this.")
                .replace("My calculations put ", "I project ")
                .replace("Now, let's talk captaincy, because over six Gameweeks, getting these decisions right could make a huge difference.",
                         "Captaincy matters across these six Gameweeks."))


def free_hit_cue_text(scenes: list[dict[str, Any]]) -> dict[str, str]:
    """Use the same text for the saved script and for every timed audio cue."""
    texts = {}
    for scene in scenes:
        parts = [cue["narration_text"].strip() for cue in scene["narration_timeline"]]
        if not parts or not all(parts):
            raise ValueError(f"{scene['scene_id']}: Free Hit narration has empty cues")
        texts[scene["scene_id"]] = " ".join(parts)
    return texts


def build_free_hit_scenes(
    build_manifest: Callable[[dict[str, Any]], list[dict[str, Any]]],
    contract: dict[str, Any],
) -> list[dict[str, Any]]:
    scenes = build_manifest(contract)
    for scene in scenes:
        for cue in scene['narration_timeline']:
            cue['narration_text'] = polish_narration_cue(cue['narration_text'])
        if scene["visual_type"] == "fh_squad_plan":
            for cue in scene["narration_timeline"]:
                if cue["type"] == "bench":
                    cue["narration_text"] = cue["narration_text"].removesuffix(
                        " This is substitute cover; his points are separate from the starting-eleven total."
                    )
    texts = free_hit_cue_text(scenes)
    for scene in scenes:
        scene["narration_text"] = texts[scene["scene_id"]]
    return scenes


def sync_wildcard_captaincy(scenes: list[dict[str, Any]], script: list[dict[str, Any]],
                            narration: dict[str, Any]) -> None:
    """Keep the generated captaincy script and its measured cues on the same text."""
    captaincy = [scene for scene in scenes if scene["visual_type"] == "wc_captaincy_final"]
    if len(captaincy) != 1:
        raise ValueError("Wildcard narration requires exactly one captaincy scene")
    scene = captaincy[0]
    scene_id = scene["scene_id"]
    segments = [segment for segment in script if segment["id"] == scene_id]
    sections = [section for section in narration["sections"] if section["slide_id"] == scene_id]
    if len(segments) != 1 or len(sections) != 1:
        raise ValueError(f"{scene_id}: Wildcard captaincy is missing or duplicated in the script or narration sections")
    for cue in scene["narration_timeline"]:
        cue["narration_text"] = polish_narration_cue(cue["narration_text"])
    text = timed_narration(scene)
    scene["narration_text"] = segments[0]["text"] = sections[0]["narration"] = text


def patch_narration_export(source: str) -> str:
    wildcard_anchor = "        for _vx_voice_section in _vx_voice_object['sections']:"
    anchor = "    _vx_voice_path = Path(VX_NARRATION_PATHS[_vx_voice_key])"
    if source.count(anchor) != 1 or source.count(wildcard_anchor) != 1:
        raise ValueError("Notebook narration export contract changed")
    sync_wildcard = """        from wc_fh.run_notebook import sync_wildcard_captaincy
        sync_wildcard_captaincy(_vx_voice_scenes, VX_NARRATION[_vx_voice_key], _vx_voice_object)
"""
    sync = """    if VX_DATA_CONTRACTS[_vx_voice_key]['chip'] == 'freehit':
        from wc_fh.run_notebook import build_free_hit_scenes
        # Use the persisted contract that the renderer reads after preparation.
        _fh_contract = json.loads((VX_ANALYSIS_ROOT / 'freehit_data.json').read_text(encoding='utf-8'))
        _vx_voice_scenes = build_free_hit_scenes(vx_build_manifest, _fh_contract)
        _fh_text = {_fh_scene['scene_id']: _fh_scene['narration_text'] for _fh_scene in _vx_voice_scenes}
        for _fh_segment in VX_NARRATION[_vx_voice_key]:
            _fh_segment['text'] = _fh_text[_fh_segment['id']]
        VX_SCENE_MANIFESTS[_vx_voice_key] = _vx_voice_scenes
"""
    return source.replace(wildcard_anchor, sync_wildcard + wildcard_anchor, 1).replace(anchor, sync + anchor, 1)


def timed_narration(scene: dict[str, Any]) -> str:
    parts = [cue["narration_text"].strip() for cue in scene.get("narration_timeline", [])]
    if not parts or not all(parts):
        raise ValueError(f"{scene['scene_id']} ({scene['title']}): timed narration cues are missing or empty")
    return " ".join(parts)


def validate_render_cues(key: str, script: list[dict[str, Any]], scenes: list[dict[str, Any]],
                         data_hash: str) -> None:
    if not scenes or [segment["id"] for segment in script] != [scene["scene_id"] for scene in scenes]:
        raise ValueError(f"{key}: saved script headers differ from the current ordered scenes")
    for segment, scene in zip(script, scenes):
        label = f"{key}/{scene['scene_id']} ({scene['title']})"
        if scene.get("projection_evidence", {}).get("data_hash") != data_hash:
            raise ValueError(f"{label}: scene data hash does not match the validated render contract")
        spoken = timed_narration(scene).split()
        actual = segment["text"].split()
        if actual != spoken:
            offset = next((i for i, (a, b) in enumerate(zip(actual, spoken)) if a != b),
                          min(len(actual), len(spoken)))
            raise ValueError(
                f"{label}: saved narration differs from timed cues at word {offset + 1} "
                f"(script: {actual[offset:offset + 5]!r}, cues: {spoken[offset:offset + 5]!r})"
            )


def patch_render_inputs(source: str) -> str:
    anchor = """    for _vx_target_key, _vx_plan, _vx_label in _render_targets:
        _vx_scripts=decode_script(VX_NARRATION_PATHS[_vx_target_key].read_text(encoding='utf-8'))
        _vx_scenes={scene['scene_id']:scene for scene in VX_SCENE_MANIFESTS[_vx_target_key]}"""
    free_hit_inputs = """    contract_path=VX_ANALYSIS_ROOT/('wildcard_data.json' if key.startswith('wildcard') else 'freehit_data.json')
    contract=json.loads(contract_path.read_text());vx_validate_contract(contract)
    if contract['chip']=='freehit':vx_validate_freehit(contract)
    vx_assert_current_snapshot(contract)
    script=decode_script(vx_assert_script_contract(VX_NARRATION_PATHS[key],contract))
    manifest_path=VX_ANALYSIS_ROOT/(key+'_scene_manifest.json')
    # Rebuild visuals from persisted data, then apply only explicit saved narration edits.
    scenes=vx_build_manifest(contract)"""
    wildcard_prefix = """    if contract['chip']=='freehit':vx_validate_freehit(contract)
    manifest_path=VX_ANALYSIS_ROOT/(key+'_scene_manifest.json')
"""
    wildcard_inputs = wildcard_prefix + """    # Rebuild visuals from persisted data, then apply only explicit saved narration edits.
    scenes=vx_build_manifest(contract)
    if [s['id'] for s in script]!=[s['scene_id'] for s in scenes]:raise ValueError('TXT scene headers must match the selected chip manifest scenes. Regenerate the script or restore the headers.')"""
    if source.count(anchor) != 1 or source.count(free_hit_inputs) != 1 or source.count(wildcard_inputs) != 1:
        raise ValueError("Notebook Wildcard/Free Hit render input contract changed")
    preflight = """    from wc_fh.run_notebook import build_free_hit_scenes, validate_render_cues
    from copy import deepcopy
    _wc_fh_render_inputs = {}
    for _vx_target_key, _vx_plan, _vx_label in _render_targets:
        _is_free_hit = _vx_target_key.startswith('free_hit')
        _contract_path = VX_ANALYSIS_ROOT / ('freehit_data.json' if _is_free_hit else 'wildcard_data.json')
        _fh_contract = json.loads(_contract_path.read_text(encoding='utf-8'))
        vx_validate_contract(_fh_contract)
        vx_assert_current_snapshot(_fh_contract)
        _script_path = VX_NARRATION_PATHS[_vx_target_key]
        if _is_free_hit:
            vx_validate_freehit(_fh_contract)
            _vx_scripts = decode_script(vx_assert_script_contract(_script_path, _fh_contract))
            _target_scenes = build_free_hit_scenes(vx_build_manifest, _fh_contract)
        else:
            _script_text = _script_path.read_text(encoding='utf-8')
            if '# DATA_HASH: ' + _fh_contract['data_hash'] not in _script_text.splitlines():
                raise ValueError(f"{_vx_target_key}: saved narration data hash does not match the render contract")
            _vx_scripts = decode_script(_script_text)
            VXWC.validate_render_script(VX_NARRATION_OBJECTS[_vx_target_key], _vx_scripts)
            # Cell 13 already validated and synchronized the edited Wildcard scenes.
            _target_scenes = deepcopy(VX_SCENE_MANIFESTS[_vx_target_key])
        validate_render_cues(_vx_target_key, _vx_scripts, _target_scenes, _fh_contract['data_hash'])
        if _is_free_hit:
            for _scene in _target_scenes:
                if _scene['visual_type'] == 'fh_squad_plan':
                    VX_FREEHIT_SUITE.build_squad_data(_scene, _fh_contract)
        _wc_fh_render_inputs[_vx_target_key] = (_contract_path, _fh_contract, _vx_scripts, _target_scenes)
        _vx_scenes = {scene['scene_id']: scene for scene in _target_scenes}"""
    common_inputs = (
        "    contract_path, contract, script, scenes = _wc_fh_render_inputs[key]\n"
        "    manifest_path=VX_ANALYSIS_ROOT/(key+'_scene_manifest.json')"
    )
    return source.replace(anchor, preflight, 1).replace(
        free_hit_inputs, common_inputs, 1
    ).replace(
        wildcard_inputs,
        wildcard_prefix + "    _, _, script, scenes = _wc_fh_render_inputs[key]",
        1,
    )


def patch_render(source: str) -> str:
    tree = ast.parse(source)
    lines = source.splitlines(keepends=True)
    previews = [node for node in tree.body if isinstance(node, ast.If)
                and any(isinstance(child, ast.Call) and isinstance(child.func, ast.Attribute)
                        and isinstance(child.func.value, ast.Name) and child.func.value.id == "VXWV"
                        and child.func.attr == "verify_visuals" for child in ast.walk(node))]
    if len(previews) != 1:
        raise ValueError("Notebook visual preflight contract changed; expected one early Wildcard preview block.")
    node = previews[0]
    replacement = '''if VX_GENERATE_WILDCARD:
    for key in (key for key in VX_DATA_CONTRACTS if key.startswith('wildcard')):
        scenes = VX_SCENE_MANIFESTS[key]
        VXWC.validate_scene_json(VX_WILDCARD_SCENE_JSONS[key])
        VX_WILDCARD_PREVIEW = None
        script_path = VX_NARRATION_PATHS.get(key)
        if script_path is None or not Path(script_path).is_file() or key not in VX_NARRATION_OBJECTS:
            raise RuntimeError(f"{key}: validated Scene-JSON narration is missing; rerun Cells 12 and 13")
        narration = decode_script(Path(script_path).read_text(encoding='utf-8'))
        VXWC.validate_render_script(VX_NARRATION_OBJECTS[key], narration)
        VX_NARRATION[key] = narration
        for scene, segment in zip(scenes, narration):
            scene['narration_text'] = segment['text']
        (VX_ANALYSIS_ROOT / (key + '_scene_manifest.json')).write_text(json.dumps(scenes, indent=2, ensure_ascii=False))
        print(f"{key}: scene data and narration validated; visual QA follows measured audio", flush=True)
'''
    changes = [(node.lineno - 1, node.end_lineno, replacement)]
    for name in ("_vx_render_verified_wildcard", "_vx_render_verified_freehit"):
        functions = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == name]
        if len(functions) != 1:
            raise ValueError(f"Notebook measured-render contract changed: {name}")
        calls = [node for node in ast.walk(functions[0]) if isinstance(node, ast.Call)
                 and isinstance(node.func, ast.Name) and node.func.id == "vx_visual_from_manifest"]
        if len(calls) != 1 or len(calls[0].args) != 4 or calls[0].keywords:
            raise ValueError(f"Notebook visual factory contract changed: {name}")
        call = calls[0]
        argument_sources = [ast.get_source_segment(source, argument) for argument in call.args]
        if any(argument is None for argument in argument_sources):
            raise ValueError(f"Notebook visual factory arguments changed: {name}")
        arguments = ", ".join(argument for argument in argument_sources if argument is not None)
        # The existing factory call is downstream of PCM measurement in both native render functions.
        line = lines[call.lineno - 1]
        expression = ast.get_source_segment(source, call)
        if call.lineno != call.end_lineno or expression is None:
            raise ValueError(f"Notebook visual factory call shape changed: {name}")
        changes.append((call.lineno - 1, call.end_lineno,
                        line.replace(expression, f"_wc_fh_verified_visual(vx_visual_from_manifest, {arguments})", 1)))
    for start, stop, replacement in sorted(changes, reverse=True):
        lines[start:stop] = [replacement]
    return "from wc_fh.render_qa import verified_visual as _wc_fh_verified_visual\n" + "".join(lines)


def prepare_cells(notebook: dict[str, Any], controls: dict[str, Any]) -> list[tuple[int, str, str]]:
    from IPython.core.inputtransformer2 import TransformerManager

    prepared = []
    seen = set()
    transformer = TransformerManager()
    for index, cell in enumerate(notebook.get("cells", [])):
        if cell.get("cell_type") != "code":
            continue
        raw = cell.get("source", "")
        source = "".join(raw) if isinstance(raw, list) else str(raw)
        title = re.search(r"^#@title .*?CELL\s+(\d+[A-Z]?)\s*[-–]", source, re.MULTILINE)
        if not title:
            continue
        label = title.group(1)
        if label == "16":
            continue
        if label == "0":
            source = patch_setup(source, controls)
        if label == "1":
            source = patch_forecast_loader(source)
        if label == "2":
            from .v3.binding import patch
            source = patch(source)
        if label == "4":
            # The shared card adapter accepts record-only models; target_gw is optional.
            # Missing canonical ratings still fail in the original normalizer below.
            old = "if f.get('finished') or tid not in (f['team_h'],f['team_a']):continue"
            new = ("if f.get('finished') or f.get('started') or not f.get('kickoff_time') "
                   "or (f.get('event') or 0) < getattr(fdr,'target_gw',0) or tid not in (f['team_h'],f['team_a']):continue")
            line = next(line for line in source.splitlines() if line.startswith("_VX_MODULE_SOURCE = "))
            module = ast.literal_eval(line.split("=",1)[1].strip())
            if module.count(old) != 1:
                raise ValueError("Unrecognized hero fixture selection")
            source = source.replace(line, "_VX_MODULE_SOURCE = " + repr(module.replace(old, new)))
        if label == "7":
            from .notebook_assets import patch_artwork
            source = patch_artwork(source)
        if label == "11":
            lines = source.splitlines(keepends=True)
            function = next(node for node in ast.parse(source).body
                            if isinstance(node, ast.FunctionDef) and node.name == "vx_static_plan_score")
            position = function.body[0].end_lineno
            lines[position:position] = ['''    fixed = globals().get("_VX_WC_FH_MANUAL_FREEHIT_PLAN")
    if fixed and set(map(int, squad.player_id)) == {player["id"] for player in fixed["squad"]}:
        from wildcard_slide3 import weekly_plan_rows
        return pd.DataFrame(weekly_plan_rows(fixed, squad, gw_scores_source))
''']
            source = "".join(lines)
        if label == "12":
            marker = "\n\n# Reject missing/stale selections"
            if source.count(marker) != 1:
                raise ValueError("The scene-preparation reload contract changed.")
            source = source.replace(marker, "\nfrom wc_fh.manual_plans import install_manual_narration\ninstall_manual_narration()\n" + marker, 1)
        if label == "13":
            from .visuals import style_renderers
            source = style_renderers(source)
            source = patch_narration_export(source)
        if label == "14":
            source = patch_render(source)
            source = patch_render_inputs(source)
            source = patch_narration_loader(source)
            source = patch_masterplan_capture(source)
            # Colab's extra viewer calls .draw() on a Remotion renderer; delivery QA already verifies the 4K exports.
            lines = source.splitlines(keepends=True)
            for node in reversed(ast.parse(source).body):
                if isinstance(node, ast.If):
                    condition = ast.get_source_segment(source, node.test) or ""
                    if "VX_GENERATE_FREEHIT" in condition and "VX_VIDEO_MODE=='Final'" in condition.replace(" ", ""):
                        lines[node.lineno - 1:node.end_lineno] = ["# Colab-only duplicate preview skipped in the headless runner.\n"]
            source = "".join(lines)
        compile(transformer.transform_cell(source), f"wc-fh:cell-{index}", "exec",
                flags=ast.PyCF_ALLOW_TOP_LEVEL_AWAIT)
        prepared.append((index, label, source))
        seen.add(label)
    required = {"0", "1", "2", "8", "10", "11", "12", "13", "14", "15", "17"}
    if required - seen:
        raise ValueError(f"WC/FH notebook is missing required production cells: {sorted(required-seen)}")
    return prepared


def install_colab_compatibility() -> None:
    try:
        import google
    except ModuleNotFoundError as error:
        if error.name != "google":
            raise
        google = types.ModuleType("google")
        google.__path__ = []
        sys.modules["google"] = google

    colab = types.ModuleType("google.colab")
    colab.__path__ = []
    drive = types.ModuleType("google.colab.drive")
    userdata = types.ModuleType("google.colab.userdata")
    output = types.ModuleType("google.colab.output")
    def mount(path: str, **_: Any) -> None:
        (Path(path) / "MyDrive").mkdir(parents=True, exist_ok=True)
    drive.mount = mount
    userdata.get = lambda name: os.environ[name]
    output.enable_custom_widget_manager = lambda: None
    colab.drive, colab.userdata, colab.output = drive, userdata, output
    google.colab = colab
    for module in (colab, drive, userdata, output):
        sys.modules[module.__name__] = module


def catalog_from_namespace(namespace: dict[str, Any]) -> dict[str, Any]:
    squads = {chip: namespace[f"VX_{'WILDCARD' if chip == 'Wildcard' else 'FREEHIT'}_AUTO_SQUAD"]
              .player_id.astype(int).tolist() for chip in CHIPS}
    return build_catalog(namespace["_bootstrap"], namespace["_VX_GW_SCORES"].to_dict("records"),
                         squads, budget=float(namespace["VX_BUDGET"]))


def select_chip(namespace: dict[str, Any], controls: dict[str, Any], catalog: dict[str, Any], root: Path) -> None:
    chips = requested_chips(controls)
    manual = controls["selection"] == "Manual"
    scoped = {chip: controls_for_chip(controls, chip) for chip in chips}
    # Validate both squads before installing either manual plan.
    chosen = {chip: selected_squad(catalog, scoped[chip])[0] for chip in chips} if manual else {}
    namespace.update(VX_CHIPS=controls["chip"], VX_GENERATE_CHIPS=controls["chip"],
        VX_GENERATE_WILDCARD="Wildcard" in chips, VX_GENERATE_FREEHIT="Free Hit" in chips,
        VX_SELECTION_MODE=controls["selection"],
        VX_WILDCARD_SELECTION_MODE=controls["selection"], VX_FREEHIT_SELECTION_MODE=controls["selection"],
        USE_MANUAL_WILDCARD=manual and "Wildcard" in chips, USE_MANUAL_FREEHIT=manual and "Free Hit" in chips,
        VX_MANUAL_SELECTION_SAVED=True, VX_CELL0C_COMPLETE=True)
    if manual:
        players = {player["id"]: player for player in catalog["players"]}
        snapshot: dict[str, Any] = {}
        for chip in chips:
            save_selection(catalog, scoped[chip], root)
            prefix = "WC" if chip == "Wildcard" else "FH"
            for position, count in POSITIONS:
                ids = [player_id for player_id in chosen[chip] if players[player_id]["position"] == position]
                if len(ids) != count:
                    raise ValueError("Incorrect manual position count")
                for index, player_id in enumerate(ids, 1):
                    player = players[player_id]
                    snapshot[f"{prefix}_{position}{index}"] = (
                        f"{player['name']} — ID {player_id} — £{player['price_tenths']/10:.1f}m — "
                        f"{player['scores'][chip]:.2f} xPts")
            snapshot.update({f"{prefix}_CAPTAIN": "", f"{prefix}_VICE": ""})
        namespace["VX_MANUAL_SAVED_VALUES"] = snapshot
        if "VX_WC_ENGINE" in namespace:
            from .manual_plans import build_manual_plan
            for chip in chips:
                build_manual_plan(namespace, chip, chosen[chip])


def validate_delivery(manifest: dict[str, Any], controls: dict[str, Any]) -> None:
    expected = {chip_slug(chip) + "_" + controls["selection"].lower() for chip in requested_chips(controls)}
    if set(manifest) != expected or any(manifest[key].get("mode") != "Final" for key in expected):
        raise RuntimeError("Rendered output does not match the selected chips and selection mode.")


def error_location(error: BaseException) -> str:
    """Return source names and line numbers only: safe for public logs (no message text)."""
    frames = []
    for frame in traceback.extract_tb(error.__traceback__):
        name = Path(frame.filename).name
        if frame.filename.startswith("<ipython-input") or "ipykernel_" in frame.filename:
            name = "cell"
        elif "site-packages" in frame.filename or not re.fullmatch(r"[A-Za-z0-9_]{1,40}\.py", name):
            continue
        if name != "interactiveshell.py" and frame.lineno:
            frames.append(f"{name}:{frame.lineno}")
    return "".join(f" {item}" for item in frames[-4:])


def execute(notebook_path: Path, *, validate_only: bool = False) -> None:
    controls = request_controls()
    notebook_bytes = notebook_path.read_bytes()
    cells = prepare_cells(json.loads(notebook_bytes), controls)
    print(f"WC- FH preflight: {len(cells)} cells compile; Final / 3840×2160 / 24fps", flush=True)
    if validate_only:
        return
    from IPython.core.interactiveshell import InteractiveShell
    from .drive_io import output_root

    root = output_root()
    root.mkdir(parents=True, exist_ok=True)
    install_colab_compatibility()
    shell = InteractiveShell.instance()
    shell.autoawait = True
    shell.user_ns.update(__name__="__main__", __file__=str(notebook_path))
    run_metadata = dict(notebook_sha256=hashlib.sha256(notebook_bytes).hexdigest(),
                        chip=controls["chip"], selection=controls["selection"], mode="Final")
    (root / "source.json").write_text(json.dumps(run_metadata, indent=2))
    def run_cell(index: int, label: str, source: str) -> None:
        print(f"\n▶ WC- FH CELL {label} (notebook index {index})", flush=True)
        diagnostic = os.getenv("WC_FH_CHECKPOINT")
        if diagnostic:
            Path(diagnostic).write_text(f"Cell {label}", encoding="ascii")
        result = shell.run_cell(source, store_history=False, silent=False)
        error = result.error_before_exec or result.error_in_exec
        if error is not None:
            if diagnostic:
                category = type(error).__name__
                if category not in {"NameError", "KeyError", "AttributeError", "TypeError", "ValueError",
                                    "RuntimeError", "ImportError", "ModuleNotFoundError", "HTTPError",
                                    "TimeoutError", "FileNotFoundError", "PermissionError", "OSError"}:
                    category = "Exception"
                Path(diagnostic).write_text(f"Cell {label} {category}{error_location(error)}", encoding="ascii")
            (root / "runtime_error.txt").write_text("".join(traceback.format_exception(error)), encoding="utf-8")
            raise RuntimeError(f"WC- FH cell {label} failed") from error
    try:
        for index, label, source in cells:
            run_cell(index, label, source)
            if label == "0":
                if shell.user_ns["VX_VIDEO_MODE"] != "Final" or shell.user_ns["VX_VIDEO_PROFILE"]["height"] != 2160:
                    raise RuntimeError("WC- FH only permits Final 4K rendering.")
            if label == "11":
                catalog = catalog_from_namespace(shell.user_ns)
                save_catalog(catalog, root / "picker")
                if controls["task"] == TASKS[1]:
                    print("WC- FH: refreshed both player lists and live-cost picker; no video upload requested.")
                    return
                select_chip(shell.user_ns, controls, catalog, root)
                run_cell(index, label, source)
                if controls["selection"] == "Auto":
                    squads = {chip: shell.user_ns[f"VX_{'WILDCARD' if chip == 'Wildcard' else 'FREEHIT'}_AUTO_SQUAD"]
                              .player_id.astype(int).tolist() for chip in requested_chips(controls)}
                    actual = build_catalog(shell.user_ns["_bootstrap"], shell.user_ns["_VX_GW_SCORES"].to_dict("records"),
                                           squads, budget=float(shell.user_ns["VX_BUDGET"]))
                    for chip in requested_chips(controls):
                        save_selection(actual, controls_for_chip(controls, chip), root)
        manifest = json.loads((root / "delivery_manifest.json").read_text(encoding="utf-8"))
        validate_delivery(manifest, controls)
        verify_exported_visuals(root, manifest)
        print(f"WC- FH: verified {controls['chip']} / {controls['selection']} / Final 4K", flush=True)
    finally:
        active_error = sys.exc_info()[1]
        try:
            close_renderer(shell.user_ns)
        except Exception:
            if active_error is None:
                raise
            traceback.print_exc()


def main() -> None:
    parser = argparse.ArgumentParser(description="Execute the existing WC/FH notebook headlessly in Final mode.")
    parser.add_argument("notebook", type=Path)
    parser.add_argument("--validate-only", action="store_true")
    args = parser.parse_args()
    execute(args.notebook.resolve(), validate_only=args.validate_only)


if __name__ == "__main__":
    main()

