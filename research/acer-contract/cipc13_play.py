#!/usr/bin/env python3
"""Independently verify selected budgeted predictor and both evaluation streams."""
import hashlib,json,pathlib,subprocess,tempfile
P=pathlib.Path
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
root=P("budget-result").resolve();r=json.loads((root/"RESULT.json").read_text())
assert r["status"]=="PASS" and r["scope"]=="VALIDATION_SELECTED_BUDGETED_MEMORY"
assert len(r["candidates"])==6 and {x["mode"] for x in r["candidates"]}=={"cold","full","base","hot8","hot32","hot128"}
assert r["selected"]==min(r["candidates"],key=lambda x:x["validation_cost"])
assert all(x["validation_cost"]==x["checkpoint_bytes"]+x["validation_archive_bytes"] for x in r["candidates"])
assert len(r["rows"])==2 and {x["arm"] for x in r["rows"]}=={"cold","selected"}
best=r["selected"];expected={"ix","glyph.bin","bank.bin","cold.arc","selected.arc"}
if best["mode"]!="cold":expected.add("checkpoint.xz")
assert set(r["members"])==expected and all(sha(root/k)==v for k,v in r["members"].items())
with tempfile.TemporaryDirectory() as td:
    d=P(td);exe=root/"ix";exe.chmod(0o700);state="cold"
    if best["mode"]!="cold":
        assert (root/"checkpoint.xz").stat().st_size==best["checkpoint_bytes"]
        packed=d/"packed.bin"
        with packed.open("wb") as f:subprocess.run(["xz","-dc",str(root/"checkpoint.xz")],stdout=f,check=True)
        if best["checkpoint_mode"]=="sparse":
            state=d/"state.bin"
            subprocess.run([str(exe),"delta-restore",str(root/"glyph.bin"),str(root/"bank.bin"),str(packed),str(state)],check=True)
        else:
            assert best["checkpoint_mode"]=="original";state=packed
        assert sha(state)==best["state_sha256"]
    for row in r["rows"]:
        arm=row["arm"];arc=root/(arm+".arc");back=d/"back.bin"
        assert arc.stat().st_size==row["archive_bytes"] and sha(arc)==row["archive_sha256"]
        seed=state if arm=="selected" else "cold"
        with arc.open("rb") as f,back.open("wb") as b:
            z=subprocess.run([str(exe),"long-decode",str(root/"glyph.bin"),str(root/"bank.bin"),str(seed)],stdin=f,stdout=b,stderr=subprocess.PIPE,check=True,timeout=3600)
        assert back.stat().st_size==row["raw_bytes"]==32_000_000 and sha(back)==row["raw_sha256"] and z.stderr.decode().strip()==row["receipt"]
        n=best["checkpoint_bytes"] if arm=="selected" else 0
        assert row["member_bytes"]==sum((root/k).stat().st_size for k in ("ix","glyph.bin","bank.bin"))+n+arc.stat().st_size
        back.unlink()
cold,selected=[next(x for x in r["rows"] if x["arm"]==a) for a in ("cold","selected")]
assert cold["raw_sha256"]==selected["raw_sha256"]
r["independent_exact_streams"]=2;r["evaluation_member_gain"]=cold["member_bytes"]-selected["member_bytes"]
P("BUDGET-PLAY.json").write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
print("BUDGET_PLAY|"+json.dumps({"selected":best["mode"],"gain":r["evaluation_member_gain"],"exact":2,"status":"PASS"},sort_keys=True),flush=True)
