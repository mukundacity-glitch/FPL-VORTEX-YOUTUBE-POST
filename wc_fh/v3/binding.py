"""Translate V3 into the embedded optimizer's fixture and weekly contracts."""
import ast
import math
from tempfile import TemporaryDirectory


def prepare(engine):
    from .edition import compute
    with TemporaryDirectory() as root:
        doc, receipt, boot, fixtures = compute(root)
    engine.client.audit.append(dict(url="https://fantasy.premierleague.com/api/bootstrap-static/",
                                    state="live", fetched_at=doc["cutoff"]))
    engine.audit["v3"] = receipt
    engine.weekly = {(r["player_id"], r["gameweek"]): r for r in doc["tables"]["player_gameweek"]}
    engine.matches = {(r["player_id"], r["fixture_id"]): r for r in doc["tables"]["player_fixture"]}
    engine.future_rows = doc["tables"]["team_fixture"]
    # Free Hit reads numeric difficulty directly from its fixture list.
    # Keep the captured official inputs unmodified for identity checks.
    future = {r["fixture_id"]: r for r in engine.future_rows}
    return boot, [
        dict(f, team_h_difficulty=future[f["id"]]["overall_fdr_home"],
             team_a_difficulty=future[f["id"]]["overall_fdr_away"])
        if f["id"] in future else f for f in fixtures
    ]


def projection(fx, r):
    parts = dict(appearance=r["appearance_points"], goals=r["goal_points"],
                 assists=r["assist_points"], clean_sheet=r["clean_sheet_points"],
                 saves=r["save_points"] + r["penalty_save_points"], bonus=r["bonus_points"],
                 cards=r["negative_event_deductions"], conceded=r["goals_conceded_deduction"],
                 defensive=r["defcon_points"])
    if not math.isclose(sum(parts.values()), r["analytical_xpts"], abs_tol=1e-7):
        raise ValueError("Inconsistent fixture components")
    return dict(fx, xpts=r["analytical_xpts"], expected_minutes=r["expected_minutes"],
                p_start=r["start_probability"], p_play=r["appearance_probability"],
                p60=r["sixty_minute_probability"], rest_days=r["fixture_rest_days"],
                rest_factor=r["minutes_congestion_multiplier"], expected_goals=r["expected_goals"],
                expected_assists=r["expected_assists"], components=parts,
                model_inputs=dict(xg90=r["npxg_per90"], xa90=r["xa_per90"],
                                  defcon_probability=r["defcon_probability"]),
                model_version=r["model_version"], team_model_source=fx["source"],
                missing_components=[])


def weeks(engine, pid, tid, pos):
    rows, scores = [], {}
    for gw in engine.gws:
        w = engine.weekly.get((pid, gw))
        if not w or w["pending_fixture_ids"] or w["analytical_xpts"] is None:
            return []
        fixtures = engine.fdr.for_team(tid, gw, pos)
        if len(fixtures) != w["fixture_count"]:
            return []
        matches = []
        for fx in fixtures:
            key = pid, fx["fixture_id"]
            r = engine.matches.get(key)
            if not r or r["team_id"] != tid or r["analytical_xpts"] is None:
                return []
            scores[key] = projection(fx, r)
            matches.append(scores[key])
        if not math.isclose(sum(f["xpts"] for f in matches), w["analytical_xpts"], abs_tol=1e-7):
            raise ValueError("Inconsistent weekly total")
        rates = matches[0]["model_inputs"] if matches else {}
        rows.append(dict(player_id=pid, gameweek=gw, gameweek_expected_points=w["analytical_xpts"],
                         expected_minutes=w["expected_minutes"], p_start=w["start_any_probability"],
                         p_play=1-math.prod(1-f["p_play"] for f in matches), fixture_count=len(matches),
                         fixtures=", ".join(f["opponent"] + (" (H)" if f["home"] else " (A)")
                                           for f in fixtures) or "BLANK",
                         xg90=rates.get("xg90", 0.), xa90=rates.get("xa90", 0.),
                         model_version=matches[0]["model_version"] if matches else "V3"))
    engine.fixture_scores.update(scores)
    return rows


def patch(source):
    """Keep the notebook's news, squad constraints, narration and rendering intact."""
    assignment = next(line for line in source.splitlines() if line.startswith("_VX_MODULE_SOURCE = "))
    code = ast.literal_eval(assignment.split("=", 1)[1].strip())

    def change(old, new):
        nonlocal code
        if code.count(old) != 1:
            raise ValueError("Unexpected WC/FH optimizer revision")
        code = code.replace(old, new)

    change('self.boot = boot or self.client.get(API + "bootstrap-static/", required=True)',
           'from wc_fh.v3.binding import prepare\n        self.boot, fixtures = prepare(self)')
    change('canonical_fdr(boot, self.fixtures, self.cfg, self.now)', '(self.future_rows, None)')
    change('FDRStore(self.fixtures, self.teams, raw_fdr, reason)',
           'FDRStore([f for f in self.fixtures if f["id"] in future_ids], self.teams, raw_fdr, reason)')
    change('self.fdr = FDRStore(', '''if self.target != self.audit["v3"]["start_gameweek"]:
            raise ValueError("Deadline changed during projection")
        future_ids = {r["fixture_id"] for r in raw_fdr}
        self.fdr = FDRStore(''')
    change('self.fdr = FDRStore([f for f in self.fixtures if f["id"] in future_ids], self.teams, raw_fdr, reason)',
           'self.fdr = FDRStore([f for f in self.fixtures if f["id"] in future_ids], self.teams, raw_fdr, reason)\n        self.fdr.target_gw = self.target')
    change('VORTEX DAY-3 GitHub Phase 1–4', 'VORTEX local FPL-FDR')
    change('a = attack_fdr(m["model_lambda_" + side]) if m else None', 'a = m["attack_fdr_" + side]')
    change('d = defence_fdr(cs) if m else None', 'd = m["defence_fdr_" + side]')
    start = code.index('            total_mins = float', code.index('    def _projections('))
    end = code.index('            pool.append(dict(p,', start)
    code = code[:start] + '''            from wc_fh.v3.binding import weeks
            projected = weeks(self, pid, tid, pos)
            if not projected:
                continue
            rows.extend(projected)
''' + code[end:]
    change('p_start=role["p_start"], expected_minutes=role["base_minutes"]',
           'p_start=projected[0]["p_start"], expected_minutes=projected[0]["expected_minutes"]')
    start = code.index('        self.audit["projection_model"] =')
    end = code.index('        self.scores = pd.DataFrame(rows)', start)
    code = code[:start] + '''        self.audit["projection_model"] = dict(version="V3", features=["local FPL-FDR", "V3 player model"], limitations=["Projected estimates"])
''' + code[end:]
    compile(code, "vortex_wildcard.py", "exec")
    return source.replace(assignment, "_VX_MODULE_SOURCE = " + repr(code))
