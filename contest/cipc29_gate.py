#!/usr/bin/env python3
"""Authenticate byte-boundary checkpoint and verify exact continuation on a new runner."""
import hashlib,json,pathlib,subprocess,os,shutil,sys
from cipc26_experiment import source
P=pathlib.Path
N=3*1024*1024+17
CUT=1024*1024+17
def sha(p):
    with P(p).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def call(*a,**kw):return subprocess.run(list(map(str,a)),check=True,**kw)
def write(p,x):P(p).write_text(json.dumps(x,sort_keys=True,indent=2)+"\n")
def load(p):return json.loads(P(p).read_text())
def xz(src,dst):
    with P(dst).open("wb") as f:call("xz","-1","-c",src,stdout=f)
def unxz(src,dst):
    with P(dst).open("wb") as f:call("xz","-dc",src,stdout=f)
def env(ring):return dict(os.environ,CROWN_HISTORY=str(P("history.tmp").resolve()),CROWN_HISTORY_RING=str(ring))
def meters(p):
    return ["|".join(x for x in l.split("|") if not x.startswith(("phase=","table_bytes="))) for l in P(p).read_text().splitlines() if l.startswith(("HIERARCHY_METER|","BOUNDED_MATCH|","CALIBRATED_METER|","COLLECTIVE_METER|"))]
def freeze():
    out=P("frozen");out.mkdir();src=source(0,N)
    raw=P("input.bin").read_bytes()
    P("prefix.bin").write_bytes(raw[:CUT]);P("tail.bin").write_bytes(raw[CUT:])
    del raw
    d=load("bundle/A.json");shutil.copyfile("bundle/A.key.xz",out/"A.key.xz")
    assert sha(out/"A.key.xz")==d["key_xz_sha256"]
    unxz(out/"A.key.xz","A.key");assert sha("A.key")==d["raw_sha256"]
    with (out/"reference.log").open("w") as log:call("bundle/crown","encode","input.bin","reference.bin",11,"A.key",stdout=log)
    with (out/"freeze.log").open("w") as log:call("./checkpoint","freeze","prefix.bin",out/"prefix.wire","A.key",CUT,N,"state.bin",env=env(65536),stdout=log)
    assert sha("history.tmp")==sha("prefix.bin") and P("history.tmp").stat().st_size==CUT
    shutil.copyfile("checkpoint",out/"checkpoint")
    xz("state.bin",out/"state.xz");xz("history.tmp",out/"history.xz")
    m={"status":"FROZEN","source":src,"cut":CUT,"total":N,"source_tail_sha256":sha("tail.bin"),"history_sha256":sha("history.tmp"),"state_sha256":sha("state.bin"),"state_bytes":P("state.bin").stat().st_size,"state_xz_bytes":(out/"state.xz").stat().st_size,"history_xz_bytes":(out/"history.xz").stat().st_size,"prefix_wire_sha256":sha(out/"prefix.wire"),"prefix_wire_bytes":(out/"prefix.wire").stat().st_size,"reference_wire_sha256":sha("reference.bin"),"reference_wire_bytes":P("reference.bin").stat().st_size,"reference_meters":meters(out/"reference.log"),"key_sha256":sha("A.key"),"runtime_sha256":sha(out/"checkpoint")}
    write(out/"EXPECT.json",m)
    for p in ("input.bin","prefix.bin","tail.bin","history.tmp","state.bin","A.key","reference.bin"):P(p).unlink()
    print("CHECKPOINT_FREEZE|"+json.dumps(m,sort_keys=True),flush=True)
def resume():
    f=P("frozen");out=P("resumed");out.mkdir();m=load(f/"EXPECT.json")
    assert m["status"]=="FROZEN" and m["cut"]==CUT and m["total"]==N
    assert sha(f/"checkpoint")==m["runtime_sha256"] and sha(f/"prefix.wire")==m["prefix_wire_sha256"]
    unxz(f/"state.xz","state.bin");unxz(f/"history.xz","history.tmp");unxz(f/"A.key.xz","A.key")
    assert sha("state.bin")==m["state_sha256"] and sha("history.tmp")==m["history_sha256"] and sha("A.key")==m["key_sha256"]
    src=source(0,N);assert src==m["source"]
    with open("input.bin","rb") as r,open("tail.bin","wb") as w:
        r.seek(CUT);shutil.copyfileobj(r,w,1<<20)
    P("input.bin").unlink();assert sha("tail.bin")==m["source_tail_sha256"]
    # Only the suffix and the paid restart checkpoint are used by resumed encoder.
    os.chmod(f/"checkpoint",0o755)
    with (out/"resume.log").open("w") as log:call(f/"checkpoint","resume","tail.bin","tail.wire","A.key",N-CUT,N,"state.bin",env=env(131072),stdout=log)
    assert not P("history.tmp").exists()
    with (out/"complete.wire").open("wb") as w:
        for p in (f/"prefix.wire",P("tail.wire")):
            with p.open("rb") as r:shutil.copyfileobj(r,w,1<<20)
    assert sha(out/"complete.wire")==m["reference_wire_sha256"] and (out/"complete.wire").stat().st_size==m["reference_wire_bytes"]
    assert meters(out/"resume.log")==m["reference_meters"]
    shutil.copyfile(f/"checkpoint",out/"checkpoint");shutil.copyfile(f/"A.key.xz",out/"A.key.xz")
    m["status"]="RESUMED";write(out/"EXPECT.json",m)
    for p in ("state.bin","A.key","tail.bin","tail.wire"):P(p).unlink()
    print("CHECKPOINT_RESUME|exact_reference_wire=1|exact_meters=1|status=PASS",flush=True)
def play():
    f=P("resumed");out=P("checkpoint-play");out.mkdir();m=load(f/"EXPECT.json");assert m["status"]=="RESUMED"
    assert not P("source-tools").exists() and not P("history.tmp").exists()
    assert sha(f/"checkpoint")==m["runtime_sha256"] and sha(f/"complete.wire")==m["reference_wire_sha256"]
    unxz(f/"A.key.xz","A.key");assert sha("A.key")==m["key_sha256"]
    os.chmod(f/"checkpoint",0o755)
    with (out/"play.log").open("w") as log:call(f/"checkpoint","decode",f/"complete.wire","restored.bin","A.key",N,env=env(262144),stdout=log)
    assert sha("restored.bin")==m["source"]["sha256"] and P("restored.bin").stat().st_size==N
    assert meters(out/"play.log")==m["reference_meters"] and not P("history.tmp").exists()
    P("restored.bin").unlink();P("A.key").unlink()
    m["status"]="PASS";m["scope"]="ONE_RESTART_INHERITED_A_KEY_SMALL_REAL_STREAM";m["restart_state_and_history_xz_bytes"]=m["state_xz_bytes"]+m["history_xz_bytes"];m["exact_reference_wire"]=True;m["exact_source"]=True
    write(out/"RESULT.json",m)
    print("CHECKPOINT_PLAY|"+json.dumps({k:m[k] for k in ("status","total","cut","state_bytes","state_xz_bytes","history_xz_bytes","restart_state_and_history_xz_bytes","reference_wire_bytes","exact_reference_wire","exact_source")},sort_keys=True),flush=True)
if __name__=="__main__":
    {"freeze":freeze,"resume":resume,"play":play}[sys.argv[1]]()
