#!/usr/bin/env python3
"""Independent playback of all 16 frozen pilot packages without training."""
import hashlib,json,pathlib,subprocess,tarfile,tempfile,os
P=pathlib.Path
def sha(b):return hashlib.sha256(b).hexdigest()
root=P("pilot-result")
r=json.loads((root/"RESULT.json").read_text())
assert r["status"]=="PASS" and r["scope"]=="FOUR_PARTICIPANT_GENERATIONAL_WARM_EXCHANGE"
arms=("isolated-cold","isolated-warm","exchange-cold","exchange-warm")
assert (r["start_generation"],r["generation"]) in ((2,4),(4,8),(8,16))
assert r["repeated_training_regions"] and r["cold_evaluation_only"]
assert len(r["history"])==8*(r["generation"]-r["start_generation"])
assert {(x["generation"],x["id"],x["arm"]) for x in r["history"]}=={(n,i,a) for n in range(r["start_generation"]+1,r["generation"]+1) for i in range(4) for a in ("isolated-warm","exchange-warm")}
assert len(r["rows"])==16 and {(x["id"],x["arm"]) for x in r["rows"]}=={(i,a) for i in range(4) for a in arms}
assert sha((root/"ix").read_bytes())==r["decoder_sha256"] and sha((root/"glyph.bin").read_bytes())==r["glyph_sha256"]
assert sha((root/"INPUT.json").read_bytes())==r["input_manifest_sha256"]
m=json.loads((root/"INPUT.json").read_text())
for x in r["history"]:
    p=m["participants"][x["id"]]
    assert x["training_sample"]==("g1" if x["generation"]%2 else "g2")
    assert x["training_sha256"]==p["samples"][x["training_sample"]]["sha256"]
    assert not x["import_accepted"] or x["arm"]=="exchange-warm" and x["validation_gain"]>0
for i in range(4):
    for arm in ("isolated","exchange"):
        cold,warm=[next(x for x in r["rows"] if x["id"]==i and x["arm"]==arm+"-"+a) for a in ("cold","warm")]
        assert cold["manifest"]["members"]["bank.bin"]==warm["manifest"]["members"]["bank.bin"]
        h=next(x for x in r["history"] if x["generation"]==r["generation"] and x["id"]==i and x["arm"]==arm+"-warm")
        assert h["bank_sha256"]==warm["manifest"]["members"]["bank.bin"] and h["state_sha256"]==warm["manifest"]["state_sha256"]
env=dict(os.environ)
for k in ("WARM_INITIAL_STATE","WARM_FINAL_STATE","WIDE_PREFIX"):env.pop(k,None)
with tempfile.TemporaryDirectory() as td:
    d=P(td);exe=d/"ix";exe.write_bytes((root/"ix").read_bytes());exe.chmod(0o700)
    (d/"glyph.bin").write_bytes((root/"glyph.bin").read_bytes())
    def call(*args,raw=None):
        return subprocess.run([str(exe),*args],input=raw,cwd=d,capture_output=True,check=True,env=env,timeout=600)
    for row in r["rows"]:
        i=row["id"];arm=row["arm"];p=root/f"{i:03}-{arm}.tar"
        assert p.stat().st_size==row["package_bytes"] and sha(p.read_bytes())==row["package_sha256"]
        with tarfile.open(p,"r:") as t:
            ms=t.getmembers();assert len({v.name for v in ms})==len(ms) and all(v.isfile() and P(v.name).name==v.name for v in ms)
            data={v.name:t.extractfile(v).read() for v in ms}
        man=json.loads(data.pop("MANIFEST.json"))
        assert man==row["manifest"] and man["members"]=={k:sha(v) for k,v in data.items()}
        assert set(data)==({"bank.bin","stream.bin","state.xz"} if arm.endswith("-warm") else {"bank.bin","stream.bin"})
        (d/"bank.bin").write_bytes(data["bank.bin"]);state="cold"
        if arm.endswith("-warm"):
            assert len(data["state.xz"])==row["checkpoint_bytes"]
            raw=subprocess.run(["xz","-dc"],input=data["state.xz"],capture_output=True,check=True).stdout
            (d/"packed.bin").write_bytes(raw)
            if man["checkpoint_mode"]=="sparse":
                call("delta-restore","glyph.bin","bank.bin","packed.bin","state.bin")
                state="state.bin"
            else:
                assert man["checkpoint_mode"]=="original";state="packed.bin"
            assert sha((d/state).read_bytes())==man["state_sha256"]
        z=call("real-decode","glyph.bin","bank.bin",state,raw=data["stream.bin"])
        target=m["participants"][i]["samples"]["test"]
        assert len(z.stdout)==target["bytes"]==man["raw_bytes"] and sha(z.stdout)==target["sha256"]==man["raw_sha256"]
        assert z.stderr.decode().strip()==man["state_receipt"]
r["independent_exact_packages"]=16
r["totals"]={a:{k:sum(v[k] for v in r["rows"] if v["arm"]==a) for k in ("payload_bytes","checkpoint_bytes","member_bytes","package_bytes")} for a in arms}
P("WARM-PILOT-PLAY.json").write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
print("GENERATION_PLAY|"+json.dumps({"generation":r["generation"],"exact":16,"totals":r["totals"],"status":"PASS"},sort_keys=True),flush=True)
