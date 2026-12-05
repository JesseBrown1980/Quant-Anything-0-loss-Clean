#!/usr/bin/env python3
"""Compare warm versus cold on three fixed-catalog corpus routes.
All state bytes charged separately; xz is a transport wrapper only.
"""
import json,pathlib,subprocess,tempfile
import shared_recursive_ranking as sr
from transfer_learning import W,sha,require,read_tar,tarwrite
P=pathlib.Path
p=P("previous");c=json.loads((p/"CAPSULE.json").read_text());require(c["sha256"]==sr.CAP)
old=read_tar(p/"CAPSULE.tar",c["sha256"],c["members"]);g=old["glyph.bin"];bank=old["cumulative_cold.bank"];require(sha(bank)==sr.PIN)
src=P("gen-core");m=json.loads((src/"INPUT.json").read_text());F=m["frame"]
def read(name):
    b=(src/name).read_bytes();require(sha(b)==m["samples"][name]);return b
def joint(a,b):return b"".join(x[i*F:(i+1)*F] for i in range(4) for x in (a,b))
w,a=read("W-0.bin"),read("A-0.bin");wt,at=read("W-test.bin"),read("A-test.bin")
cases={"W":(w,wt),"A":(a,at),"WA":(joint(w,a),joint(wt,at))}
out=P("warm-result");out.mkdir();exe=(W/"ix-real-resume").resolve()
records=[]
with tempfile.TemporaryDirectory() as td:
    root=P(td);gp=root/"glyph.bin";gp.write_bytes(g);bp=root/"bank.bin";bp.write_bytes(bank)
    def run(mode,state,raw):
        return subprocess.run([str(exe),mode,str(gp),str(bp),str(state)],input=raw,capture_output=True,check=True,timeout=600)
    for name,(train,test) in cases.items():
        state=root/"state.bin";tr=root/"train.bin";tr.write_bytes(train)
        f=run("real-freeze",state,train);ref=run("real-reference",tr,test);warm=run("real-encode",state,test);cold=run("real-encode","cold",test)
        require(warm.stdout==ref.stdout and warm.stderr==ref.stderr)
        for mode,seed,z in (("warm",state,warm),("cold","cold",cold)):
            dec=run("real-decode",seed,z.stdout);require(dec.stdout==test and dec.stderr==z.stderr)
            members={"ix":exe.read_bytes(),"glyph.bin":g,"bank.bin":bank,"stream.bin":z.stdout}
            checkpoint=0;raw_checkpoint=0
            if mode=="warm":
                raw_checkpoint=state.stat().st_size
                packed=subprocess.run(["xz","-3","-c",str(state)],capture_output=True,check=True,timeout=600).stdout
                require(subprocess.run(["xz","-dc"],input=packed,capture_output=True,check=True).stdout==state.read_bytes())
                members["state.xz"]=packed;checkpoint=len(packed)
            manifest={"domain":name,"mode":mode,"raw_bytes":len(test),"raw_sha256":sha(test),"state_receipt":z.stderr.decode().strip(),"members":{k:sha(v) for k,v in members.items()}}
            members["MANIFEST.json"]=(json.dumps(manifest,sort_keys=True)+"\n").encode()
            pkg=out/f"{name}-{mode}.tar";tarwrite(pkg,members)
            row={"domain":name,"mode":mode,"raw_bytes":len(test),"raw_sha256":sha(test),"payload_bytes":len(z.stdout),"checkpoint_bytes":checkpoint,"checkpoint_raw_bytes":raw_checkpoint,"member_bytes":sum(map(len,members.values())),"package_bytes":pkg.stat().st_size,"package_sha256":sha(pkg.read_bytes()),"state_receipt":manifest["state_receipt"]}
            records.append(row);print("REAL_RESUME_EVAL|"+json.dumps(row,sort_keys=True),flush=True)
        # Cold decoder must reject a stream that requires the warm state.
        z=subprocess.run([str(exe),"real-decode",str(gp),str(bp),"cold"],input=warm.stdout,capture_output=True)
        require(z.returncode!=0)
        state.unlink();tr.unlink()
(out/"RESULT.json").write_text(json.dumps({"status":"PASS","scope":"FIXED_CATALOG_REAL_PREDICTOR_RESUME","rows":records,"source_manifest_sha256":sha((src/"INPUT.json").read_bytes()),"uninterrupted_reference_matches":3,"wrong_start_state_rejections":3},sort_keys=True,indent=2)+"\n")
