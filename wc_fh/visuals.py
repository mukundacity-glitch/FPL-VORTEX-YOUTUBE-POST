"""Style the embedded production renderers without changing saved notebooks."""
import ast
from base64 import b64encode
from pathlib import Path

DISPLAY = Path(__file__).resolve().parents[1] / "day3/assets/fonts/BarlowCondensed-Bold.ttf"


def _wildcard(source):
    # Keep the original italic and fallback faces for symbols and emphasis.
    source = source.replace("        candidates=[\n            Path('/usr/share/fonts/truetype/dejavu')/variant,",
                            f"        candidates=([Path({str(DISPLAY)!r})] if not italic else []) + [\n"
                            "            Path('/usr/share/fonts/truetype/dejavu')/variant,")
    return (source.replace("MUTED='#a7bfcd'", "MUTED='#c1d5d8'")
            .replace("fill='#081d2b'", "fill='#102233'")
            .replace("e=ease(u/transition_duration)", "e=u/transition_duration;e=e*e*(3-2*e)"))


def _free_hit(source):
    face = b64encode(DISPLAY.read_bytes()).decode("ascii")
    css = """
@font-face{font-family:ChipDisplay;src:url(data:font/ttf;base64,FACE);font-weight:700}
#content .fp-slide .fp-section-header{background:#102233;border-left-color:#d2ad62}
#content .fp-slide .fp-section-header h2{
  font:700 54px/1.05 ChipDisplay,Arial,sans-serif;color:#f9f8f2;
  transform:translateY(var(--cue-lift,0px))
}
#content .fp-slide .fp-section-header p{color:#c1d5d8}
#content .fp-slide .fp-metric b{font-variant-numeric:tabular-nums}
""".replace("FACE", face)
    return source.replace("root.dataset.phase=s.type;",
                          "root.dataset.phase=s.type;root.style.setProperty('--cue-lift',"
                          "(8*(1-ease(t/.36)))+'px');") + "\nCSS += " + repr(css) + "\n"


def style_renderers(source):
    transforms = {"_VX_ELITE_FDR_SOURCE": _wildcard,
                  "_VX_FREEHIT_PREMIUM_SUITE_SOURCE": _free_hit}
    lines = source.splitlines(keepends=True)
    for node in reversed(ast.parse(source).body):
        if not isinstance(node, ast.Assign) or not isinstance(node.targets[0], ast.Name):
            continue
        name = node.targets[0].id
        if name in transforms:
            module = transforms[name](ast.literal_eval(node.value))
            compile(module, name, "exec")
            lines[node.lineno-1:node.end_lineno] = [f"{name} = {module!r}\n"]
    return "".join(lines)
