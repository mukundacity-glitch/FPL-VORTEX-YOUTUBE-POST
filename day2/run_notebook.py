from __future__ import annotations

import argparse
import asyncio
import ast
import collections
import hashlib
import json
import re
import os
import sys
from pathlib import Path

import edge_tts
from edge_tts import constants as edge_constants
from IPython.core.interactiveshell import InteractiveShell

from .voice import INTRO_PROFILE, PROFILE, VOICE

from . import shared
from .visuals import install_visual_polish
from .player_images import install_player_images, patch_player_images


LEGACY_ROOT = "/content/drive/MyDrive"
QUALITY_PATTERN = re.compile(
    r'(?m)^MP4_QUALITY\s*=\s*["\'](?:DRAFT|FINAL)["\'](?P<suffix>[^\n]*)$'
)


def _configure_edge_transport() -> None:
    if edge_tts.__version__ != "7.3.1" or not edge_constants.SEC_MS_GEC_VERSION.startswith("2-"):
        raise RuntimeError("Day 2 Edge transport requires the tested edge-tts 7.3.1 v2 client")
    print("[DAY 2] Edge v2 speech transport ready")



async def _verify_edge_ryan(profile: dict) -> None:
    audio_bytes = 0
    word_count = 0
    previous_offset = -1
    try:
        async for chunk in edge_tts.Communicate(
            "Welcome to FPL Vortex. Read the game early.",
            **profile,
            boundary="WordBoundary",
            connect_timeout=10,
            receive_timeout=20,
        ).stream():
            if chunk["type"] == "audio":
                audio_bytes += len(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                offset = int(chunk["offset"])
                if offset < 0 or offset < previous_offset or int(chunk["duration"]) <= 0:
                    raise RuntimeError("Invalid Ryan word-boundary timing")
                previous_offset = offset
                word_count += 1
    except Exception as error:
        raise RuntimeError(
            f"Day 2 Edge Ryan preflight failed: {type(error).__name__}; "
            "no narration or provider fallback was used"
        ) from error
    if audio_bytes <= 0 or word_count <= 0:
        raise RuntimeError("Day 2 Edge Ryan preflight returned no audio or word timing")
    print(f"[DAY 2] Edge Ryan preflight: PASS ({audio_bytes} audio bytes, {word_count} words)")


def _cell_source(cell: dict) -> str:
    source = cell.get("source", [])
    return "".join(source) if isinstance(source, list) else str(source)


def _set_cell_source(cell: dict, source: str) -> None:
    cell["source"] = source.splitlines(keepends=True)


DAY2_EO_EXPOSURE_TRAP_V2 = "DAY2_EO_EXPOSURE_TRAP_V2"
_EO_TRAP_TERMS = ("MODEL", "EO", "OWNERSHIP", "EXPOSURE", "TRAP")
_EO_TRAP_PROTECTED = (
    "FPL_VORTEX_DAY2_FINAL.MP4",
    "FFMPEG",
    "PLAYWRIGHT",
    "INTERACTIVESHELL",
    "WRITE_FFCONCAT",
)


def _eo_trap_add_contract(source: str):
    tree = ast.parse(source, filename="DAY2_FINAL.ipynb::eo-exposure-target")
    calls = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = (
            func.id if isinstance(func, ast.Name)
            else func.attr if isinstance(func, ast.Attribute)
            else ""
        )
        if name != "add" or len(node.args) < 4:
            continue
        if not (
            isinstance(node.args[0], ast.Constant)
            and isinstance(node.args[0].value, str)
            and isinstance(node.args[1], ast.Constant)
            and isinstance(node.args[1].value, str)
        ):
            continue
        calls.append(node)
    if not calls:
        return None
    call = max(
        calls,
        key=lambda node: (
            getattr(node, "end_lineno", node.lineno),
            getattr(node, "end_col_offset", 0),
        ),
    )
    payload_keys = []
    if isinstance(call.args[3], ast.Dict):
        for key in call.args[3].keys:
            if isinstance(key, ast.Constant) and isinstance(key.value, str):
                payload_keys.append(key.value)
    return {
        "section_id": call.args[0].value,
        "template": call.args[1].value,
        "payload_keys": payload_keys,
        "start_line": call.lineno,
        "end_line": getattr(call, "end_lineno", call.lineno),
    }


def _make_eo_exposure_notebook_block(indent: str, section_id: str, fallback_template: str):
    block = r'''
# __VX_EO_TRAP_V2_BEGIN__
import html as _vx_html_lib
import inspect as _vx_inspect
import math as _vx_math

def _vx_num(value):
    if value is None:
        return None
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        return float(value) if _vx_math.isfinite(float(value)) else None
    text = str(value).strip().replace(",", "")
    if not text:
        return None
    try:
        cleaned = text.replace("%", "")
        return float(cleaned)
    except (TypeError, ValueError):
        return None

def _vx_pick(d, *names):
    if not isinstance(d, dict):
        return None
    lowered = {str(k).strip().lower(): v for k, v in d.items()}
    for name in names:
        key = str(name).strip().lower()
        if key in lowered and lowered[key] not in ("", None):
            return lowered[key]
    return None

def _vx_nested_pick(d, *names):
    if not isinstance(d, dict):
        return None
    direct = _vx_pick(d, *names)
    if direct not in ("", None):
        return direct
    for key in ("fixture", "next_fixture", "next", "opponent", "team", "profile", "stats"):
        child = d.get(key)
        if isinstance(child, dict):
            direct = _vx_pick(child, *names)
            if direct not in ("", None):
                return direct
    return None

def _vx_name(row):
    value = _vx_pick(row, "name", "player_name", "web_name", "full_name", "player")
    return str(value).strip() if value not in (None, "") else ""

def _vx_photo(row):
    resolver = globals().get("vx_player_visual")
    if callable(resolver):
        return str(resolver(row).get("src") or "")
    value = _vx_pick(row, "photo", "photo_url", "image", "image_url", "headshot", "portrait", "player_image")
    return str(value).strip() if value not in (None, "") else ""

def _vx_own(row):
    return _vx_num(_vx_nested_pick(
        row,
        "ownership", "selected_by_percent", "selected_by", "own_pct",
        "ownership_pct", "ownership_percent", "sel_by_percent"
    ))

def _vx_eo(row):
    return _vx_num(_vx_nested_pick(
        row,
        "effective_ownership", "effective_ownership_pct", "effective_ownership_percent",
        "eo", "effective_own", "eo_pct"
    ))

def _vx_minutes(row):
    return _vx_num(_vx_nested_pick(
        row,
        "expected_minutes", "predicted_minutes", "xmins", "expected_mins",
        "minutes_expected", "mins", "minutes"
    ))

def _vx_fdr(row):
    return _vx_num(_vx_nested_pick(
        row,
        "fixture_rating", "fdr", "next_fdr", "fixture_difficulty", "difficulty"
    ))

def _vx_projection(row):
    return _vx_num(_vx_nested_pick(
        row,
        "projection", "projected_points", "projected_pts", "proj", "predicted_points",
        "expected_points", "xpts", "points_projection"
    ))

def _vx_xgi(row):
    return _vx_num(_vx_nested_pick(
        row,
        "xgi", "xgi_trend", "xGI", "expected_goal_involvement",
        "expected_goal_involvement_trend", "expected_goal_involvement_per90"
    ))

def _vx_transfers(row):
    return _vx_num(_vx_nested_pick(
        row,
        "transfers_in", "transfer_in", "transfers", "rising", "net_transfers",
        "transfer_delta", "ownership_change"
    ))

def _vx_role(row):
    value = _vx_nested_pick(
        row,
        "role", "position_role", "attacking_role", "set_pieces",
        "penalties", "corners", "role_description", "position"
    )
    return str(value).strip() if value not in (None, "") else ""

def _vx_warning(row):
    value = _vx_nested_pick(
        row,
        "role_concern", "minutes_risk", "warning", "status", "flag",
        "rotation_risk", "risk", "concern"
    )
    return str(value).strip() if value not in (None, "") else ""

def _vx_fixture(row):
    fixture = _vx_pick(row, "fixture", "next_fixture")
    if isinstance(fixture, dict):
        opp = _vx_pick(fixture, "opponent", "opp", "team", "name", "short_name")
        fdr = _vx_num(_vx_pick(fixture, "fdr", "difficulty", "rating"))
        if opp or fdr is not None:
            return (str(opp or "").strip(), fdr)
    if isinstance(fixture, (list, tuple)) and fixture:
        first = fixture[0]
        if isinstance(first, dict):
            opp = _vx_pick(first, "opponent", "opp", "team", "name", "short_name")
            fdr = _vx_num(_vx_pick(first, "fdr", "difficulty", "rating"))
            if opp or fdr is not None:
                return (str(opp or "").strip(), fdr)
    opp = _vx_pick(row, "opponent", "opp", "next_opponent", "next_team")
    fdr = _vx_fdr(row)
    return (str(opp or "").strip(), fdr)

def _vx_percentile(values, value, higher=True):
    nums = [x for x in values if x is not None]
    if value is None or not nums:
        return 0.5
    if len(nums) == 1:
        return 1.0
    if higher:
        below = sum(1 for x in nums if x < value)
    else:
        below = sum(1 for x in nums if x > value)
    return below / max(1, len(nums) - 1)

def _vx_case_score(item, all_items):
    minutes = _vx_percentile([x["minutes"] for x in all_items], item["minutes"], True)
    fdr = _vx_percentile([x["fdr"] for x in all_items], item["fdr"], False) if item["fdr"] is not None else 0.5
    proj_vals = [x["projection"] for x in all_items if x["projection"] is not None]
    xgi_vals = [x["xgi"] for x in all_items if x["xgi"] is not None]
    proj = _vx_percentile(proj_vals, item["projection"], True) if item["projection"] is not None and proj_vals else 0.5
    xgi = _vx_percentile(xgi_vals, item["xgi"], True) if item["xgi"] is not None and xgi_vals else 0.5
    output = (proj + xgi) / 2.0
    role_text = (item["role"] + " " + item["warning"]).lower()
    role_security = 0.75 if item["warning"] == "" else 0.25
    if any(token in role_text for token in ("secure", "starter", "nailed", "penalty", "set piece", "striker", "advanced")):
        role_security = max(role_security, 0.9)
    if any(token in role_text for token in ("rotation", "doubt", "bench", "suspended", "injur", "uncertain")):
        role_security = min(role_security, 0.2)
    return (
        0.28 * minutes
        + 0.16 * fdr
        + 0.24 * output
        + 0.12 * role_security
        + 0.20 * proj
    )

def _vx_prepare_players():
    candidate_lists = []
    preferred_names = ("player", "players", "fpl", "data", "model", "eo", "ownership")
    for var_name, value in list(globals().items()):
        dicts = []
        if isinstance(value, (list, tuple)) and len(value) >= 3:
            dicts = [x for x in value if isinstance(x, dict)]
        elif isinstance(value, dict) and len(value) >= 3:
            dict_values = list(value.values())
            if dict_values and all(isinstance(x, dict) for x in dict_values[: min(20, len(dict_values))]):
                dicts = dict_values
        elif hasattr(value, "to_dict") and callable(getattr(value, "to_dict", None)):
            try:
                candidate = value.to_dict("records")
                if isinstance(candidate, list):
                    dicts = [x for x in candidate if isinstance(x, dict)]
            except Exception:
                dicts = []
        if len(dicts) < 3:
            continue
        score = 0
        lname = str(var_name).lower()
        score += 3 if any(token in lname for token in preferred_names) else 0
        sample = dicts[: min(12, len(dicts))]
        keys = set()
        for row in sample:
            keys.update(str(k).lower() for k in row.keys())
        score += 3 if any(k in keys for k in ("name", "web_name", "player", "player_name")) else 0
        score += 2 if any(k in keys for k in ("eo", "effective_ownership", "ownership", "selected_by_percent")) else 0
        score += 2 if any(k in keys for k in ("expected_minutes", "predicted_minutes", "xmins", "minutes")) else 0
        score += 1 if any(k in keys for k in ("projection", "projected_points", "proj", "xgi", "xgi_trend")) else 0
        candidate_lists.append((score, len(dicts), var_name, dicts))
    if not candidate_lists:
        return []
    _, _, _, rows = max(candidate_lists, key=lambda x: (x[0], x[1], str(x[2])))
    prepared = []
    for row in rows:
        name = _vx_name(row)
        if not name:
            continue
        item = {
            "row": row,
            "name": name,
            "photo": _vx_photo(row),
            "own": _vx_own(row),
            "eo": _vx_eo(row),
            "minutes": _vx_minutes(row),
            "fdr": _vx_fdr(row),
            "projection": _vx_projection(row),
            "xgi": _vx_xgi(row),
            "transfers": _vx_transfers(row),
            "role": _vx_role(row),
            "warning": _vx_warning(row),
        }
        metric_count = sum(
            value is not None
            for value in (
                item["own"], item["eo"], item["minutes"],
                item["fdr"], item["projection"], item["xgi"]
            )
        )
        if metric_count >= 2:
            prepared.append(item)
    return prepared

def _vx_select(players):
    if len(players) < 3:
        raise RuntimeError("EO & Exposure Trap requires at least three player rows from the existing FPL data source")

    for item in players:
        item["case"] = _vx_case_score(item, players)

    eo_values = [x["eo"] for x in players if x["eo"] is not None]
    own_values = [x["own"] for x in players if x["own"] is not None]
    mins_values = [x["minutes"] for x in players if x["minutes"] is not None]
    fdr_values = [x["fdr"] for x in players if x["fdr"] is not None]

    transfers_values = [x["transfers"] for x in players if x["transfers"] is not None]

    def pressure(item):
        eo = _vx_percentile(eo_values, item["eo"], True) if eo_values and item["eo"] is not None else 0.5
        own = _vx_percentile(own_values, item["own"], True) if own_values and item["own"] is not None else 0.5
        transfers = _vx_percentile(transfers_values, item["transfers"], True) if transfers_values and item["transfers"] is not None else 0.5
        return max(eo, own, transfers)

    def minutes(item):
        return _vx_percentile(mins_values, item["minutes"], True) if mins_values and item["minutes"] is not None else 0.5

    def fixture(item):
        return _vx_percentile(fdr_values, item["fdr"], False) if fdr_values and item["fdr"] is not None else 0.5

    def risk(item):
        m = 1.0 - minutes(item)
        f = 1.0 - fixture(item)
        warning = item["warning"].lower()
        role_risk = 1.0 if any(t in warning for t in ("rotation", "doubt", "bench", "uncertain", "suspended", "injur")) else 0.0
        low_output = 1.0 - item["case"]
        return 0.35 * m + 0.20 * f + 0.20 * role_risk + 0.25 * low_output

    used = set()

    protect_pool = sorted(
        players,
        key=lambda x: (
            0.40 * pressure(x)
            + 0.60 * x["case"]
            + 0.05 * fixture(x)
        ),
        reverse=True,
    )
    protect = next(
        (x for x in protect_pool if pressure(x) >= 0.55 and x["case"] >= 0.55),
        protect_pool[0],
    )
    used.add(protect["name"])

    attack_pool = sorted(
        [x for x in players if x["name"] not in used],
        key=lambda x: (
            0.28 * (1.0 - pressure(x))
            + 0.57 * x["case"]
            + 0.15 * fixture(x)
        ),
        reverse=True,
    )
    attack = next(
        (x for x in attack_pool if pressure(x) <= 0.65 and x["case"] >= 0.55),
        attack_pool[0] if attack_pool else protect_pool[1],
    )
    used.add(attack["name"])

    avoid_pool = sorted(
        [x for x in players if x["name"] not in used],
        key=lambda x: (
            0.34 * pressure(x)
            + 0.36 * risk(x)
            + 0.30 * (1.0 - x["case"])
        ),
        reverse=True,
    )
    avoid = next(
        (x for x in avoid_pool if pressure(x) >= 0.45 and risk(x) >= 0.45),
        avoid_pool[0] if avoid_pool else protect_pool[-1],
    )
    return protect, attack, avoid

def _vx_fmt_pct(value):
    if value is None:
        return "—"
    return f"{value:.1f}%"

def _vx_fmt_num(value):
    if value is None:
        return "—"
    return f"{value:.2f}".rstrip("0").rstrip(".")

def _vx_fixture_label(item):
    opp, fdr = _vx_fixture(item["row"])
    if opp and fdr is not None:
        return f"{opp} · FDR {_vx_fmt_num(fdr)}"
    if opp:
        return opp
    if fdr is not None:
        return f"FDR {_vx_fmt_num(fdr)}"
    return "Fixture data"

def _vx_role_label(item, fallback):
    role = item["role"] or ""
    if role:
        return role
    if item["warning"]:
        return item["warning"]
    return fallback

def _vx_metric_lines(item, verdict):
    fixture = _vx_fixture_label(item)
    role = _vx_role_label(item, "Role data")
    if verdict == "Protect":
        lines = [
            ("EO", _vx_fmt_pct(item["eo"])),
            ("Expected minutes", _vx_fmt_num(item["minutes"])),
            ("Fixture", fixture),
            ("Role", role),
            ("Projection", _vx_fmt_num(item["projection"])),
        ]
    elif verdict == "Attack":
        own = item["own"] if item["own"] is not None else item["eo"]
        xgi = item["xgi"] if item["xgi"] is not None else item["projection"]
        lines = [
            ("Ownership", _vx_fmt_pct(own)),
            ("Expected minutes", _vx_fmt_num(item["minutes"])),
            ("Fixture", fixture),
            ("Role", role),
            ("xGI trend", _vx_fmt_num(xgi)),
        ]
    else:
        lines = [
            ("EO", _vx_fmt_pct(item["eo"])),
            ("Expected minutes", _vx_fmt_num(item["minutes"])),
            ("Fixture", fixture),
            ("Role concern", item["warning"] or role),
            ("Projection", _vx_fmt_num(item["projection"])),
        ]
    return lines

def _vx_card_copy(verdict, item):
    if verdict == "Protect":
        return "Own because the case is strong"
    if verdict == "Attack":
        return "Attack with evidence, not hope"
    return "Do not chase the crowd"

def _vx_card_html(verdict, label, item, index):
    portrait = item["photo"]
    safe_name = _vx_html_lib.escape(item["name"])
    if portrait:
        safe_photo = _vx_html_lib.escape(portrait, quote=True)
        visual = f'<img src="{safe_photo}" alt="{safe_name}" style="width:100%;height:100%;object-fit:cover;display:block;border-radius:18px 18px 0 0;">'
    else:
        visual = f'<div style="width:100%;height:100%;display:flex;align-items:center;justify-content:center;font-size:56px;font-weight:800;letter-spacing:-2px;">{_vx_html_lib.escape(item["name"][:2].upper())}</div>'

    accents = {
        "Protect": ("#2f7d5a", "#14392d"),
        "Attack": ("#3c83a8", "#173042"),
        "Avoid": ("#b56d39", "#402515"),
    }
    accent, accent_soft = accents[verdict]
    metric_html = "".join(
        f'<div style="display:flex;justify-content:space-between;align-items:center;gap:12px;padding:7px 0;border-bottom:1px solid rgba(255,255,255,.10);font-size:17px;line-height:1.18;">'
        f'<span style="opacity:.70;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">{_vx_html_lib.escape(str(k))}</span>'
        f'<strong style="font-size:18px;font-weight:750;text-align:right;white-space:nowrap;">{_vx_html_lib.escape(str(v))}</strong></div>'
        for k, v in _vx_metric_lines(item, verdict)
    )
    fixture = _vx_fixture_label(item)
    support = (
        f"{'High effective ownership' if verdict == 'Protect' else 'Lower ownership' if verdict == 'Attack' else 'Popular ownership or rising activity'} · "
        f"{'strong minutes and case' if verdict == 'Protect' else 'real upside case' if verdict == 'Attack' else 'evidence weaker than the pressure'}"
    )
    delay = "5.2s" if index == 0 else "5.7s" if index == 1 else "6.2s"
    transform = "translateX(-24px)" if index == 0 else "translateY(24px)" if index == 1 else "translateX(24px)"
    eo_value = item["eo"] if item["eo"] is not None else item["own"]
    try:
        eo_width = max(0, min(100, float(eo_value or 0)))
    except (TypeError, ValueError):
        eo_width = 0
    return f"""
<div style="flex:1 1 0;min-width:0;height:100%;display:flex;flex-direction:column;box-sizing:border-box;border:1px solid {accent};border-radius:20px;background:linear-gradient(180deg,{accent_soft} 0%,rgba(10,16,22,.92) 28%,rgba(8,12,18,.97) 100%);overflow:hidden;opacity:0;transform:{transform};animation:vxCardIn .55s cubic-bezier(.22,.61,.36,1) {delay} both;">
  <div style="height:148px;flex:0 0 148px;position:relative;overflow:hidden;background:rgba(255,255,255,.03);">
    {visual}
    <div style="position:absolute;top:12px;left:12px;background:{accent};padding:6px 10px;border-radius:999px;font-size:13px;font-weight:800;letter-spacing:.8px;">{label}</div>
  </div>
  <div style="padding:15px 17px 16px;display:flex;flex-direction:column;gap:10px;min-height:0;flex:1;box-sizing:border-box;">
    <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;">
      <div style="font-size:26px;line-height:1;font-weight:900;letter-spacing:-.7px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">{safe_name}</div>
      <div style="font-size:12px;text-transform:uppercase;letter-spacing:1px;opacity:.58;white-space:nowrap;">{_vx_html_lib.escape(verdict)}</div>
    </div>
    <div style="height:7px;border-radius:99px;background:rgba(255,255,255,.10);overflow:hidden;">
      <div style="height:100%;width:0;background:{accent};border-radius:99px;--vx-w:{eo_width:.1f}%;animation:vxGrow .70s cubic-bezier(.22,.61,.36,1) 8.05s both;"></div>
    </div>
    <div style="min-height:0;overflow:hidden;">{metric_html}</div>
    <div style="font-size:14px;line-height:1.25;opacity:.72;min-height:35px;">{_vx_html_lib.escape(support)}</div>
    <div style="margin-top:auto;padding:9px 11px;border-radius:12px;background:rgba(255,255,255,.055);font-size:15px;font-weight:800;line-height:1.15;text-align:center;letter-spacing:.1px;opacity:0;transform:translateY(6px);animation:vxVerdict .4s ease 11.1s both;">{_vx_html_lib.escape(_vx_card_copy(verdict,item))}</div>
  </div>
</div>"""

def _vx_build_html(gw, protect, attack, avoid, inherited_style=""):
    cards = (
        _vx_card_html("Protect", "EO SHIELD", protect, 0)
        + _vx_card_html("Attack", "CALCULATED DIFFERENTIAL", attack, 1)
        + _vx_card_html("Avoid", "EXPOSURE TRAP", avoid, 2)
    )
    subtitle = "Where rank is protected, where upside is created, and where the crowd is wrong."
    takeaway = "Ownership tells you the risk. Minutes, role, fixture, and projection tell you the decision."
    lock = "Protect the floor. Attack the ceiling. Avoid the noise."
    css = f"""
@keyframes vxFadeUp {{ from {{ opacity:0; transform:translateY(12px); }} to {{ opacity:1; transform:translateY(0); }} }}
@keyframes vxCardIn {{ from {{ opacity:0; }} to {{ opacity:1; }} }}
@keyframes vxGrow {{ from {{ width:0; }} to {{ width:var(--vx-w); }} }}
@keyframes vxVerdict {{ from {{ opacity:0; transform:translateY(6px) scale(.98); }} to {{ opacity:1; transform:translateY(0) scale(1); }} }}
@keyframes vxMetrics {{ from {{ opacity:.15; transform:translateY(7px); }} to {{ opacity:1; transform:translateY(0); }} }}
"""
    return f"""
<div style="width:100%;height:100%;box-sizing:border-box;display:flex;flex-direction:column;gap:11px;padding:4px 4px 6px;overflow:hidden;font-family:inherit;color:inherit;">
  <div style="animation:vxFadeUp .45s ease 0s both;font-size:45px;line-height:.98;font-weight:950;letter-spacing:-1.8px;white-space:nowrap;">EO &amp; Exposure Trap</div>
  <div style="animation:vxFadeUp .45s ease .75s both;font-size:21px;line-height:1.18;font-weight:650;opacity:.83;max-width:95%;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">{_vx_html_lib.escape(subtitle)}</div>
  <div style="animation:vxFadeUp .45s ease 2.3s both;display:flex;align-items:center;gap:14px;height:34px;flex:0 0 34px;">
    <div style="font-size:13px;letter-spacing:1.1px;font-weight:800;opacity:.6;white-space:nowrap;">OWNERSHIP PRESSURE</div>
    <div style="height:8px;flex:1;border-radius:99px;background:rgba(255,255,255,.10);overflow:hidden;">
      <div style="width:0;height:100%;border-radius:99px;background:rgba(255,255,255,.72);animation:vxGrow .9s cubic-bezier(.22,.61,.36,1) 3.1s both;--vx-w:86%;"></div>
    </div>
    <div style="font-size:16px;font-weight:900;white-space:nowrap;">EO → DECISION</div>
  </div>
  <div style="display:flex;gap:13px;flex:1;min-height:0;overflow:hidden;">{cards}</div>
  <div style="display:flex;gap:12px;align-items:stretch;min-height:78px;flex:0 0 78px;">
    <div style="flex:1 1 0;min-width:0;display:flex;align-items:center;padding:12px 15px;border-radius:16px;background:rgba(255,255,255,.055);border:1px solid rgba(255,255,255,.10);font-size:18px;line-height:1.16;font-weight:760;opacity:0;animation:vxFadeUp .45s ease 12.9s both;">{_vx_html_lib.escape(takeaway)}</div>
    <div style="flex:0 0 31%;min-width:0;display:flex;align-items:center;justify-content:center;padding:10px 14px;border-radius:16px;background:rgba(255,255,255,.08);font-size:20px;line-height:1.08;font-weight:900;text-align:center;letter-spacing:-.2px;opacity:0;animation:vxFadeUp .45s ease 13.35s both;">{_vx_html_lib.escape(lock)}</div>
  </div>
</div>
<style>{css}{inherited_style}</style>
"""

def _vx_template_registry():
    candidates = []
    for name, value in list(globals().items()):
        if not isinstance(value, dict) or len(value) < 2:
            continue
        lname = str(name).lower()
        key_text = " ".join(str(k) for k in value.keys()).lower()
        value_text = " ".join(str(v)[:300] for v in value.values() if isinstance(v, str)).lower()
        score = 0
        score += 4 if "template" in lname else 0
        score += 3 if "ownership" in key_text or "pressure" in key_text else 0
        score += 2 if "ownership pressure" in value_text else 0
        if score:
            candidates.append((score, value))
    return max(candidates, key=lambda x: x[0])[1] if candidates else None

def _vx_ownership_template(registry):
    if not isinstance(registry, dict):
        return None, None
    ranked = []
    for key, value in registry.items():
        text_key = str(key).lower()
        text_value = str(value)[:4000].lower() if isinstance(value, str) else ""
        score = 0
        score += 4 if "ownership" in text_key else 0
        score += 4 if "pressure" in text_key else 0
        score += 5 if "ownership pressure" in text_value else 0
        if score:
            ranked.append((score, key, value))
    if not ranked:
        return None, None
    _, key, value = max(ranked, key=lambda x: x[0])
    return key, value

def _vx_register_template(html_body, fallback_template):
    registry = _vx_template_registry()
    key = "__EO_EXPOSURE_TRAP_V2__"
    if registry is None:
        return fallback_template
    _, base = _vx_ownership_template(registry)
    if isinstance(base, str):
        placeholder = None
        for token in ("{content}", "{body}", "{html}", "{main}", "{inner}", "{{content}}", "{{body}}", "{{html}}", "{{main}}", "{{inner}}"):
            if token in base:
                placeholder = token
                break
        if placeholder:
            replacement = "{html}" if not placeholder.startswith("{{") else "{{html}}"
            registry[key] = base.replace(placeholder, replacement, 1)
        else:
            styles = ""
            style_blocks = __import__("re").findall(r"<style[^>]*>.*?</style>", base, flags=__import__("re").S | __import__("re").I)
            if style_blocks:
                styles = "".join(style_blocks)
            registry[key] = f"<div style=\"width:100%;height:100%;overflow:hidden;\">{{html}}</div>{styles}"
    elif callable(base):
        def _vx_dynamic_template(*args, **kwargs):
            return html_body
        registry[key] = _vx_dynamic_template
    else:
        registry[key] = "<div style=\"width:100%;height:100%;overflow:hidden;\">{html}</div>"
    return key

_vx_players = _vx_prepare_players()
_vx_protect, _vx_attack, _vx_avoid = _vx_select(_vx_players)
_vx_gw = 0
for _vx_gw_name in ("GW0", "GW", "NEXT_GW", "TARGET_GW", "CURRENT_GW", "GW_NUM"):
    try:
        _vx_candidate = int(globals().get(_vx_gw_name) or 0)
        if _vx_candidate > 0:
            _vx_gw = _vx_candidate
            break
    except (TypeError, ValueError):
        pass

_vx_html = _vx_build_html(_vx_gw, _vx_protect, _vx_attack, _vx_avoid)
_vx_template_key = _vx_register_template(_vx_html, __FALLBACK_TEMPLATE__)

b = SB()
if hasattr(b, "pause") and callable(getattr(b, "pause")):
    b.pause(14.0)
elif hasattr(b, "wait") and callable(getattr(b, "wait")):
    b.wait(14.0)

b.s("Now we come to the final EO and exposure check.")
b.s("This is where ownership becomes a decision, not just a number.")
b.s("The question is simple: is the rank pressure justified by the player’s actual case?")
b.s("We are looking at three outcomes: Protect, Attack, and Avoid.")
b.s(f"First is the EO Shield: {_vx_protect['name']}.")
b.s("Their effective ownership creates real rank pressure, but the ownership is justified. Expected minutes are strong, the role is secure, the fixture offers a clear route to points, and the projection supports both the price and the popularity.")
b.s("This is a player I would rather own than hope fails.")
b.s(f"Next is the Calculated Differential: {_vx_attack['name']}.")
b.s("The ownership is lower, but the opportunity is real. The minutes are there, the role creates attacking potential, the fixture gives them upside, and the underlying numbers support a genuine route to returns.")
b.s("This is not a random punt. It is a controlled way to gain rank without turning the whole squad into a gamble.")
b.s(f"Finally, the Exposure Trap: {_vx_avoid['name']}.")
b.s("The ownership or transfer activity may make this player difficult to ignore, but the case underneath is weaker. Minutes may be uncertain, the role may have changed, the fixture may be difficult, or the recent returns may not be sustainable.")
b.s("That does not mean the player cannot return. It means the evidence does not support bringing them in simply because the crowd is moving.")
b.s("So the final rule is simple.")
b.s("Protect yourself from justified ownership.")
b.s("Attack through one strong, evidence-backed differential.")
b.s("Avoid exposure when ownership is running ahead of the player’s actual case.")
b.s("Ownership tells you the risk.")
b.s("Minutes, role, fixture, and projection tell you the decision.")
b.s("Protect the floor. Attack the ceiling. Avoid the noise.")

_final_payload = {
    "title": "EO & Exposure Trap",
    "subtitle": "Where rank is protected, where upside is created, and where the crowd is wrong.",
    "html": _vx_html,
    "content": _vx_html,
    "body": _vx_html,
    "summary": _vx_html,
    "name": "EO & Exposure Trap",
    "gw": _vx_gw,
    "players": [_vx_protect["name"], _vx_attack["name"], _vx_avoid["name"]],
}
add(__SECTION_ID__, _vx_template_key, "EO & Exposure Trap", _final_payload, b)
# __VX_EO_TRAP_V2_END__
'''.strip("\n")
    block = block.replace("__SECTION_ID__", repr(section_id)).replace("__FALLBACK_TEMPLATE__", repr(fallback_template)).replace("\n", "\n" + indent)
    return indent + block

def _replace_last_data_slide(payload: dict) -> bool:
    cells = payload.get("cells") or []
    if not cells:
        raise RuntimeError("Day 2 notebook has no cells")

    for cell in cells:
        if DAY2_EO_EXPOSURE_TRAP_V2 in _cell_source(cell):
            print("[DAY 2] EO & Exposure Trap replacement: already applied")
            return False

    candidates = []
    for index, cell in enumerate(cells):
        if cell.get("cell_type") != "code" or index <= 13:
            continue
        source = _cell_source(cell)
        upper = source.upper()

        # Never touch renderer/media/output plumbing or the known outro/CTA.
        if any(marker in upper for marker in _EO_TRAP_PROTECTED):
            continue
        negative_hits = sum(
            upper.count(term)
            for term in ("SUBSCRIBE", "OUTRO", "CTA", "YOUTUBE", "END SCREEN")
        )
        if negative_hits:
            continue

        contract = _eo_trap_add_contract(source)
        if not contract:
            continue

        try:
            tree = ast.parse(source, filename=f"DAY2_FINAL.ipynb::cell-{index}")
        except SyntaxError:
            continue

        sb_nodes = []
        for node in ast.walk(tree):
            if not isinstance(node, (ast.Assign, ast.AnnAssign)):
                continue
            value = getattr(node, "value", None)
            if not isinstance(value, ast.Call):
                continue
            func = value.func
            func_name = (
                func.id if isinstance(func, ast.Name)
                else func.attr if isinstance(func, ast.Attribute)
                else ""
            )
            if func_name == "SB":
                sb_nodes.append(node)
        if not sb_nodes:
            continue

        sb_node = max(
            sb_nodes,
            key=lambda n: (
                getattr(n, "end_lineno", n.lineno),
                getattr(n, "end_col_offset", 0),
            ),
        )
        if getattr(sb_node, "lineno", 0) >= contract["start_line"]:
            continue

        semantic_terms = _EO_TRAP_TERMS + (
            "RANK PRESSURE", "DIFFERENTIAL", "OWNERSHIP PRESSURE",
            "EXPECTED MINUTES", "DECISION",
        )
        semantic_score = sum(upper.count(term) for term in semantic_terms)

        # This is intentionally ordered by notebook position first. The target
        # is the final data presentation block, not whichever earlier slide has
        # the most words such as MODEL or OWNERSHIP.
        candidates.append((index, semantic_score, contract, sb_node))

    if not candidates:
        print(
            "[DAY 2] EO & Exposure Trap replacement: target block not located; "
            "leaving the existing final slide unchanged"
        )
        return False

    index, _, contract, sb_node = max(candidates, key=lambda x: x[0])
    source = _cell_source(cells[index])
    lines = source.splitlines()

    start_line = sb_node.lineno
    end_line = contract["end_line"]
    indent_line = lines[start_line - 1]
    indent = indent_line[: len(indent_line) - len(indent_line.lstrip())]

    new_block = _make_eo_exposure_notebook_block(indent, contract["section_id"], contract["template"])
    new_source = "\n".join(
        lines[:start_line - 1] + [new_block] + lines[end_line:]
    ) + "\n"
    compile(new_source, f"DAY2_FINAL.ipynb::cell-{index}", "exec")
    _set_cell_source(cells[index], new_source)
    print(
        "[DAY 2] EO & Exposure Trap replacement: PASS "
        f"(cell={index}, section={contract['section_id']!r}, template={contract['template']!r})"
    )
    print("[DAY 2] Previous final exposure presentation block fully replaced")
    return True



def _repair_python311_fstrings(payload: dict) -> bool:
    """Repair every legacy Scene 5 nested f-string unsupported by Python 3.11."""
    cells = payload.get("cells") or []
    if len(cells) <= 13 or cells[13].get("cell_type") != "code":
        raise RuntimeError("Day 2 scene cell 13 is missing")

    source = _cell_source(cells[13])
    if (
        "_badge_html =" in source
        and "_hero_html =" in source
        and "_summary_visual_html =" in source
        and "_summary_badge_html =" in source
    ):
        return False

    lines = source.splitlines()

    try:
        featured_anchor = next(
            index
            for index, line in enumerate(lines)
            if line.strip()
            == '_warning = _s5e(str(player.get("warning") or "").upper())'
        )
    except StopIteration as exc:
        raise RuntimeError("Scene 5 featured-card repair anchor is missing") from exc

    featured_helpers = [
        '    _badge_html = f\'<img src="{_badge}" alt="{_club}">\' if _badge else _club',
        '    _hero_html = (',
        '        \'<img class="vxPlayerVisual {}" src="{}" alt="{}" \'',
        '        \'onerror="if(this.dataset.fallback!==\\\'1\\\'){{this.dataset.fallback=\\\'1\\\';\'',
        '        \'this.src=\\\'{}\\\';this.classList.add(\\\'jerseyFallback\\\')}}\'',
        '        \'else{{this.style.display=\\\'none\\\'}}">\'',
        '    ).format(_img_kind, _img, _name, _img_fallback) if _img else (',
        '        f\'<div class="heroInitials">{_name[:2]}</div>\'',
        '    )',
        '    _variance_html = (',
        '        \'<div class="varianceTag">HIGHER VARIANCE</div>\' if rank == 3 else ""',
        '    )',
    ]
    lines[featured_anchor + 1:featured_anchor + 1] = featured_helpers

    try:
        summary_start = next(
            index
            for index, line in enumerate(lines)
            if line.startswith("def _s5_summary_row")
        )
        summary_anchor = next(
            index
            for index in range(summary_start, len(lines))
            if lines[index].strip()
            == '_purpose = _s5e(str(player.get("purpose") or "DIFFERENTIAL").upper())'
        )
    except StopIteration as exc:
        raise RuntimeError("Scene 5 summary-card repair anchor is missing") from exc

    summary_helpers = [
        '    _summary_visual_html = (',
        '        \'<img class="photo vxPlayerVisual {}" src="{}" alt="{}" \'',
        '        \'onerror="if(this.dataset.fallback!==\\\'1\\\'){{this.dataset.fallback=\\\'1\\\';\'',
        '        \'this.src=\\\'{}\\\';this.classList.add(\\\'jerseyFallback\\\')}}\'',
        '        \'else{{this.style.display=\\\'none\\\'}}">\'',
        '    ).format(_img_kind, _img, _name, _img_fallback) if _img else (',
        '        f\'<div class="initials">{_name[:2]}</div>\'',
        '    )',
        '    _summary_badge_html = f\'<img src="{_badge}" alt="{_club}">\' if _badge else _club',
    ]
    lines[summary_anchor + 1:summary_anchor + 1] = summary_helpers

    replaced = {
        "featured_badge": False,
        "featured_visual": False,
        "variance": False,
        "summary_visual": False,
        "summary_badge": False,
    }
    for index, line in enumerate(lines):
        if '<div class="teamBadge">{f\'<img src=' in line:
            lines[index] = '      <div class="teamBadge">{_badge_html}</div>'
            replaced["featured_badge"] = True
        elif '<div class="heroVisual">{f\'<img class=' in line:
            lines[index] = '      <div class="heroVisual">{_hero_html}</div>'
            replaced["featured_visual"] = True
        elif '{f\'<div class="varianceTag">HIGHER VARIANCE</div>\'' in line:
            lines[index] = '      {_variance_html}'
            replaced["variance"] = True
        elif '<div class="visual">{f\'<img class="photo' in line:
            lines[index] = '      <div class="visual">{_summary_visual_html}</div>'
            replaced["summary_visual"] = True
        elif '<div class="summaryBadge">{f\'<img src=' in line:
            lines[index] = '      <div class="summaryBadge">{_summary_badge_html}</div>'
            replaced["summary_badge"] = True

    missing = [name for name, ok in replaced.items() if not ok]
    if missing:
        raise RuntimeError(
            "Scene 5 Python 3.11 repair did not replace: " + ", ".join(missing)
        )

    repaired_source = "\n".join(lines) + "\n"
    compile(repaired_source, "DAY2_FINAL.ipynb::cell-13", "exec")
    _set_cell_source(cells[13], repaired_source)
    print("[DAY 2] Repaired all five Python 3.11-safe Scene 5 HTML expressions")
    return True


def _patch_scene2_player_validation(payload: dict) -> bool:
    """Normalize HTML entities before checking ranked player names in Scene 2."""
    old_check = (
        "if player_name and _s2_html.escape(player_name) "
        "not in _on_disk.upper():"
    )
    new_check = (
        "if player_name and _s2_html.unescape(player_name).casefold() "
        "not in _s2_html.unescape(_on_disk).casefold():"
    )

    matches = []
    already_patched = False
    for index, cell in enumerate(payload.get("cells") or []):
        if cell.get("cell_type") != "code":
            continue
        source = _cell_source(cell)
        if old_check in source:
            matches.append((index, source))
        if new_check in source:
            already_patched = True

    if not matches:
        if already_patched:
            print("[DAY 2] Scene 2 player-name validation: already normalized")
            return False
        raise RuntimeError(
            "Scene 2 player-validation anchor not found; refusing to run "
            "without verifying the HTML-entity-safe check"
        )
    if len(matches) != 1:
        raise RuntimeError(
            "Expected exactly one Scene 2 player-validation check; "
            f"found {len(matches)}"
        )

    index, source = matches[0]
    patched = source.replace(old_check, new_check, 1)
    compile(patched, f"DAY2_FINAL.ipynb::cell-{index}", "exec")
    _set_cell_source(payload["cells"][index], patched)
    print(
        "[DAY 2] Scene 2 player-name validation: patched HTML entity "
        "decoding + case-insensitive comparison"
    )
    return True


def _audit_notebook(payload: dict) -> None:
    cells = payload.get("cells") or []
    code_cells = [
        (index, _cell_source(cell))
        for index, cell in enumerate(cells)
        if cell.get("cell_type") == "code"
    ]
    if len(code_cells) != 21:
        raise RuntimeError(f"Expected 21 Day 2 code cells, found {len(code_cells)}")

    definition_locations: dict[str, list[int]] = collections.defaultdict(list)
    normalized_hashes: dict[str, list[int]] = collections.defaultdict(list)
    for index, source in code_cells:
        compile(source, f"DAY2_FINAL.ipynb::cell-{index}", "exec")
        tree = ast.parse(source, filename=f"DAY2_FINAL.ipynb::cell-{index}")
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                definition_locations[node.name].append(index)

        normalized = "\n".join(
            line.strip()
            for line in source.splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        )
        if len(normalized) >= 160:
            normalized_hashes[
                hashlib.sha256(normalized.encode("utf-8")).hexdigest()
            ].append(index)

    duplicate_defs = {
        name: indexes
        for name, indexes in definition_locations.items()
        if len(indexes) > 1
    }
    if duplicate_defs:
        raise RuntimeError(f"Duplicate top-level definitions found: {duplicate_defs}")

    duplicate_cells = [
        indexes for indexes in normalized_hashes.values() if len(indexes) > 1
    ]
    if duplicate_cells:
        raise RuntimeError(f"Duplicate whole-code cells found: {duplicate_cells}")

    all_source = "\n".join(source for _, source in code_cells)
    if "BASE_DIR = " not in all_source:
        raise RuntimeError("Day 2 output root contract is missing from the notebook")
    if "FPL_VORTEX_DAY2_FINAL.mp4" not in all_source:
        raise RuntimeError("Day 2 final MP4 contract is missing from the notebook")


def _patch_quality(payload: dict, quality: str, notebook_path: Path) -> None:
    quality = quality.upper()
    if quality not in {"DRAFT", "FINAL"}:
        raise ValueError(f"Unsupported render quality: {quality}")

    cells = payload.get("cells") or []
    if not cells or cells[0].get("cell_type") != "code":
        raise RuntimeError("Day 2 Cell 0 is missing")

    source = _cell_source(cells[0])
    replacement = f'MP4_QUALITY = "{quality}"\\g<suffix>'
    patched, count = QUALITY_PATTERN.subn(replacement, source, count=1)
    if count != 1:
        raise RuntimeError(
            "Could not apply the isolated GitHub Actions MP4_QUALITY override"
        )
    notebook_pattern = re.compile(
        r"(?m)^NOTEBOOK_JSON_PATH\s*=\s*['\"][^'\"]+['\"](?P<suffix>[^\n]*)$"
    )
    notebook_replacement = (
        f"NOTEBOOK_JSON_PATH = {str(notebook_path)!r}\\g<suffix>"
    )
    patched, notebook_count = notebook_pattern.subn(
        notebook_replacement, patched, count=1
    )
    if notebook_count != 1:
        raise RuntimeError(
            "Could not point the Day 2 self-audit at the ephemeral GitHub Actions notebook"
        )
    _set_cell_source(cells[0], patched)


def _patch_truthful_exposure_labels(payload: dict) -> None:
    """Bind the current edition to the ranking and narration adapters."""
    from .analysis_cards import analysis_source, exposure_graphics

    voice = payload["cells"][4]
    _set_cell_source(voice, analysis_source(_cell_source(voice)))
    exposure = payload["cells"][15]
    _set_cell_source(exposure, exposure_graphics(_cell_source(exposure)))

    graphics_cell = payload["cells"][13]
    graphics_source = _cell_source(graphics_cell)
    old1 = '    _eo = float(player.get("relevant_eo") or _own)'
    new1 = '    _eo = float(player["relevant_eo"] if player.get("relevant_eo") is not None else _own)' + "\n" + (
        '    _eo_source = str(player.get("relevant_eo_label") or "OVERALL OWNERSHIP").upper()'
        '\n    _eo_label = ("TOP1K EO" if _eo_source == "TOP 1K EO"'
        ' else "TOP1K OWN" if _eo_source == "TOP 1K OWNERSHIP" else "FPL OWN")'
    )
    old2 = '    _eo = float(player.get("relevant_eo") or player.get("overall_ownership") or 0.0)'
    new2 = '    _eo = float(player["relevant_eo"] if player.get("relevant_eo") is not None else player["overall_ownership"])' + "\n" + (
        '    _eo_source = str(player.get("relevant_eo_label") or "OVERALL OWNERSHIP").upper()'
        '\n    _eo_label = ("TOP1K EO" if _eo_source == "TOP 1K EO"'
        ' else "TOP1K OWN" if _eo_source == "TOP 1K OWNERSHIP" else "FPL OWN")'
    )
    changes = [
        (old1, new1),
        ('<div>NEXT 3 • FDR</div>', '<div>UP TO 3 FIXTURES</div>'),
        ('LOW EO • EXPECTED MINUTES', 'EXPOSURE • EXPECTED MINUTES'),
        (old2, new2),
        ('<span>RELEVANT EO</span>', '<span>{_eo_label}</span>'),
        ('<div class="band">EO {_eo:.1f}%</div>',
         '<div class="band">{_eo_label} {_eo:.1f}%</div>'),
        ('<small>EO {_eo:.1f}%</small>',
         '<small>{_eo_label} {_eo:.1f}%</small>'),
        ('<div class="filterChip" data-in="0.6">LOW EO</div>',
         '<div class="filterChip" data-in="0.6">LOW EXPOSURE</div>'),
        ('<div>NAME • PRICE • EO</div>',
         '<div>NAME • PRICE • EXPOSURE</div>'),
    ]
    for before, after in changes:
        if graphics_source.count(before) != 1:
            raise RuntimeError("Day 2 exposure label template changed: " + before[:58])
        graphics_source = graphics_source.replace(before, after, 1)
    _set_cell_source(graphics_cell, graphics_source)


def _enforce_official_next_gameweek(payload: dict) -> None:
    """Fail closed if the live FPL API no longer identifies one next GW.

    Only patches the transient execution copy of the Drive notebook.
    Existing player selection, card animation and presentation remain intact.
    """
    cell = payload["cells"][4]
    source = _cell_source(cell)
    old = '    next_gw_obj = next((e for e in events if e.get("is_next")), current_gw_obj)'
    new = "\n".join([
        "    _vx_verified_next = [e for e in events if e.get('is_next') is True]",
        "    if len(_vx_verified_next) != 1 or not _vx_verified_next[0].get('deadline_time'):",
        "        raise RuntimeError('Official FPL next Gameweek unavailable or ambiguous')",
        "    if not isinstance(elements, list) or not elements or not teams_raw:",
        "        raise RuntimeError('Official FPL player or club roster unavailable')",
        "    next_gw_obj = _vx_verified_next[0]",
    ])
    if source.count(old) != 1:
        raise RuntimeError("Day 2 official next-GW source anchor changed")
    _set_cell_source(cell, source.replace(old, new, 1))


def _patch_brand_asset(payload: dict) -> None:
    logo = Path(os.environ["DAY2_ASSET_DIR"]) / "logo1.png"
    if not logo.is_file():
        raise FileNotFoundError(f"Day 2 original logo is missing: {logo}")
    from PIL import Image
    with Image.open(logo) as im:
        im.verify()
    source = _cell_source(payload["cells"][2])
    old = '_vx_find_asset("logo.png")'
    if source.count(old) != 1:
        raise RuntimeError("Day 2 shared crest selector changed unexpectedly")
    source = source.replace(old, f"_vx_Path({str(logo.resolve())!r})", 1)
    # All seven archived slide templates leave the Colab league badge unused.
    # Do not block on a logo file which is never displayed, or add a new badge.
    if any(re.search(r"\b(?:PL_BUG_HTML|PL_BUG_CSS|PL_LOGO_URI)\b", _cell_source(cell))
           for i, cell in enumerate(payload["cells"]) if i != 2):
        raise RuntimeError("A Day 2 scene now uses the league badge; approve its source first")
    source = source[:source.index("# PREMIER LEAGUE BROADCAST BADGE")]
    _set_cell_source(payload["cells"][2], source)




def _patch_differential_fdr_palette(source: str, palette: dict) -> str:
    """Change only the style helper; keep the fixture crest lookup beside it."""
    matches = [node for node in ast.parse(source).body
               if isinstance(node, ast.FunctionDef) and node.name == "_s5_fdr_style"]
    if len(matches) != 1 or matches[0].decorator_list or len(matches[0].body) < 1:
        raise RuntimeError("Day 2 differential FDR style anchor changed")
    node = matches[0]
    if (node.col_offset != 0 or node.end_lineno is None
            or node.lineno == node.end_lineno):
        raise RuntimeError("Day 2 differential FDR style span is not isolated")
    lines = source.splitlines(keepends=True)
    style = (
        "def _s5_fdr_style(fdr):\n"
        f"    palette = {palette!r}\n"
        "    return palette.get(str(int(round(float(fdr)))), palette['3'])\n"
    )
    lines[node.lineno - 1:node.end_lineno] = [style]
    return "".join(lines)


def _patch_hosted_edition(payload: dict, output: Path, input_root: Path, profile: dict) -> None:
    """Port the reviewed notebook without bringing personal state into public Git."""
    cells = payload["cells"]
    for cell in cells:
        source = _cell_source(cell)
        # Internal helper modules are installed by the workflow, never by Colab.
        if cell is cells[0]:
            start = source.index("get_ipython().system(")
            end = source.index("BASE_DIR = ", start)
            source = source[:start] + source[end:]
            source = source.replace(repr(LEGACY_ROOT + "/FPL_VORTEX/Day_2"), repr(str(output)))
            source = source.replace("'/content/FPL_VORTEX_DAY2_TEMP'", repr(str(output / ".temp")))
            source = source.replace("Google Drive Mounted & Day 2 Directories Ready", "Day 2 runner directories ready")
        # Old optional model caches are never mounted or written. This intentionally
        # uses the established local model path until a canonical model is released.
        source = source.replace(LEGACY_ROOT, str(input_root / "unavailable-legacy-cache"))
        source = source.replace('"DRAFT": (854, 480, 5)', '"DRAFT": (854, 480, 10)')
        source = source.replace('"FINAL": (3840, 2160, 24)', '"FINAL": (3840, 2160, 30)')
        _set_cell_source(cell, source)
    audio = _cell_source(cells[4])
    for api, name, count in (("bootstrap-static", "bootstrap", 1), ("fixtures", "fixtures", 2)):
        old = 'requests.get(f"{API_BASE}/' + api + '/", headers=HEADERS, timeout=12).json()'
        if audio.count(old) != count:
            raise RuntimeError("Frozen Day 2 official data anchor changed")
        audio = audio.replace(old, f"_day2_frozen({name!r})")
    audio = "from day2.shared import frozen as _day2_frozen\n" + audio
    audio, count = re.subn(r'(?m)^RYAN_VOICE = .+$', f"RYAN_VOICE = {profile['voice']!r}", audio)
    if count != 1:
        raise RuntimeError("Day 2 Ryan identity anchor changed")
    a = audio.index("MOODS = {")
    b = audio.index("def vx_tts_profile", a)
    variants = {"intro": dict(INTRO_PROFILE)}
    variants.update({key: dict(PROFILE) for key in ("analysis", "key_stat", "warning", "outro")})
    audio = audio[:a] + "MOODS = " + repr(variants) + "\n\n\n" + audio[b:]
    a = audio.index("    if rate is not None:", audio.index("async def vx_generate_voiceover"))
    b = audio.index("    audio_bytes, words", a)
    audio = audio[:a] + "    # Measured WordBoundary cues follow the approved profile, not old local rates.\n" + audio[b:]
    a = audio.index('print("✅ 10-minute runtime pacing:')
    b = audio.index('print("✅ WordBoundary', a)
    audio = audio[:a] + audio[b:]
    _set_cell_source(cells[4], audio)
    # The lower xMins rows previously bypassed the official photo resolver
    # and depended on legacy browser URLs. They use the same verified
    # identity, portrait and embedded badge pipeline as the featured cards.
    minutes = _cell_source(cells[7])
    start = minutes.index("def _s2_remaining_row(")
    head, rows = minutes[:start], minutes[start:]
    old = '    image = _s2_e(player.get("img") or "")\n    badge = _s2_e(player.get("badge") or "")'
    if rows.count(old) != 1:
        raise RuntimeError("Day 2 expected-minutes row asset anchor changed")
    rows = rows.replace(old, '    visual = vx_player_visual(player)\n'
                        '    image = _s2_e(visual["src"])\n'
                        '    badge = _s2_e(visual["badge"])')
    _set_cell_source(cells[7], head + rows)
    # Preserve the fixture-card structure and use the official five paint pairs.
    diff = _cell_source(cells[13])
    _set_cell_source(cells[13], _patch_differential_fdr_palette(
        diff, shared.tokens(input_root)["fdr"]))


def _sync_day2_agenda(payload: dict) -> None:
    """Update the current-video agenda without touching the Day 3 teaser."""
    cell = payload["cells"][4]
    source = _cell_source(cell)
    begin = source.index("scene1_agenda_items = [")
    end = source.index("# Live Gameweek fixture strip", begin)
    agenda = source[begin:end]
    copy = (
        ("TOP 20 • DEFCON AND STARTS", "TOP 20 • DEFCON, MINUTES & STARTS"),
        ("TOP 1K EO WHEN AVAILABLE • LIVE OWNERSHIP FALLBACK", "RANK PRESSURE • BUY / SELL / HOLD"),
        ("TOP LOW-OWNED RANK ACCELERATORS", "LOW-OWNED PICKS • MULTI-WEEK UPSIDE"),
        ("TACTICAL AVOIDANCE • RISK BLUEPRINT", "WHERE POPULAR PICKS CARRY RISK"),
    )
    for before, after in copy:
        if agenda.count(before) != 1:
            raise ValueError("Day 2 agenda description anchor changed: " + before)
        agenda = agenda.replace(before, after, 1)
    source = source[:begin] + agenda + source[end:]
    before = "defensive contributions and expected minutes, ownership pressure, "
    after = "defensive contributions and expected minutes, ownership pressure and the buy, sell, hold board, "
    if source.count(before) != 1:
        raise ValueError("Day 2 agenda narration anchor changed")
    _set_cell_source(cell, source.replace(before, after, 1))


def _patch_recording_start(payload: dict) -> None:
    # Chromium init scripts can run before the first HTML element exists.
    # Arm the same gate as soon as the root is inserted, before any scene scripts.
    cell = payload["cells"][1]
    source = _cell_source(cell)
    old = "document.documentElement.classList.add('vx-video'); document.documentElement.classList.remove('vx-run');"
    new = (
        "(() => { const arm = () => { const root = document.documentElement; "
        "if (!root) return false; root.classList.add('vx-video'); "
        "root.classList.remove('vx-run'); return true; }; "
        "if (!arm()) { const observer = new MutationObserver(() => { "
        "if (arm()) observer.disconnect(); }); observer.observe(document, {childList:true}); } })()"
    )
    if source.count(old) != 1:
        raise RuntimeError("Day 2 recording start gate anchor changed")
    _set_cell_source(cell, source.replace(old, new, 1))


def _patch_final_audit_runtime_bindings(payload: dict) -> None:
    """Cell 4 consumes the canonical forecast installed by the hosted runner."""
    cell = payload["cells"][19]
    source = _cell_source(cell)
    old = '_known = set(dir(builtins)) | {"get_ipython", "display"}'
    # The hosted namespace also supplies the official season footer fields.
    new = '_known = set(dir(builtins)) | {"get_ipython", "display", "_vx_day2_math", "_vx_season_start", "_vx_season_end"}'
    if source.count(old) != 1:
        raise RuntimeError("Day 2 final audit namespace anchor changed")
    source = source.replace(old, new, 1)
    # Ownership Pressure delegates its HTML to the approved renderer, passes
    # the common page CSS and receives pinned fonts from install_visual_polish.
    # It no longer embeds the legacy Google Fonts link in its notebook cell.
    old_fonts = (
        '    if "family=Bebas+Neue&family=Montserrat" not in _src:\n'
        '        raise RuntimeError(f"Final audit failed: cell {_idx} is missing the shared Bebas Neue / Montserrat font import.")'
    )
    new_fonts = (
        '    if _idx == 9:\n'
        '        for _token in ("from day2.ownership_attack import render as _vx_mkt_render", "_vx_mkt_render(", "vx_page_header_html(", "vx_page_footer_html("):\n'
        '            if _src.count(_token) != 1:\n'
        '                raise RuntimeError(f"Final audit failed: Ownership Pressure shared renderer contract missing {_token!r}")\n'
        '    elif _idx == 15:\n'
        '        for _token in ("from day2.transfer_board import render_board as _vx_tb_render", "_vx_tb_render(", "vx_page_header_html(", "vx_page_footer_html("):\n'
        '            if _src.count(_token) != 1:\n'
        '                raise RuntimeError(f"Final audit failed: transfer board shared renderer contract missing {_token!r}")\n'
        '    elif "family=Bebas+Neue&family=Montserrat" not in _src:\n'
        '        raise RuntimeError(f"Final audit failed: cell {_idx} is missing the shared Bebas Neue / Montserrat font import.")'
    )
    if source.count(old_fonts) != 1:
        raise RuntimeError("Day 2 final audit shared-font anchor changed")
    _set_cell_source(cell, source.replace(old_fonts, new_fonts, 1))


def verify_final_audit(payload: dict, notebook_path: Path) -> None:
    """Execute the actual final static audit, before any rendering or speech."""
    source = _cell_source(payload["cells"][19])
    exec(compile(source, "DAY2_FINAL.ipynb::cell-19", "exec"),
         {"NOTEBOOK_JSON_PATH": str(notebook_path)})


def prepare_notebook(notebook_path: Path, quality: str, input_root: Path, output: Path) -> dict:
    raw = notebook_path.read_bytes()
    shared.verify(raw, shared.PINS[shared.NOTEBOOK_PATH][1])
    payload = json.loads(raw)
    _patch_scene2_player_validation(payload)
    _enforce_official_next_gameweek(payload)
    _repair_python311_fstrings(payload)
    _replace_last_data_slide(payload)
    _patch_truthful_exposure_labels(payload)
    _patch_quality(payload, quality, input_root / "edition.ipynb")
    _patch_recording_start(payload)
    _patch_hosted_edition(payload, output, input_root, shared.speech(input_root))
    _patch_brand_asset(payload)
    from .math_alignment import patch_source
    cell = payload["cells"][4]
    _set_cell_source(cell, patch_source(_cell_source(cell)))
    # Retain integer colour classes but display the exact half-step number.
    minutes = _cell_source(payload["cells"][7])
    minutes = minutes.replace("FDR {fdr}</b>", 'FDR {float(player["fixture_fdr"]):g}</b>')
    minutes = minutes.replace('class="smallFdr fdr{fdr}">{fdr}</div>', 'class="smallFdr fdr{fdr}">{float(player["fixture_fdr"]):g}</div>')
    _set_cell_source(payload["cells"][7], minutes)
    graphics = _cell_source(payload["cells"][13])
    graphics = graphics.replace('int(_fx.get("fdr") or 3)', 'float(_fx.get("fdr") or 3):g')
    _set_cell_source(payload["cells"][13], graphics)
    patch_player_images(payload)
    from .defcon_slide import patch_cells as patch_defcon_slide
    patch_defcon_slide(payload)
    from .ownership_attack import patch_cells as patch_ownership_attack
    patch_ownership_attack(payload)
    from .retired_rank_matrix import without_rank_matrix
    without_rank_matrix(payload)
    _sync_day2_agenda(payload)
    from .transfer_board import patch_cells as patch_transfer_board
    patch_transfer_board(payload)
    _patch_final_audit_runtime_bindings(payload)
    _audit_notebook(payload)
    return payload


def season_bindings(season: str) -> dict[str, str]:
    """The pinned footer reads both season fields from its notebook namespace."""
    if not re.fullmatch(r"20[0-9]{2}-[0-9]{2}", season):
        raise ValueError("Invalid official Day 2 season")
    start, end = season.split("-")
    if (int(start) + 1) % 100 != int(end):
        raise ValueError("Inconsistent official Day 2 season")
    return dict(EPL_SEASON=start, _vx_season_start=start, _vx_season_end=end)


def execute_notebook(notebook_path: Path, quality: str) -> None:
    input_root = Path(os.environ["DAY2_SHARED_ROOT"]).resolve()
    output = Path(os.environ["DAY2_OUTPUT_ROOT"]).resolve()
    if output == input_root or not output.is_relative_to(input_root.parent):
        raise RuntimeError("Day 2 output must be on the isolated runner")
    output.mkdir(mode=0o700, exist_ok=False)
    editorial = Path(os.environ["VORTEX_EDITORIAL_BRIEF"])
    (output / "Data").mkdir()
    (output / "Data/day2_editorial_sources.json").write_bytes(editorial.read_bytes())
    (output / "Data/day2_edition.json").write_bytes((input_root / "edition.json").read_bytes())
    from .diagnostic import stage
    stage("notebook-prepare")
    payload = prepare_notebook(notebook_path, quality, input_root, output)
    notebook_path = input_root / "edition.ipynb"

    # Cards and animations remain unchanged: inject source-attributed language
    # only into the existing Day 2 measured Ryan outro narration.
    if os.environ.get("VORTEX_EDITORIAL_BRIEF"):
        editorial_cell = payload["cells"][4]
        editorial_source = _cell_source(editorial_cell)
        audio_anchor = 'scene7_audio_path = os.path.join(AUDIO_DIR, "scene_07_ryan.mp3")'
        if editorial_source.count(audio_anchor) != 1:
            raise RuntimeError("Day 2 voice-only editorial anchor changed")
        editorial_injection = "\n".join([
            "from day2.editorial import spoken_comparison as _vx_spoken_expert_comparison",
            "_vx_highlighted = list(s2_featured_4) + list(s5_top_10_diffs)",
            "_vx_external_view = _vx_spoken_expert_comparison(int(target_gw), _vx_highlighted)",
            "if _vx_external_view:",
            "    scene7_narration = vx_full_word_narration(",
            "        scene7_narration.replace(",
            "            'Everything now comes down to the final decisions',",
            "            _vx_external_view + ' Everything now comes down to the final decisions',",
            "            1), context='Day 2 current expert perspective')",
            "",
            "",
        ])
        _set_cell_source(editorial_cell, editorial_source.replace(
            audio_anchor, editorial_injection + audio_anchor, 1
        ))

    # Preserve the immutable source and write only the private runner copy.
    notebook_path.write_text(
        json.dumps(payload, ensure_ascii=False),
        encoding="utf-8",
    )
    _audit_notebook(payload)
    stage("notebook-audit", 19)
    verify_final_audit(payload, notebook_path)
    stage("shared-math")
    from .math_alignment import live
    common = live(shared.frozen("bootstrap"), shared.frozen("fixtures"))
    stage("voice-preflight")
    _configure_edge_transport()
    asyncio.run(_verify_edge_ryan({"voice": VOICE, **PROFILE}))

    code_cells = [
        (index, _cell_source(cell))
        for index, cell in enumerate(payload.get("cells") or [])
        if cell.get("cell_type") == "code"
    ]

    shell = InteractiveShell.instance()
    shell.autoawait = True
    shell.user_ns["__name__"] = "__main__"
    shell.user_ns["_vx_day2_math"] = common
    season = json.loads((input_root / "edition.json").read_bytes())["season"]
    shell.user_ns.update(season_bindings(season))

    print("[DAY 2] Notebook preflight: PASS")
    print(f"[DAY 2] Notebook: {notebook_path}")
    print(f"[DAY 2] Render quality override: {quality.upper()}")
    print(f"[DAY 2] Isolated output root: {output}")

    for position, (cell_index, source) in enumerate(code_cells, start=1):
        label = next(
            (
                line.removeprefix("# ").strip()
                for line in source.splitlines()
                if "CELL " in line.upper()
            ),
            f"code cell {cell_index}",
        )
        print(
            f"::group::Day 2 cell {position:02d}/{len(code_cells)} — {label}",
            flush=True,
        )
        try:
            stage("notebook-cell", cell_index)
            result = shell.run_cell(source, store_history=False, silent=False)
            if not result.success:
                raise (result.error_in_exec or result.error_before_exec or RuntimeError("Notebook execution failed"))
            install_visual_polish(shell.user_ns)
            install_player_images(shell.user_ns)
        finally:
            print("::endgroup::", flush=True)

    print("[DAY 2] Notebook execution: PASS")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Execute the isolated Day 2 Colab notebook in GitHub Actions"
    )
    parser.add_argument("--notebook", type=Path, required=True)
    parser.add_argument("--quality", choices=("DRAFT", "FINAL"), default="FINAL")
    args = parser.parse_args()
    from .diagnostic import record_failure
    try:
        # Activation is deliberately absent during development. Existing workflow and
        # original code path are unchanged until the new content gates pass.
        activation=Path(__file__).with_name("card_content_release.json")
        if activation.is_file():
            if json.loads(activation.read_text())!={"schema":"day2-card-release-v1","mode":"expert"}:
                raise RuntimeError("Invalid Day 2 content release configuration")
            from .card_program import execute
            execute(args.notebook, args.quality)
        else:
            execute_notebook(args.notebook, args.quality)
    except Exception as error:
        record_failure(error)
        raise


if __name__ == "__main__":
    main()


