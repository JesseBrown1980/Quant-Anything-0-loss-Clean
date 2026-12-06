#!/usr/bin/env python3
"""Independent exact restoration from selected compact checkpoints."""
import hashlib,json,pathlib,subprocess,tarfile,tempfile
P=pathlib.Path
def sha(b):return hashlib.sha256(b).hexdigest()
root=P("compact-result")
r=json.loads((root/"RESULT.json").read_text())
assert r["status"]=="PASS" and r["scope"]=="REAL_COLD_REFERENCE_CHECKPOINT_COMPACTION"
assert len(r["rows"])==3 and {x["domain"] for x in r["rows"]}=={"W","A","WA"}
for row in r["rows"]:
    p=root/f"{row['domain']}.tar"
    assert p.stat().st_size==row["package_bytes"] and sha(p.read_bytes())==row["package_sha256"]
    with tarfile.open(p,"r:") as t:
        ms=t.getmembers()
        assert len(ms)==6 and len({v.name for v in ms})==6 and all(v.isfile() and P(v.name).name==v.name for v in ms)
        data={v.name:t.extractfile(v).read() for v in ms}
    m=json.loads(data.pop("MANIFEST.json"))
    assert m==row["manifest"] and set(data)=={"ix","glyph.bin","bank.bin","stream.bin","checkpoint.xz"}
    assert m["members"]=={k:sha(v) for k,v in data.items()}
    assert len(data["checkpoint.xz"])==row["candidate_xz_bytes"][row["mode"]]==min(row["candidate_xz_bytes"].values())
    with tempfile.TemporaryDirectory() as td:
        d=P(td);exe=d/"ix"
        for n in ("ix","glyph.bin","bank.bin"):(d/n).write_bytes(data[n])
        exe.chmod(0o700)
        raw=subprocess.run(["xz","-dc"],input=data["checkpoint.xz"],capture_output=True,check=True).stdout
        (d/"selected.bin").write_bytes(raw)
        if row["mode"]=="original":state=d/"selected.bin"
        else:
            state=d/"state.bin"
            subprocess.run([str(exe),"delta-restore","glyph.bin","bank.bin","selected.bin","state.bin"],cwd=d,capture_output=True,check=True)
        b=state.read_bytes()
        assert len(b)==row["checkpoint_raw_bytes"] and sha(b)==m["state_sha256"]
        z=subprocess.run([str(exe),"real-decode","glyph.bin","bank.bin",str(state)],cwd=d,input=data["stream.bin"],capture_output=True,check=True)
        assert len(z.stdout)==m["raw_bytes"] and sha(z.stdout)==m["raw_sha256"] and z.stderr.decode().strip()==m["state_receipt"]
r["independent_exact_packages"]=3
P("COMPACT-PLAY.json").write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
print("COMPACT_PLAY|packages=3|exact=3|status=PASS",flush=True)
