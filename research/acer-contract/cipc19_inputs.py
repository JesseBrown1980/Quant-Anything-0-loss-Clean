#!/usr/bin/env python3
"""Authenticate real GGUF and Wiki10 slices from accepted reconstruction packages."""
import hashlib,json,pathlib,subprocess,tempfile
P=pathlib.Path
def sha(b):return hashlib.sha256(b).hexdigest()
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
p=P("accepted-population").resolve()
r=json.loads((p/"RESULT.json").read_text())
m=json.loads((p/"INPUT.json").read_text())
a=json.loads(P("accepted-play/PARTICIPANT-PLAY.json").read_text())
assert a["status"]==r["status"]=="PASS" and a["exact"]==284
assert sha((p/"INPUT.json").read_bytes())==r["input_manifest_sha256"]
assert digest(p/"ix")==r["decoder_sha256"] and digest(p/"glyph.bin")==r["glyph_sha256"]
out=P("omega-samples");out.mkdir();rows=[]
with tempfile.TemporaryDirectory() as td:
    d=P(td);exe=d/"ix";exe.write_bytes((p/"ix").read_bytes());exe.chmod(0o700)
    for i in range(142):
        row=next(x for x in r["rows"] if x["id"]==i and x["arm"]=="isolated")
        stem=f"{i:03}-isolated";bank=p/(stem+".bank");arc=p/(stem+".arc")
        assert digest(bank)==row["bank_sha256"] and digest(arc)==row["archive_sha256"]
        z=subprocess.run([str(exe),"wide-decode",str(p/"glyph.bin"),"staged",str(bank)],input=arc.read_bytes(),capture_output=True,check=True,cwd=d,timeout=900)
        target=m["participants"][i]["samples"]["test"]
        assert len(z.stdout)==target["bytes"]==row["raw_bytes"] and sha(z.stdout)==target["sha256"]==row["raw_sha256"]
        raw=z.stdout[:64];assert raw
        name=f"A-{i:03}.bin";(out/name).write_bytes(raw)
        rows.append({"file":name,"domain":"Asolaria","id":i,"bytes":len(raw),"sha256":sha(raw),"source_sha256":row["raw_sha256"],"offset":0})
    w=P("accepted-long").resolve();wr=json.loads((w/"RESULT.json").read_text())
    wp=json.loads(P("accepted-long-play/LONG-MEMORY-PLAY.json").read_text())
    assert wr["status"]==wp["status"]=="PASS" and wp["independent_exact_bytes"]==256_000_000
    assert all(digest(w/k)==v for k,v in wr["members"].items())
    cold=next(x for x in wr["rows"] if x["arm"]=="cold")
    ex=w/"ix";ex.chmod(0o700);body=d/"wiki.bin"
    with (w/"cold.arc").open("rb") as f,body.open("wb") as dest:
        z=subprocess.run([str(ex),"long-decode",str(w/"glyph.bin"),str(w/"bank.bin"),"cold"],stdin=f,stdout=dest,stderr=subprocess.PIPE,check=True,timeout=3600)
    assert body.stat().st_size==128_000_000 and digest(body)==cold["raw_sha256"] and z.stderr.decode().strip()==cold["receipt"]
    with body.open("rb") as f:
        for i in range(8):
            offset=i*16_000_000;f.seek(offset);raw=f.read(64);assert len(raw)==64
            name=f"W-{i:03}.bin";(out/name).write_bytes(raw)
            rows.append({"file":name,"domain":"Wikipedia","id":i,"bytes":64,"sha256":sha(raw),"source_sha256":cold["raw_sha256"],"offset":offset})
assert len(rows)==150
P("OMEGA-INPUT.json").write_text(json.dumps({"status":"PASS","scope":"PREVIOUSLY_EVALUATED_REAL_SLICES","rows":rows},sort_keys=True,indent=2)+"\n")
print("OMEGA_INPUT|asolaria=142|wiki=8|status=PASS",flush=True)
