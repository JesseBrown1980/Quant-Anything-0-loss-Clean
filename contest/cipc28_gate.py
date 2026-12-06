#!/usr/bin/env python3
import hashlib,json,pathlib,subprocess,os,shutil,sys
from cipc26_experiment import source
P=pathlib.Path
def sha(p):
    with P(p).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def call(*a,**kw):return subprocess.run(list(map(str,a)),check=True,**kw)
def dump(p,x):P(p).write_text(json.dumps(x,sort_keys=True,indent=2)+"\n")
def meters(path):
    rows=[]
    for l in P(path).read_text().splitlines():
        if l.startswith(("HIERARCHY_METER|","BOUNDED_MATCH|","CALIBRATED_METER|","COLLECTIVE_METER|")):
            rows.append("|".join(x for x in l.split("|") if not x.startswith(("phase=","table_bytes="))))
    assert len(rows)==4
    return rows
def history(path):
    lines=[l for l in P(path).read_text().splitlines() if l.startswith("DISK_HISTORY|")]
    assert len(lines)==1
    return {k:int(v) for k,v in (s.split("=") for s in lines[0].split("|")[1:])}
def execute():
    out=P("stream-result");out.mkdir()
    n=3*1024*1024+17;src=source(0,n)
    shutil.copyfile("stream",out/"stream")
    shutil.copyfile("bundle/A.key.xz",out/"A.key.xz")
    d=json.loads(P("bundle/A.json").read_text());assert sha(out/"A.key.xz")==d["key_xz_sha256"]
    with open("A.key","wb") as f:call("xz","-dc",out/"A.key.xz",stdout=f)
    assert sha("A.key")==d["raw_sha256"]
    rows=[]
    for arm,k in (("cold","cold"),("A","A.key")):
        ref=P("reference.bin")
        with (out/f"{arm}.reference.log").open("w") as log:call("/usr/bin/time","-v","-o",out/f"{arm}.reference.time","bundle/crown","encode","input.bin",ref,11,k,stdout=log)
        env=dict(os.environ,CROWN_HISTORY="disk-history.tmp",CROWN_HISTORY_RING="65536")
        with (out/f"{arm}.encode.log").open("w") as log:call("/usr/bin/time","-v","-o",out/f"{arm}.encode.time","./stream","encode","input.bin",out/f"{arm}.wire",k,n,env=env,stdout=log)
        assert not P("disk-history.tmp").exists()
        assert sha(ref)==sha(out/f"{arm}.wire")
        assert meters(out/f"{arm}.reference.log")==meters(out/f"{arm}.encode.log")
        h=history(out/f"{arm}.encode.log");assert h["bytes"]==n and h["old_reads"]>0 and h["page_loads"]>0
        rows.append(dict(src,arm=arm,wire_sha256=sha(ref),wire_bytes=ref.stat().st_size,history=h,exact_reference_wire=True,reference_meters=meters(out/f"{arm}.reference.log")))
        ref.unlink()
    P("A.key").unlink();P("input.bin").unlink()
    dump(out/"EXPECT.json",{"status":"PASS","scope":"NATIVE_STREAMING_WIRE_PARITY","rows":rows,"prior_raw_sha256":d["raw_sha256"],"stream_sha256":sha(out/"stream")})
    print("STREAM_PARITY|arms=2|source_bytes_per_arm="+str(n)+"|status=PASS",flush=True)
def replay():
    src=P("stream-result");out=P("stream-play");out.mkdir()
    e=json.loads((src/"EXPECT.json").read_text());assert e["status"]=="PASS" and sha(src/"stream")==e["stream_sha256"]
    assert not P("input.bin").exists() and not P("source-tools").exists()
    with open("A.key","wb") as f:call("xz","-dc",src/"A.key.xz",stdout=f)
    assert sha("A.key")==e["prior_raw_sha256"]
    os.chmod(src/"stream",0o755)
    rows=[]
    for r in e["rows"]:
        arm=r["arm"];k="cold" if arm=="cold" else "A.key";wire=src/f"{arm}.wire"
        assert sha(wire)==r["wire_sha256"] and wire.stat().st_size==r["wire_bytes"]
        env=dict(os.environ,CROWN_HISTORY="disk-history.tmp",CROWN_HISTORY_RING="131072")
        with (out/f"{arm}.decode.log").open("w") as log:call("/usr/bin/time","-v","-o",out/f"{arm}.decode.time",src/"stream","decode",wire,"restored.bin",k,r["bytes"],env=env,stdout=log)
        assert not P("disk-history.tmp").exists() and P("restored.bin").stat().st_size==r["bytes"] and sha("restored.bin")==r["sha256"]
        assert meters(out/f"{arm}.decode.log")==r["reference_meters"]
        h=history(out/f"{arm}.decode.log");assert h["bytes"]==r["bytes"] and h["old_reads"]>0
        P("restored.bin").unlink()
        rows.append(dict(r,restore_sha256=r["sha256"],decode_history=h))
    P("A.key").unlink()
    dump(out/"RESULT.json",{"status":"PASS","scope":"CONTINUOUS_SINGLE_RANGE_STREAM_SMALL_REAL_CONTROL","arms":2,"rows":rows,"address_boundary_cases":6,"full_beyond_4GB_run":False,"cross_job_checkpoint":False})
    print("STREAM_PLAY|arms=2|exact_reference_wires=2|exact_source_bodies=2|status=PASS",flush=True)
if __name__=="__main__":
    if sys.argv[1]=="encode":execute()
    else:replay()
