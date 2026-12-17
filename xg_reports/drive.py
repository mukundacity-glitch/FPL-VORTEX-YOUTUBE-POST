"""Update existing Drive objects by ID, never create a duplicate by name."""
import argparse
import hashlib
import json
import mimetypes
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from run import REPORTS

ROOT_ID="1XxDY1EDW2yytBo5X5oDpmzjLnh2EWKlM"
FOLDER="application/vnd.google-apps.folder"
FILES=("1.png","1.txt","1.metadata.json","1.layout.json","status.json")
def required(name):
    value=os.environ.get(name,"").strip()
    if not value:
        raise RuntimeError("Missing configured credential: "+name)
    return value

def find(service,parent,name):
    safe=name.replace("\\","\\\\").replace("'","\\'")
    query=f"'{parent}' in parents and name = '{safe}' and trashed = false"
    response=service.files().list(q=query,fields="nextPageToken,files(id,name,mimeType,md5Checksum,size)",
                                  pageSize=100).execute(num_retries=3)
    rows=response.get("files",[])
    if len(rows)>1 or response.get("nextPageToken"):
        raise RuntimeError("Duplicate Drive objects; refusing ambiguous overwrite: "+name)
    return rows[0] if rows else None

def folder(service,parent,name,create=False):
    row=find(service,parent,name)
    if row:
        if row["mimeType"]!=FOLDER:
            raise ValueError("Drive path is not a folder: "+name)
        return row["id"]
    if not create:
        raise ValueError("Existing output folder missing: "+name)
    return service.files().create(body={"name":name,"mimeType":FOLDER,"parents":[parent]},
                                  fields="id").execute(num_retries=3)["id"]

def put(service,parent,path,create=False):
    from googleapiclient.http import MediaFileUpload
    path=Path(path);name=path.name;existing=find(service,parent,name)
    if existing and existing["mimeType"].startswith("application/vnd.google-apps."):
        raise ValueError("Refusing to replace native Drive object: "+name)
    if not existing and not create:
        raise ValueError("Existing Drive report file missing: "+name)
    size=path.stat().st_size
    digest=hashlib.md5(path.read_bytes(),usedforsecurity=False).hexdigest()
    media=MediaFileUpload(str(path),mimetype=mimetypes.guess_type(name)[0] or "application/octet-stream",resumable=True)
    if existing:
        ident=existing["id"]
        if existing.get("md5Checksum")!=digest or int(existing.get("size",-1))!=size:
            service.files().update(fileId=ident,media_body=media,fields="id").execute(num_retries=3)
    else:
        ident=service.files().create(body={"name":name,"parents":[parent]},media_body=media,fields="id").execute(num_retries=0)["id"]
    verified=find(service,parent,name)
    if not verified or verified["id"]!=ident or verified.get("md5Checksum")!=digest or int(verified.get("size",-1))!=size:
        raise RuntimeError("Drive delivery checksum/identity mismatch: "+name)
    return {"id":ident,"md5":digest,"size":size}

def service_client():
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build
    cred=Credentials(token=None,refresh_token=required("GOOGLE_OAUTH_REFRESH_TOKEN"),
                     token_uri="https://oauth2.googleapis.com/token",
                     client_id=required("GOOGLE_OAUTH_CLIENT_ID"),client_secret=required("GOOGLE_OAUTH_CLIENT_SECRET"),
                     scopes=["https://www.googleapis.com/auth/drive"])
    cred.refresh(Request())
    return build("drive","v3",credentials=cred,cache_discovery=False)

def deliver(output):
    status=json.loads((output/"delivery_status.json").read_text())
    if status["status"]!="ready":
        raise ValueError("Only completed reports may be delivered")
    service=service_client()
    root=service.files().get(fileId=ROOT_ID,fields="id,mimeType,trashed").execute(num_retries=3)
    if root["id"]!=ROOT_ID or root.get("trashed") or root["mimeType"]!=FOLDER:
        raise ValueError("Incorrect Drive output root")
    targets={}
    for name in REPORTS+("GW_TARGETS",):
        local=output/name
        if not json.loads((local/"status.json").read_text()).get("current"):
            raise ValueError("Refusing non-current report: "+name)
        expected=set(FILES) if name in REPORTS else {"metadata.json","status.json"}|{f"Analysis {i}{ext}" for i in range(1,4) for ext in (".png",".txt",".layout.json")}
        if name in ("xG","DEFCON","OWNERSHIP","NEXT6_XPTS"):
            expected.add("player_comparison.csv")
        if any(not (local/f).is_file() or not (local/f).stat().st_size for f in expected):
            raise ValueError("Incomplete output set: "+name)
        target=folder(service,ROOT_ID,name,create=name=="GW_TARGETS")
        for filename in sorted(expected):
            if name in REPORTS and not find(service,target,filename):
                raise ValueError("Missing incumbent file; no duplicate creation: "+name+"/"+filename)
        targets[name]=(target,expected)
    # All existing report IDs preflighted before updating any report files.
    with TemporaryDirectory() as tmp:
        pending=Path(tmp)/"delivery_status.json"
        pending.write_text(json.dumps(dict(status,status="uploading"))+"\n")
        put(service,ROOT_ID,pending,create=True)
        receipt={}
        for name,(target,expected) in targets.items():
            for filename in sorted(expected,key=lambda f:(f=="status.json",f)):
                receipt[name+"/"+filename]=put(service,target,output/name/filename,create=name=="GW_TARGETS")
        if (output/"run_status.json").is_file():
            receipt["run_status.json"]=put(service,ROOT_ID,output/"run_status.json")
        pending.write_text(json.dumps(dict(status,status="ready",verified_files=receipt),indent=2)+"\n")
        put(service,ROOT_ID,pending,create=True)
    print("All nine report folders verified by existing Drive file ID, size and checksum.")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("output",type=Path)
    deliver(p.parse_args().output.resolve())
