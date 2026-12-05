#!/usr/bin/env python3
"""Separate-runner playback using only frozen packages."""
import json,pathlib,hashlib,subprocess,tempfile,tarfile
P=pathlib.Path
def sha(b):return hashlib.sha256(b).hexdigest()
root=P("warm-result")
r=json.loads((root/"RESULT.json").read_text())
assert r["status"]=="PASS" and r["scope"]=="FIXED_CATALOG_REAL_PREDICTOR_RESUME"
assert {(x["domain"],x["mode"]) for x in r["rows"]}=={(d,m) for d in ("A","W","WA") for m in ("cold","warm")} and len(r["rows"])==6
for row in r["rows"]:
    p=root/f"{row['domain']}-{row['mode']}.tar"
    assert p.stat().st_size==row["package_bytes"] and sha(p.read_bytes())==row["package_sha256"]
    with tarfile.open(p,"r:") as t:
        ms=t.getmembers();assert len({v.name for v in ms})==len(ms) and all(v.isfile() and P(v.name).name==v.name for v in ms)
        data={v.name:t.extractfile(v).read() for v in ms}
    m=json.loads(data.pop("MANIFEST.json"))
    expected={"ix","glyph.bin","bank.bin","stream.bin"}|({"state.xz"} if row["mode"]=="warm" else set())
    assert set(data)==expected and m["members"]=={k:sha(v) for k,v in data.items()}
    assert sum(map(len,data.values()))+len((json.dumps(m,sort_keys=True)+"\n").encode())==row["member_bytes"]
    assert m["raw_sha256"]==row["raw_sha256"] and m["raw_bytes"]==row["raw_bytes"]
    with tempfile.TemporaryDirectory() as td:
        d=P(td)
        for k in ("ix","glyph.bin","bank.bin"):(d/k).write_bytes(data[k])
        (d/"ix").chmod(0o700)
        state="cold"
        if row["mode"]=="warm":
            assert len(data["state.xz"])==row["checkpoint_bytes"]
            raw=subprocess.run(["xz","-dc"],input=data["state.xz"],capture_output=True,check=True).stdout
            assert len(raw)==row["checkpoint_raw_bytes"]
            state=str(d/"state.bin");(d/"state.bin").write_bytes(raw)
        z=subprocess.run([str(d/"ix"),"real-decode",str(d/"glyph.bin"),str(d/"bank.bin"),state],input=data["stream.bin"],capture_output=True,check=True,cwd=d)
        assert len(z.stdout)==row["raw_bytes"] and sha(z.stdout)==row["raw_sha256"] and z.stderr.decode().strip()==row["state_receipt"]
r["independent_exact_packages"]=6
r["net_gains"]={}
for domain in ("W","A","WA"):
    cold,warm=[next(x for x in r["rows"] if x["domain"]==domain and x["mode"]==m) for m in ("cold","warm")]
    r["net_gains"][domain]={"payload_gain":cold["payload_bytes"]-warm["payload_bytes"],"member_gain":cold["member_bytes"]-warm["member_bytes"],"physical_gain":cold["package_bytes"]-warm["package_bytes"]}
P("REAL-PLAY.json").write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
print("REAL_PLAY|packages=6|exact=6|status=PASS",flush=True)
