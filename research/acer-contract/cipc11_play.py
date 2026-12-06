#!/usr/bin/env python3
"""Verify 128 MB in both arms from only the frozen result bundle."""
import hashlib,json,pathlib,subprocess,tempfile
P=pathlib.Path
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
root=P("long-result").resolve()
r=json.loads((root/"RESULT.json").read_text())
assert r["status"]=="PASS" and r["scope"]=="WIKI10_CONTINUOUS_128MB_MEMORY_AMORTIZATION"
assert {v["arm"] for v in r["rows"]}=={"cold","warm"} and len(r["rows"])==2
assert set(r["members"])=={"ix","glyph.bin","bank.bin","checkpoint.xz","cold.arc","warm.arc"}
assert all(sha(root/k)==v for k,v in r["members"].items())
with tempfile.TemporaryDirectory() as td:
    d=P(td);exe=root/"ix";exe.chmod(0o700)
    delta=d/"packed.bin"
    with delta.open("wb") as f:subprocess.run(["xz","-dc",str(root/"checkpoint.xz")],stdout=f,check=True)
    if r["checkpoint_mode"]=="original":state=delta
    else:
        assert r["checkpoint_mode"] in ("sparse","dense")
        state=d/"state.bin"
        subprocess.run([str(exe),"delta-restore",str(root/"glyph.bin"),str(root/"bank.bin"),str(delta),str(state)],check=True)
    assert sha(state)==r["checkpoint_raw_sha256"]
    for row in r["rows"]:
        arm=row["arm"];arc=root/(arm+".arc")
        assert arc.stat().st_size==row["archive_bytes"] and sha(arc)==row["archive_sha256"]
        common=sum((root/k).stat().st_size for k in ("ix","glyph.bin","bank.bin"))
        checkpoint=(root/"checkpoint.xz").stat().st_size if arm=="warm" else 0
        assert row["member_bytes"]==common+checkpoint+arc.stat().st_size
        seed=state if arm=="warm" else "cold";back=d/"restored.bin"
        with arc.open("rb") as f,back.open("wb") as b:
            z=subprocess.run([str(exe),"long-decode",str(root/"glyph.bin"),str(root/"bank.bin"),str(seed)],stdin=f,stdout=b,stderr=subprocess.PIPE,check=True,timeout=3600)
        assert back.stat().st_size==row["raw_bytes"]==128_000_000 and sha(back)==row["raw_sha256"]
        assert z.stderr.decode().strip()==row["receipt"];back.unlink()
cold,warm=[next(x for x in r["rows"] if x["arm"]==a) for a in ("cold","warm")]
assert cold["raw_sha256"]==warm["raw_sha256"]
r["independent_exact_bytes"]=256_000_000
r["payload_gain"]=cold["archive_bytes"]-warm["archive_bytes"]
r["member_gain"]=cold["member_bytes"]-warm["member_bytes"]
P("LONG-MEMORY-PLAY.json").write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
print("LONG_MEMORY_PLAY|"+json.dumps({"status":"PASS","exact":2,"payload_gain":r["payload_gain"],"member_gain":r["member_gain"]},sort_keys=True),flush=True)
