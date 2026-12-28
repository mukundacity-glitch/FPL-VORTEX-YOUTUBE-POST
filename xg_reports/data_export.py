"""Capture existing render inputs without changing the reviewed notebook's math."""
import json
from pathlib import Path


def install(notebook):
    chart = notebook.draw_game_state_chart

    def game_state(df, title, subtitle, footer, out, *args, **kwargs):
        result = chart(df, title, subtitle, footer, out, *args, **kwargs)
        # pandas emits native JSON scalars and preserves every actual club percentage.
        rows = json.loads(df.to_json(orient='records'))
        (Path(out).parent/'1.data.json').write_text(json.dumps({'game_state': rows}, indent=2)+'\n')
        return result

    notebook.draw_game_state_chart = game_state
    portrait, text, new_output = notebook._portrait, notebook._txt, notebook._new_output
    rendered = []
    evidence = {}
    active = False
    vulnerability = notebook.build_vulnerability

    def targets(slot, snapshot, now, session, history=None):
        result = vulnerability(slot, snapshot, now, session, history=history)
        counts, conceded, _, _, sources, coverage = history
        evidence.update(
            gameweek=snapshot.gameweek(), teams=list(snapshot.teams.values()),
            player_targets=result.extra['rows'], sources=sources, coverage=coverage,
            venue_matches=[{'team_id': k[0], 'venue': k[1], 'matches': v} for k, v in counts.items()],
            conceded_npxg=[{'team_id': k[0], 'venue': k[1], 'position': k[2], 'npxg': v} for k, v in conceded.items()])
        return result

    notebook.build_vulnerability = targets

    def begin(title, *args, **kwargs):
        nonlocal active
        active = title == 'OPPONENT EXPLOIT MATRIX'
        if active:
            rendered.clear()
        return portrait(title, *args, **kwargs)

    def record(draw, value, x, y, *args, **kwargs):
        if active:
            rendered.append({'x': x, 'y': y, 'value': str(value)})
        return text(draw, value, x, y, *args, **kwargs)

    def save(folder, image, caption, period, figures, rows):
        result = new_output(folder, image, caption, period, figures, rows)
        if folder == 'OPPONENT_EXPLOIT':
            path = Path(notebook.resolve_out_dir(None))/folder/'1.data.json'
            path.write_text(json.dumps({**evidence, 'displayed_cells': rendered}, indent=2, allow_nan=False)+'\n')
        return result

    notebook._portrait, notebook._txt, notebook._new_output = begin, record, save
