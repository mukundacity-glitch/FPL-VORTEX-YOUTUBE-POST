"""No-publish CI proof of the current expert collector and canonical ID binding."""
import subprocess
from .data import load_repo
from .expert_panel import collect, parse_panel, shortlist

def main():
    revision=subprocess.check_output(["git","ls-remote","https://github.com/mukundacity-glitch/MY-FPL-DATA.git","refs/heads/main"],text=True,timeout=30).split()[0]
    data=load_repo(revision)
    gw=data["manifest"]["next_gameweek"]
    evidence=parse_panel(collect(),data["bootstrap"],gw)
    players=shortlist(evidence)
    if len(players)!=30 or len({p for p,_ in players})!=30:
        raise RuntimeError("Expert release shortlist not complete")
    print(f"PASS Day 2 live expert collector: GW{gw}; {evidence['reported_experts']} reported experts; 30 distinct canonical identities; no render/upload.")
