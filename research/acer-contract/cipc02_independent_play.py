#!/usr/bin/env python3
"""Isolated PLAY of the twelve native tournament packages. Only frozen
package members and committed evaluation hashes are used, no training input.
"""
import hashlib,json,pathlib,subprocess,tarfile,tempfile
P=pathlib.Path
def sha(b):return hashlib.sha256(b).hexdigest()
root=P("pilot-result")
r=json.loads((root/"CIPC-PILOT.json").read_text())
assert r["status"]=="PASS" and r["scope"]=="BOUNDED_NATIVE_LIVE_LEARNING"
assert {(x["stack"],x["domain"]) for x in r["rows"]}=={(s,d) for s in ("control","W","A","WA") for d in ("W","A","WA")} and len(r["rows"])==12
verified=[]
for row in r["rows"]:
    p=root/(row["stack"]+"-"+row["domain"]+".tar")
    assert p.stat().st_size==row["package_bytes"] and sha(p.read_bytes())==row["package_sha256"]
    with tarfile.open(p,"r:") as t:
        members=t.getmembers()
        assert len(members)==5 and all(m.isfile() for m in members)
        assert {m.name for m in members}=={"ix","glyph.bin","bank.bin","stream.bin","MANIFEST.json"}
        data={m.name:t.extractfile(m).read() for m in members}
    m=json.loads(data.pop("MANIFEST.json"))
    assert m["name"]==row["stack"] and m["domain"]==row["domain"]
    assert m["raw_sha256"]==row["raw_sha256"] and m["raw_bytes"]==row["raw_bytes"]
    assert m["members"]=={k:sha(v) for k,v in data.items()}
    with tempfile.TemporaryDirectory() as td:
        d=P(td)
        for n in ("ix","glyph.bin","bank.bin"):(d/n).write_bytes(data[n])
        (d/"ix").chmod(0o700)
        z=subprocess.run([str(d/"ix"),"wide-decode",str(d/"glyph.bin"),"staged",str(d/"bank.bin")],input=data["stream.bin"],capture_output=True,check=True,cwd=d)
        assert len(z.stdout)==row["raw_bytes"] and sha(z.stdout)==row["raw_sha256"]
    verified.append({"stack":row["stack"],"domain":row["domain"],"raw_sha256":row["raw_sha256"],"raw_bytes":row["raw_bytes"],"package_sha256":row["package_sha256"]})
print("CIPC_INDEPENDENT_PLAY|packages=12|exact=12|status=PASS",flush=True)
P("CIPC-PLAY.json").write_text(json.dumps({"status":"PASS","exact":12,"packages":verified,"joint_gain_bytes":r["joint_gain_bytes"]},sort_keys=True,indent=2)+"\n")
