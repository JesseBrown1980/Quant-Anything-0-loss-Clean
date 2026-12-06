#!/usr/bin/env python3
"""Separate-runner migration and playback without the training material."""
import hashlib,json,pathlib,subprocess,tarfile,tempfile
P=pathlib.Path
def sha(b):return hashlib.sha256(b).hexdigest()
root=P("migration-result")
r=json.loads((root/"RESULT.json").read_text());p=root/"CATALOG-MIGRATION.tar"
assert r["status"]=="PASS" and r["scope"]=="REAL_ACCEPTED_CATALOG_APPEND_RESUME"
assert p.stat().st_size==r["package_bytes"] and sha(p.read_bytes())==r["package_sha256"]
with tarfile.open(p,"r:") as t:
    ms=t.getmembers();assert len(ms)==7 and all(v.isfile() and P(v.name).name==v.name for v in ms)
    assert len({v.name for v in ms})==7
    data={v.name:t.extractfile(v).read() for v in ms}
m=json.loads(data.pop("MANIFEST.json"))
assert m==r["manifest"] and set(data)=={"ix","glyph.bin","parent.bank","child.bank","state.xz","stream.bin"}
assert m["members"]=={k:sha(v) for k,v in data.items()}
with tempfile.TemporaryDirectory() as td:
    d=P(td)
    for k in ("ix","glyph.bin","parent.bank","child.bank"):(d/k).write_bytes(data[k])
    exe=d/"ix";exe.chmod(0o700)
    state=subprocess.run(["xz","-dc"],input=data["state.xz"],capture_output=True,check=True).stdout
    assert len(state)==r["checkpoint_raw_bytes"] and len(data["state.xz"])==r["checkpoint_xz_bytes"]
    (d/"state.bin").write_bytes(state)
    z=subprocess.run([str(exe),"catalog-migrate","glyph.bin","parent.bank","child.bank","state.bin","migrated.bin"],cwd=d,capture_output=True,check=True)
    assert z.stdout.decode().strip()==m["migration_receipt"]
    z=subprocess.run([str(exe),"real-decode","glyph.bin","child.bank","migrated.bin"],cwd=d,input=data["stream.bin"],capture_output=True,check=True)
    assert len(z.stdout)==m["raw_bytes"] and sha(z.stdout)==m["raw_sha256"] and z.stderr.decode().strip()==m["state_receipt"]
r["independent_exact"]=True
P("CATALOG-PLAY.json").write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
print("CATALOG_PLAY|exact=1|migration_receipt_match=1|status=PASS",flush=True)
