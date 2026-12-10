"""Reusable harness: isolate candidates and capture predictions before settlement."""
from copy import deepcopy
from ..ingestion.point_in_time import load_as_of, instant


def walk_forward(deadlines, archive, candidates, settle):
    ordered = sorted(deadlines, key=instant)
    if not ordered:
        raise ValueError("No deadlines")
    if len({instant(d) for d in ordered}) != len(ordered):
        raise ValueError("Duplicate deadlines")
    factories = tuple(candidates)
    if not factories:
        raise ValueError("No candidates")
    results = []
    expected_ids = None
    for deadline in ordered:
        evidence = load_as_of(archive, deadline, match_target=True)
        target_deadline = evidence["payload"].get("target_deadline")
        if target_deadline is not None and instant(target_deadline) != instant(deadline):
            raise ValueError("Evidence targets a different benchmark deadline")
        predictions = {}
        for factory in factories:
            model = factory()
            model_id = model.model_id
            if not isinstance(model_id, str) or not model_id.strip():
                raise ValueError("Invalid candidate identity")
            if model_id in predictions:
                raise ValueError("Duplicate candidate")
            if expected_ids is not None and model_id != expected_ids[len(predictions)]:
                raise ValueError("Candidate identity changed")
            predictions[model_id] = deepcopy(model.predict(deepcopy(evidence)))
        if expected_ids is None:
            expected_ids = tuple(predictions)
        outcomes = deepcopy(settle(deadline))
        results.append({"deadline": deadline, "predictions": predictions, "outcomes": outcomes})
    return results


EVIDENCE_CLASSES = ("authenticated_deadline_snapshot", "historical_reconstruction")


def supervised_folds(snapshots, settlements, factories, *, feature_columns, target_columns,
                     horizons=(1,3,5,6,8,10)):
    """Walk-forward supervised model contract with outcomes isolated from predict.

    Each snapshot contains season, origin_gw, horizon, entity_id, deadline,
    available_at, evidence_class, rules_version, features (flat explicit allowlist).
    Settlement has the same four-part key, rules_version, settled_at and targets.
    Targets must describe the complete window; partial windows are never fitted.
    Factories produce fresh models with model_id, fit(list[features],list[targets])
    and predict(list[features]). Predictions are returned before outcomes attach.
    No automatic promotion is performed. Snapshot provenance must be established
    by the upstream archive verifier, not inferred from row timestamps alone.
    """
    from math import isfinite
    feature_columns, target_columns = tuple(feature_columns), tuple(target_columns)
    if (not feature_columns or not target_columns or len(set(feature_columns))!=len(feature_columns)
            or len(set(target_columns))!=len(target_columns)
            or set(feature_columns)&set(target_columns)):
        raise ValueError("Feature and label schemas must be disjoint and explicit")
    factories=tuple(factories)
    if not factories:
        raise ValueError("No candidate factories")
    horizons=tuple(horizons)
    if not horizons or len(set(horizons))!=len(horizons) or any(type(h) is not int or not 1<=h<=38 for h in horizons):
        raise ValueError("Invalid supported horizons")

    def key(row):
        s,g,h,e=(row[k] for k in ("season","origin_gw","horizon","entity_id"))
        if (not isinstance(s,str) or not s or type(g) is not int or not 1<=g<=38
                or type(h) is not int or h not in horizons or type(e) is not int or e<1):
            raise ValueError("Invalid forecast row key")
        return s,g,h,e

    def numeric(values, columns):
        if not isinstance(values,dict) or set(values)!=set(columns):
            raise ValueError("Unexpected or missing model columns")
        if any(type(v) not in (int,float) or not isfinite(v) for v in values.values()):
            raise ValueError("Model fields must be finite numeric measurements")
        return [values[c] for c in columns]

    features={}
    clocks={}
    for row in snapshots:
        k=key(row)
        if k in features or row["evidence_class"] not in EVIDENCE_CLASSES or not row["rules_version"]:
            raise ValueError("Duplicate row or unknown evidence class/rules")
        if set(row)!={"season","origin_gw","horizon","entity_id","deadline","available_at",
                      "evidence_class","rules_version","features"}:
            raise ValueError("Unexpected feature row fields")
        if instant(row["available_at"])>=instant(row["deadline"]):
            raise ValueError("Post-deadline feature evidence")
        stamp=instant(row["deadline"])
        if k[:2] in clocks and clocks[k[:2]]!=stamp:
            raise ValueError("Conflicting deadlines for forecast origin")
        clocks[k[:2]]=stamp
        features[k]=(deepcopy(row),numeric(row["features"],feature_columns))
    ordered=sorted(clocks,key=clocks.get)
    if len(set(clocks.values()))!=len(clocks) or ordered!=sorted(ordered):
        raise ValueError("Forecast origin chronology differs from season/gameweek order")

    outcomes={}
    for row in settlements:
        k=key(row)
        if k in outcomes or set(row)!={"season","origin_gw","horizon","entity_id",
                    "rules_version","settled_at","targets","complete"}:
            raise ValueError("Duplicate or unexpected settlement row")
        if k not in features or row["rules_version"]!=features[k][0]["rules_version"]:
            raise ValueError("Outcome lacks matching features/scoring rules")
        if type(row["complete"]) is not bool or instant(row["settled_at"])<=clocks[k[:2]]:
            raise ValueError("Invalid label settlement chronology")
        if row["complete"] and k[1]+k[2]-1>38:
            raise ValueError("Truncated season window cannot be a complete label")
        end_clock=clocks.get((k[0],min(38,k[1]+k[2]-1)))
        if end_clock is not None and instant(row["settled_at"])<=end_clock:
            raise ValueError("Label settled before final target deadline")
        outcomes[k]=(deepcopy(row),numeric(row["targets"],target_columns))

    result=[]
    expected_ids=None
    for season,origin in ordered:
        cutoff=clocks[season,origin]
        for h in horizons:
            test=sorted(k for k in features if k[:3]==(season,origin,h))
            if not test:
                continue
            truncated=origin+h-1>38
            # Label timing is authoritative even for prior-season rows.
            train=sorted(k for k,(row,_) in outcomes.items()
                         if k[2]==h and row["complete"] and k[1]+h-1<=38
                         and (k[0]<season or (k[0]==season and k[1]+h-1<origin))
                         and instant(row["settled_at"])<cutoff
                         and features[k][0]["rules_version"]==features[test[0]][0]["rules_version"])
            if any(features[k][0]["rules_version"]!=features[test[0]][0]["rules_version"] for k in test):
                raise ValueError("Mixed scoring rules in test fold")
            evidence=sorted({features[k][0]["evidence_class"] for k in test+train})
            entry=dict(season=season,origin_gw=origin,horizon=h,deadline=cutoff.isoformat(),
                       horizon_status="truncated" if truncated else "complete",
                       evidence_classes=evidence,rules_version=features[test[0]][0]["rules_version"],
                       training_rows=len(train),entities=[k[3] for k in test],predictions={})
            if train:
                ids=[]
                for factory in factories:
                    model=factory()
                    name=model.model_id
                    if not isinstance(name,str) or not name or name in ids:
                        raise ValueError("Invalid or duplicate model identity")
                    ids.append(name)
                    model.fit([deepcopy(features[k][1]) for k in train],
                              [deepcopy(outcomes[k][1]) for k in train])
                    pred=list(model.predict([deepcopy(features[k][1]) for k in test]))
                    if len(pred)!=len(test):
                        raise ValueError("Prediction row count differs from frozen features")
                    entry["predictions"][name]=[numeric(dict(p),target_columns) for p in pred]
                if expected_ids is not None and ids!=expected_ids:
                    raise ValueError("Model identities changed between folds")
                expected_ids=ids
            # Only the evaluator gets actuals; missing settlements remain missing.
            entry["settlements"]=[deepcopy(outcomes[k][0]) if k in outcomes else None for k in test]
            result.append(entry)
    return result
