"""Deterministically regenerate or check the canonical CSS and TypeScript exports."""
from __future__ import annotations
import argparse
import json
from pathlib import Path

def render(root: Path) -> tuple[str, str]:
    pin = json.loads((root / "source_lock.json").read_text(encoding="utf-8"))
    raw = (root / "design_tokens.json").read_bytes()
    import hashlib
    actual = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
    if actual != pin["git_blob_sha"]:
        raise ValueError("Token file does not match pinned source")
    d = json.loads(raw)
    if d["version"] != pin["version"]:
        raise ValueError("Token version does not match source lock")
    c = d["color_system"]
    variables = {}
    for group, values in (("surface", c["surfaces"]), ("text", c["text"]), ("semantic", c["brand_and_semantic"])):
        for key, value in values.items():
            variables[f"--vx-{group}-{key.replace('_', '-')}"] = value
    for i, item in enumerate(c["fdr_and_probability_scale"].values(), 1):
        for key in ("fill", "accent_fill", "text_on_fill", "text_on_accent"):
            variables[f"--vx-fdr-{i}-{key.replace('_', '-')}"] = item[key]
    for key, family in d["typography_system"]["families"].items():
        fallback = '"Inter Variable", ' if key == "body" else ""
        variables[f"--vx-font-{key}"] = f'"{family["primary"]}", {fallback}{family["fallback"]}'
    header = f'Generated from MY-FPL-DATA design_tokens.json {d["version"]}; source {pin["source_commit"]}; blob {pin["git_blob_sha"]}.'
    css = "/* " + header + " */\n:root {\n" + "\n".join(f"  {k}: {v};" for k,v in variables.items()) + "\n}\n"
    obj = {"version":d["version"], "colors":c, "typography":d["typography_system"], "layout":d["layout_and_pacing"]["safe_zones_percent"]}
    js = lambda value: json.dumps(value, ensure_ascii=False, indent=2)
    ts = "// " + header + "\nexport const vortexTokens = " + js(obj) + " as const;\nexport const vortexCssVariables = " + js(variables) + " as const;\n"
    return css, ts

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="Fail if generated files differ")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    for name, content in zip(("theme.css", "tailwind.tokens.ts"), render(args.root)):
        path = args.root / name
        if args.check:
            if not path.is_file() or path.read_bytes() != content.encode("utf-8"):
                raise SystemExit(f"Generated export drift: {path}")
        else:
            path.write_bytes(content.encode("utf-8"))
    print("Universal theme exports verified" if args.check else "Universal theme exports written")

if __name__ == "__main__":
    main()
