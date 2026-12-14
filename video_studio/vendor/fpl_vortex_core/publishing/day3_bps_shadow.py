"""Calculate selected Day 3 BPS input features privately, never a forecast."""
from argparse import ArgumentParser
import hashlib
import json
from pathlib import Path

from ..adapters.day3_bps import profiles
from ..benchmark.fdr_cycle import canonical
from ..ingestion.original_day3_feature_evidence import capture_role_inputs
from ..ingestion.point_in_time import instant

# Exact canonical JSON digest in the verified Dec 8 producer manifest.
REFERENCE_SHA = "edfb4b5fb03d595d9f0dad1bfddc3739aa4d8ac84d6c75b2ac080ac5474fd03c"


def evaluate(source, *, reference=None):
    if source["stage"]!="OFFICIAL_DAY3_ROLE_INPUTS_ONLY" or not instant(source["cutoff"])<instant(source["deadline"]):
        raise ValueError("Verified pre-deadline capture required")
    roster={row["player_code"]:row["position"] for row in source["rows"]}
    if len(roster)!=len(source["rows"]):
        raise ValueError("Duplicate player identity in admitted roster")
    incoming=source["day3_bps"]
    fit=profiles(incoming["settled_rows"],roster=roster,season=incoming["season"],
                 settled_gameweeks=source["history_gws"],target_gw=source["target_gw"])
    report={"scope":"official_input_BPS_shadow_not_selected_v3","season":incoming["season"],
            "target_gw":source["target_gw"],"cutoff":source["cutoff"],"deadline":source["deadline"],
            "source_sha256":source["source_sha256"],"input_rows":len(incoming["settled_rows"]),
            "settled_gameweeks":source["history_gws"],"players":len(fit),
            "full_fixture_bonus_and_selected_v3_recomputed":False,"production_release_enabled":False}
    # JSON has string dictionary keys; hash the exact serializable features.
    payload=canonical({str(k):v for k,v in fit.items()})
    report["feature_sha256"]=hashlib.sha256(payload).hexdigest()
    if reference is not None:
        if hashlib.sha256(canonical(reference)).hexdigest()!=REFERENCE_SHA or report["target_gw"]!=15:
            raise ValueError("Comparison requires the known frozen GW15 reference")
        old={row["player_code"]:row for row in reference}
        if len(old)!=len(reference) or old.keys()!=fit.keys():
            raise ValueError("Frozen reference has a different roster")
        report["reference_feature_table_sha256"]=REFERENCE_SHA
        checks={}
        fields=next(iter(fit.values())).keys()
        for k in fields:
            diffs=[abs(row[k]-old[code][k]) for code,row in fit.items()]
            checks[k]={"compared":len(diffs),"equal_to_1e_9":sum(d<=1e-9 for d in diffs),"max_abs":max(diffs)}
        report["frozen_cross_source_comparison"]=checks
    return payload, report


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--output",type=Path,required=True)
    cli.add_argument("--receipt",type=Path,required=True)
    cli.add_argument("--reference",type=Path)
    args=cli.parse_args()
    source=capture_role_inputs(include_bps_history=True)
    ref=json.loads(args.reference.read_bytes()) if args.reference else None
    payload,report=evaluate(source,reference=ref)
    with args.output.open("xb") as target:
        target.write(payload)
    with args.receipt.open("x") as target:
        json.dump(report,target,allow_nan=False,indent=2)
        target.write("\n")
