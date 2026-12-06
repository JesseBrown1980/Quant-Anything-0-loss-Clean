#!/usr/bin/env python3
"""Test lossless cold-reference delta transforms on accepted real states.
No previous training bytes required. Compare all costs, retain best choice.
"""
import json,pathlib,subprocess,tempfile,tarfile
from transfer_learning import W,sha,require,tarwrite
P=pathlib.Path
exe=(W/"ix-delta-resume").resolve()
out=P("compact-result");out.mkdir()
def call(*args,raw=None,check=True):
    return subprocess.run([str(x) for x in args],input=raw,capture_output=True,check=check,timeout=900)
def read_pkg(path,row):
    require(path.stat().st_size==row["package_bytes"] and sha(path.read_bytes())==row["package_sha256"])
    with tarfile.open(path,"r:") as t:
        ms=t.getmembers();require(len({v.name for v in ms})==len(ms) and all(v.isfile() and P(v.name).name==v.name for v in ms))
        data={v.name:t.extractfile(v).read() for v in ms}
    manifest=json.loads(data.pop("MANIFEST.json"))
    require(manifest["members"]=={k:sha(v) for k,v in data.items()})
    return data,manifest
r=json.loads(P("accepted-warm/RESULT.json").read_text())
require(r["status"]=="PASS" and r["scope"]=="FIXED_CATALOG_REAL_PREDICTOR_RESUME")
rows=[]
for row in r["rows"]:
    if row["mode"]!="warm":continue
    domain=row["domain"]
    items,m=read_pkg(P("accepted-warm")/f"{domain}-warm.tar",row)
    require(set(items)=={"ix","glyph.bin","bank.bin","stream.bin","state.xz"})
    with tempfile.TemporaryDirectory() as td:
        d=P(td);gp=d/"glyph.bin";bp=d/"bank.bin";gp.write_bytes(items["glyph.bin"]);bp.write_bytes(items["bank.bin"])
        raw=d/"state.bin";raw.write_bytes(call("xz","-dc",raw=items["state.xz"]).stdout)
        require(raw.stat().st_size==row["checkpoint_raw_bytes"] and len(items["state.xz"])==row["checkpoint_bytes"])
        original=raw.read_bytes();candidates={"original":items["state.xz"]}
        receipts={}
        for mode in ("dense","sparse"):
            delta=d/"delta.bin";restored=d/"restored.bin"
            z=call(exe,"delta-"+mode,gp,bp,raw,delta);receipts[mode]=z.stdout.decode().strip()
            packed=call("xz","-3","-c",delta).stdout
            candidates[mode]=packed
            delta.write_bytes(call("xz","-dc",raw=packed).stdout)
            call(exe,"delta-restore",gp,bp,delta,restored)
            require(restored.read_bytes()==original)
            # Corrupt the target digest and separately append invalid trailing data.
            b=delta.read_bytes();bad=bytearray(b);bad[49]^=1;delta.write_bytes(bad)
            require(call(exe,"delta-restore",gp,bp,delta,restored,check=False).returncode!=0)
            delta.write_bytes(b+b"x")
            require(call(exe,"delta-restore",gp,bp,delta,restored,check=False).returncode!=0)
        sizes={k:len(v) for k,v in candidates.items()}
        mode=min(candidates,key=lambda k:(len(candidates[k]),k!="original",k))
        packed=candidates[mode]
        selected=d/"selected.bin";selected.write_bytes(call("xz","-dc",raw=packed).stdout)
        if mode!="original":
            call(exe,"delta-restore",gp,bp,selected,d/"selected-state.bin")
            selected=d/"selected-state.bin"
        require(selected.read_bytes()==original)
        z=call(exe,"real-decode",gp,bp,selected,raw=items["stream.bin"])
        require(len(z.stdout)==m["raw_bytes"] and sha(z.stdout)==m["raw_sha256"] and z.stderr.decode().strip()==m["state_receipt"])
        members={"ix":exe.read_bytes(),"glyph.bin":items["glyph.bin"],"bank.bin":items["bank.bin"],"stream.bin":items["stream.bin"],"checkpoint.xz":packed}
        man={"domain":domain,"mode":mode,"state_sha256":sha(original),"raw_bytes":m["raw_bytes"],"raw_sha256":m["raw_sha256"],"state_receipt":m["state_receipt"],"members":{k:sha(v) for k,v in members.items()}}
        members["MANIFEST.json"]=(json.dumps(man,sort_keys=True)+"\n").encode()
        pkg=out/f"{domain}.tar";tarwrite(pkg,members)
        rec={"domain":domain,"mode":mode,"checkpoint_raw_bytes":len(original),"candidate_xz_bytes":sizes,"checkpoint_gain_bytes":sizes["original"]-sizes[mode],"old_package_bytes":row["package_bytes"],"package_bytes":pkg.stat().st_size,"package_sha256":sha(pkg.read_bytes()),"package_gain_bytes":row["package_bytes"]-pkg.stat().st_size,"manifest":man,"delta_receipts":receipts,"negative_rejections":4}
        rows.append(rec);print("COMPACT_STATE|"+json.dumps(rec,sort_keys=True),flush=True)
require({v["domain"] for v in rows}=={"W","A","WA"})
(out/"RESULT.json").write_text(json.dumps({"status":"PASS","scope":"REAL_COLD_REFERENCE_CHECKPOINT_COMPACTION","rows":rows},sort_keys=True,indent=2)+"\n")
