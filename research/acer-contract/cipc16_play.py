#!/usr/bin/env python3
"""Independent PLAY of the unified population; no source or training inputs."""
import hashlib,json,pathlib,subprocess,tempfile,os
P=pathlib.Path
def sha(b):return hashlib.sha256(b).hexdigest()
root=P("collective-result").resolve()
r=json.loads((root/"RESULT.json").read_text());m=json.loads((root/"INPUT.json").read_text())
assert r["status"]=="PASS" and r["scope"]=="ALL_142_UNIFIED_NATIVE_COLLECTIVE"
assert r["participants"]==142 and r["generations"]==2
assert r["training_bytes"]==2*142*8*65520 and r["checkpoint_charged_once"]
assert sha((root/"INPUT.json").read_bytes())==r["input_manifest_sha256"]
assert sha((root/"ix").read_bytes())==r["decoder_sha256"] and sha((root/"glyph.bin").read_bytes())==r["glyph_sha256"]
people={p["id"]:p for p in m["participants"]};assert set(people)==set(range(142))
assert len(r["history"])==284
previous=None
for gen in (1,2):
    steps=[x for x in r["history"] if x["generation"]==gen]
    assert [x["batch"] for x in steps]==list(range(142))
    exposures=[tuple(v) for x in steps for v in x["exposures"]]
    expected=[]
    for j in range(8):
        shift=(j*17+(gen-1)*71)%142
        expected.extend(((shift+i)%142,j) for i in range(142))
    assert exposures==expected
    for x in steps:
        assert len(x["exposures"])==8 and 0<=x["admissions"]<=2
        if previous is not None:assert x["parent_bank_sha256"]==previous
        previous=x["bank_sha256"]
    g=json.loads((root/f"g{gen}.json").read_text())
    assert g["generation"]==gen and g["training_bytes"]==142*8*65520
    assert g["bank_sha256"]==previous==sha((root/f"g{gen}.bank").read_bytes())
    assert g["state_sha256"]==steps[-1]["state_sha256"]
    assert g["checkpoint_sha256"]==sha((root/f"g{gen}.xz").read_bytes())
    assert g["checkpoint_bytes"]==(root/f"g{gen}.xz").stat().st_size
assert len(r["rows"])==286 and {(x["id"],x["arm"]) for x in r["rows"]}=={(i,a) for i in [*range(142),"joined"] for a in ("cold","warm")}
env=dict(os.environ)
for k in ("WARM_INITIAL_STATE","WARM_FINAL_STATE","WIDE_PREFIX"):env.pop(k,None)
with tempfile.TemporaryDirectory() as td:
    d=P(td);exe=d/"ix";exe.write_bytes((root/"ix").read_bytes());exe.chmod(0o700)
    glyph=d/"glyph.bin";glyph.write_bytes((root/"glyph.bin").read_bytes())
    def call(*a,raw=None):return subprocess.run([str(exe),*map(str,a)],input=raw,capture_output=True,check=True,cwd=d,env=env,timeout=900)
    for gen in (1,2):
        bank=d/"bank.bin";bank.write_bytes((root/f"g{gen}.bank").read_bytes())
        g=json.loads((root/f"g{gen}.json").read_text())
        data=subprocess.run(["xz","-dc",str(root/f"g{gen}.xz")],capture_output=True,check=True).stdout
        packed=d/"packed.bin";packed.write_bytes(data);state=d/"state.bin"
        if g["checkpoint_mode"]=="sparse":call("delta-restore",glyph,bank,packed,state)
        else:
            assert g["checkpoint_mode"]=="original";state.write_bytes(data)
        assert sha(state.read_bytes())==g["state_sha256"]
    totals={}
    common=(root/"ix").stat().st_size+(root/"glyph.bin").stat().st_size+(root/"g2.bank").stat().st_size
    ck=(root/"g2.xz").stat().st_size
    for arm in ("cold","warm"):
        seed=state if arm=="warm" else "cold"
        h=hashlib.sha256();n=0;total=0
        for i in range(142):
            row=next(x for x in r["rows"] if x["arm"]==arm and x["id"]==i)
            arc=(root/row["file"]).read_bytes()
            assert len(arc)==row["archive_bytes"] and sha(arc)==row["archive_sha256"]
            z=call("real-decode",glyph,bank,seed,raw=arc)
            target=people[i]["samples"]["test"]
            assert len(z.stdout)==row["raw_bytes"]==target["bytes"] and sha(z.stdout)==row["raw_sha256"]==target["sha256"]
            assert z.stderr.decode().strip()==row["state_receipt"]
            h.update(z.stdout);n+=len(z.stdout);total+=len(arc)
        row=next(x for x in r["rows"] if x["arm"]==arm and x["id"]=="joined")
        arc=(root/row["file"]).read_bytes()
        assert len(arc)==row["archive_bytes"] and sha(arc)==row["archive_sha256"]
        z=call("real-decode",glyph,bank,seed,raw=arc)
        assert len(z.stdout)==n==row["raw_bytes"] and sha(z.stdout)==h.hexdigest()==row["raw_sha256"]
        assert z.stderr.decode().strip()==row["state_receipt"]
        charge=ck if arm=="warm" else 0
        totals[arm]={"raw_bytes":n,"individual_archive_bytes":total,"joined_archive_bytes":len(arc),"checkpoint_bytes":charge,"shared_decoder_glyph_bank_bytes":common,"individual_member_cost":total+charge+common,"joined_member_cost":len(arc)+charge+common}
r["independent_exact_streams"]=286
r["totals"]=totals
r["accounting"]="Logical members; common decoder, glyph and final bank charged once; receipt and transport overhead excluded; prior separate catalogs use another stream format."
P("UNIFIED-PLAY.json").write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
print("UNIFIED_PLAY|"+json.dumps({"exact":286,"participants":142,"totals":totals,"status":"PASS"},sort_keys=True),flush=True)
