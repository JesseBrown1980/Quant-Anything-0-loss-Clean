#!/usr/bin/env python3
"""Use the accepted four-generation catalogs and fixed real-source samples.
A state from an earlier bank may be migrated only along an exact prefix.
"""
import json,pathlib,subprocess,tempfile
import recursive_continuous as rc
import shared_recursive_ranking as sr
from transfer_learning import W,sha,require,read_tar,tarwrite
P=pathlib.Path
gdir=P("accepted-generations")
r=json.loads((gdir/"GEN-RESULT.json").read_text())
require(r["status"]=="PASS")
p=P("previous");c=json.loads((p/"CAPSULE.json").read_text());require(c["sha256"]==sr.CAP)
old=read_tar(p/"CAPSULE.tar",c["sha256"],c["members"]);g=old["glyph.bin"]
# Accepted A-arm gained a new function in generations 3 and 4.
parent=(gdir/"A-g1.bank").read_bytes();child=(gdir/"A-g4.bank").read_bytes()
require(sha(parent)==r["history"]["A"][0]["bank_sha256"] and sha(child)==r["history"]["A"][3]["bank_sha256"])
a,b=rc.parse(g,parent),rc.parse(g,child);require(len(b)>len(a) and b[:len(a)]==a)
src=P("gen-core");m=json.loads((src/"INPUT.json").read_text())
train=(src/"A-1.bin").read_bytes();test=(src/"A-test.bin").read_bytes()
require(sha(train)==m["samples"]["A-1.bin"] and sha(test)==m["samples"]["A-test.bin"])
out=P("migration-result");out.mkdir()
exe=(W/"ix-catalog-resume").resolve()
with tempfile.TemporaryDirectory() as td:
    d=P(td);gp=d/"glyph.bin";gp.write_bytes(g);pp=d/"parent.bank";pp.write_bytes(parent);cp=d/"child.bank";cp.write_bytes(child)
    state=d/"state.bin";migrated=d/"migrated.bin";tr=d/"train.bin";tr.write_bytes(train)
    def run(*args,raw=b"",check=True):
        return subprocess.run([str(exe),*map(str,args)],input=raw,capture_output=True,check=check,timeout=600)
    freeze=run("real-freeze",gp,pp,state,raw=train)
    migrate=run("catalog-migrate",gp,pp,cp,state,migrated)
    reference=run("catalog-reference",gp,pp,cp,tr,"unused",raw=test)
    resumed=run("real-encode",gp,cp,migrated,raw=test)
    require(resumed.stdout==reference.stdout and resumed.stderr==reference.stderr)
    back=run("real-decode",gp,cp,migrated,raw=resumed.stdout)
    require(back.stdout==test and back.stderr==resumed.stderr)
    negatives={
        "reverse":run("catalog-migrate",gp,cp,pp,migrated,d/"bad.bin",check=False),
        "unchanged":run("catalog-migrate",gp,pp,pp,state,d/"bad.bin",check=False),
        "unmigrated_state":run("real-decode",gp,cp,state,raw=resumed.stdout,check=False),
        "wrong_binding":run("catalog-migrate",gp,pp,cp,migrated,d/"bad.bin",check=False),
    }
    require(all(x.returncode!=0 for x in negatives.values()))
    packed=subprocess.run(["xz","-3","-c",str(state)],capture_output=True,check=True,timeout=600).stdout
    require(subprocess.run(["xz","-dc"],input=packed,capture_output=True,check=True).stdout==state.read_bytes())
    members={"ix":exe.read_bytes(),"glyph.bin":g,"parent.bank":parent,"child.bank":child,"state.xz":packed,"stream.bin":resumed.stdout}
    manifest={"raw_bytes":len(test),"raw_sha256":sha(test),"members":{k:sha(v) for k,v in members.items()},"state_receipt":resumed.stderr.decode().strip(),"migration_receipt":migrate.stdout.decode().strip(),"freeze_receipt":freeze.stdout.decode().strip(),"parent_ids":len(a),"child_ids":len(b),"negative_rejections":list(negatives),"uninterrupted_match":True}
    members["MANIFEST.json"]=(json.dumps(manifest,sort_keys=True)+"\n").encode()
    pkg=out/"CATALOG-MIGRATION.tar";tarwrite(pkg,members)
    result={"status":"PASS","scope":"REAL_ACCEPTED_CATALOG_APPEND_RESUME","package_bytes":pkg.stat().st_size,"package_sha256":sha(pkg.read_bytes()),"checkpoint_raw_bytes":state.stat().st_size,"checkpoint_xz_bytes":len(packed),"payload_bytes":len(resumed.stdout),"manifest":manifest}
(out/"RESULT.json").write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
print("CATALOG_RESUME|"+json.dumps(result,sort_keys=True),flush=True)
