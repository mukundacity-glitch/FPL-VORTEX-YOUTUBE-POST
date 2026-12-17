"""Deliver only reviewed reports; Drive is not an executable source."""
import argparse
import json
import os
import subprocess
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from run import REPORTS

def required(name):
    value=os.environ.get(name,"").strip()
    if not value:
        raise RuntimeError("Missing configured credential: "+name)
    return value

def deliver(output):
    status=json.loads((output/"delivery_status.json").read_text())
    if status["status"]!="ready":
        raise ValueError("Only completed reports may be delivered")
    for name in REPORTS+("GW_TARGETS",):
        if not json.loads((output/name/"status.json").read_text()).get("current"):
            raise ValueError("Refusing non-current report: "+name)
    client=required("GOOGLE_OAUTH_CLIENT_ID")
    secret=required("GOOGLE_OAUTH_CLIENT_SECRET")
    refresh=required("GOOGLE_OAUTH_REFRESH_TOKEN")
    body=urlencode({"client_id":client,"client_secret":secret,"refresh_token":refresh,
                    "grant_type":"refresh_token"}).encode()
    with urlopen(Request("https://oauth2.googleapis.com/token",data=body,method="POST"),timeout=45) as response:
        raw=json.load(response)
    token={"access_token":raw["access_token"],"token_type":raw.get("token_type","Bearer"),
           "refresh_token":refresh,"expiry":(datetime.now(timezone.utc)+timedelta(
            seconds=max(60,int(raw.get("expires_in",3600))-60))).isoformat()}
    with tempfile.TemporaryDirectory() as td:
        cfg=Path(td)/"rclone.conf"
        cfg.write_text("\n".join(["[vortex]","type = drive","scope = drive",
              "client_id = "+client,"client_secret = "+secret,"token = "+json.dumps(token),""]))
        cfg.chmod(0o600)
        def cmd(*args):
            subprocess.run(["rclone","--config",str(cfg),*args],check=True)
        remote="vortex:FPL_xG_Mix"
        # Mark delivery in progress before overwriting any old current outputs.
        pending=Path(td)/"delivery_status.json"
        pending.write_text(json.dumps(dict(status,status="uploading"))+"\n")
        cmd("copyto",str(pending),remote+"/delivery_status.json")
        for name in REPORTS+("GW_TARGETS",):
            cmd("copy",str(output/name),remote+"/"+name,"--checksum")
            cmd("check",str(output/name),remote+"/"+name,"--one-way")
        # Existing notebook's status is retained, and no _assets/cache files are uploaded.
        if (output/"run_status.json").is_file():
            cmd("copyto",str(output/"run_status.json"),remote+"/run_status.json")
        cmd("copyto",str(output/"delivery_status.json"),remote+"/delivery_status.json")
        cmd("check",str(output),remote,"--one-way","--include","/delivery_status.json")
    print("All nine report folders delivered and checksum-checked.")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("output",type=Path)
    deliver(p.parse_args().output.resolve())
