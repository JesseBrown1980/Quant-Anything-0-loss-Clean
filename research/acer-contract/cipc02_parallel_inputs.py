#!/usr/bin/env python3
"""Authenticate and extract exactly the same stratified pilot inputs as CIPC02
full-source experiment, without waiting for the full-volume key-training job.
No changes to the original native trainer or its evaluation policy.
"""
import hashlib,json,pathlib,shutil,subprocess
P=pathlib.Path
FRAME=65520
B=P("rust/target/release/asolaria_codex").resolve()
ROOT=P("pilot-input");ROOT.mkdir()
OUT=P("core");OUT.mkdir()
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def call(*a,**kw):
    return subprocess.run([str(x) for x in a],check=True,**kw)
def fields(s):return dict(x.split("=",1) for x in s.strip().split("|")[1:] if "=" in x)
manifest=json.loads(P(__file__).with_name("cipc02_gguf_manifest.json").read_text())
rows=manifest["files"]
assert len(rows)==48 and len({r["sha256"] for r in rows})==48
assert sum(r["bytes"] for r in rows)==1037169360
receipts=[]
for split in ("train","test"):
    def matches(r):
        n=r["name"].upper()
        return "WIKIPEDIA" not in n and ("FABLE" in n)==(split=="test") and r["bytes"]>=FRAME
    eligible=[r for r in rows if matches(r)]
    assert eligible
    with (OUT/("a-"+split+"-sample.bin")).open("wb") as f:
        for i in range(8):
            r=eligible[i%len(eligible)];name=r["name"];assert P(name).name==name
            path=ROOT/name
            if not path.exists():
                call("curl","--fail","--location","--retry","4","--silent","--show-error",r["url"],"-o",path)
                assert path.stat().st_size==r["bytes"] and sha(path)==r["sha256"]
                with path.open("rb") as g:assert g.read(4)==b"GGUF"
            offset=(r["bytes"]-FRAME)*(i+1)//9
            with path.open("rb") as g:
                g.seek(offset);b=g.read(FRAME);assert len(b)==FRAME;f.write(b)
            receipts.append({"split":split,"name":name,"source_sha256":r["sha256"],"offset":offset,"bytes":len(b),"sample_sha256":hashlib.sha256(b).hexdigest()})
with (ROOT/"key.raw").open("wb") as f:call("xz","-dc","master-key/masterkey.xz",stdout=f)
for split,part in (("train","part-00"),("test","part-19")):
    source=ROOT/part;source.mkdir()
    call("gh","run","download","46547067299","-n","wiki10-quant-"+part,"-D",source)
    old=fields((source/"RESULT.hbp").read_text())
    assert sha(source/"rooms.bin")==old["rooms_sha256"] and sha(source/"stubs.bin")==old["stubs_sha256"]
    raw=source/"body.bin"
    call(B,"unpack",ROOT/"key.raw",2,source/"rooms.bin",raw)
    assert raw.stat().st_size==500000000 and sha(raw)==old["raw_sha256"]
    with raw.open("rb") as f:(OUT/("w-"+split+"-sample.bin")).write_bytes(f.read(8*FRAME))
    receipts.append({"split":split,"name":part,"source_sha256":old["raw_sha256"],"offset":0,"bytes":8*FRAME,"sample_sha256":sha(OUT/("w-"+split+"-sample.bin"))})
    shutil.rmtree(source)
samples={p.name:sha(p) for p in sorted(OUT.glob("*-sample.bin"))}
assert len(samples)==4 and all((OUT/n).stat().st_size==8*FRAME for n in samples)
(OUT/"PILOT-INPUT.json").write_text(json.dumps({"scope":"AUTHENTICATED_STRATIFIED_BOUNDED_EXPOSURES","samples":samples,"sources":receipts},sort_keys=True,indent=2)+"\n")
print("CIPC_PILOT_INPUT|"+json.dumps(samples,sort_keys=True),flush=True)
shutil.rmtree(ROOT)
