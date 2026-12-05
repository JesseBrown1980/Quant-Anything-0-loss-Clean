#!/usr/bin/env python3
"""Four catalog generations; disjoint source offsets, identical exposure budgets.
Original Rust learner and decoder unchanged. Predictor resets between batches,
catalog identities persist. New fixed held-out offsets, never used for admission.
"""
import hashlib,json,pathlib,shutil,subprocess
P=pathlib.Path
F=65520
G=4
ROOT=P("gen-input");ROOT.mkdir()
O=P("gen-core");O.mkdir()
B=P("rust/target/release/asolaria_codex").resolve()
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def call(*a,**kw):return subprocess.run([str(x) for x in a],check=True,**kw)
def fields(s):return dict(x.split("=",1) for x in s.strip().split("|")[1:] if "=" in x)
gg=json.loads(P(__file__).with_name("cipc02_gguf_manifest.json").read_text())["files"]
wiki=json.loads(P(__file__).with_name("cipc02_wiki10_manifest.json").read_text())
assert len(gg)==48 and len(wiki["parts"])==20
rows=[]
def sample(p,offset,n):
    with p.open("rb") as f:f.seek(offset);b=f.read(n)
    assert len(b)==n
    return b
for split in ("train","test"):
    eligible=[r for r in gg if "WIKIPEDIA" not in r["name"].upper() and ("FABLE" in r["name"].upper())==(split=="test") and r["bytes"]>=32*F]
    assert eligible
    for g in range(G if split=="train" else 1):
        out=O/(f"A-{g}.bin" if split=="train" else "A-test.bin")
        with out.open("wb") as f:
            for i in range(8):
                r=eligible[(g*8+i)%len(eligible)]
                name=r["name"];assert P(name).name==name
                p=ROOT/name
                if not p.exists():
                    call("curl","--fail","--location","--retry","4","--silent","--show-error",r["url"],"-o",p)
                    assert p.stat().st_size==r["bytes"] and sha(p)==r["sha256"]
                # Unique offset lanes for each generation; held-out offsets
                # differ from the original tournament's i/9 sampling.
                offset=(r["bytes"]-F)*(g*8+i+1)//(8*G+2)
                b=sample(p,offset,F);f.write(b)
                rows.append({"split":split,"generation":g,"source":name,"offset":offset,"bytes":F,"sha256":hashlib.sha256(b).hexdigest()})
with (ROOT/"key.raw").open("wb") as f:call("xz","-dc","master-key/masterkey.xz",stdout=f)
for split,idx in (("train",0),("test",19)):
    p=ROOT/"wiki";p.mkdir()
    call("gh","run","download",wiki["source_run"],"-n",f"wiki10-quant-part-{idx:02}","-D",p)
    r=wiki["parts"][idx];old=fields((p/"RESULT.hbp").read_text())
    assert all(old[k]==r[k] for k in ("raw_sha256","rooms_sha256","stubs_sha256"))
    assert sha(p/"rooms.bin")==r["rooms_sha256"] and sha(p/"stubs.bin")==r["stubs_sha256"]
    raw=p/"body.bin";call(B,"unpack",ROOT/"key.raw",2,p/"rooms.bin",raw)
    assert raw.stat().st_size==500000000 and sha(raw)==r["raw_sha256"]
    for g in range(G if split=="train" else 1):
        offset=10000000+g*8*F
        b=sample(raw,offset,8*F)
        out=O/(f"W-{g}.bin" if split=="train" else "W-test.bin");out.write_bytes(b)
        rows.append({"split":split,"generation":g,"source":f"part-{idx:02}","offset":offset,"bytes":len(b),"sha256":sha(out)})
    shutil.rmtree(p)
assert len(list(O.glob("*.bin")))==10
manifest={"generations":G,"frame":F,"source_offsets":rows,"samples":{p.name:sha(p) for p in sorted(O.glob("*.bin"))}}
(O/"INPUT.json").write_text(json.dumps(manifest,sort_keys=True,indent=2)+"\n")
print("GEN_INPUT|"+json.dumps(manifest["samples"],sort_keys=True),flush=True)
shutil.rmtree(ROOT)
