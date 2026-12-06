#!/usr/bin/env python3
"""Charge one reusable checkpoint against 128 MB of continuous held-out Wiki10.
Both arms use the exact same bank, block boundaries, decoder and source bytes.
Training input is not retained in the result.
"""
import hashlib,json,pathlib,subprocess,tempfile,tarfile,shutil
from transfer_learning import W,sha,require,tarwrite
P=pathlib.Path
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def call(*args,**kw):return subprocess.run([str(a) for a in args],check=True,timeout=3600,**kw)
def dump(p,v):p.write_text(json.dumps(v,sort_keys=True,indent=2)+"\n")
accepted=P("accepted-compact");r=json.loads((accepted/"RESULT.json").read_text())
require(r["status"]=="PASS" and r["scope"]=="REAL_COLD_REFERENCE_CHECKPOINT_COMPACTION")
row=next(x for x in r["rows"] if x["domain"]=="W")
p=accepted/"W.tar";require(p.stat().st_size==row["package_bytes"] and digest(p)==row["package_sha256"])
with tarfile.open(p,"r:") as t:
    ms=t.getmembers();require(len(ms)==6 and len({v.name for v in ms})==6 and all(v.isfile() and P(v.name).name==v.name for v in ms))
    items={v.name:t.extractfile(v).read() for v in ms}
m=json.loads(items.pop("MANIFEST.json"));require(m==row["manifest"] and m["members"]=={k:sha(v) for k,v in items.items()})
require(row["mode"] in ("original","sparse","dense"))
wiki=json.loads(P(__file__).with_name("cipc02_wiki10_manifest.json").read_text())
pin=wiki["parts"][19];require(pin["part"]=="19")
exe=(W/"ix-long-memory").resolve();core=P("rust/target/release/asolaria_codex").resolve()
out=P("long-result");out.mkdir()
with tempfile.TemporaryDirectory() as td:
    d=P(td);part=d/"wiki";part.mkdir()
    call("gh","run","download",wiki["source_run"],"-n","wiki10-quant-part-19","-D",part)
    for k in ("rooms","stubs"):
        require(digest(part/(k+".bin"))==pin[k+"_sha256"])
    key=d/"key.raw"
    with key.open("wb") as f:call("xz","-dc","master-key/masterkey.xz",stdout=f)
    body=d/"body.bin";call(core,"unpack",key,2,part/"rooms.bin",body)
    require(body.stat().st_size==int(pin["raw_bytes"]) and digest(body)==pin["raw_sha256"])
    raw=d/"holdout.bin"
    with body.open("rb") as f,raw.open("wb") as dest:
        f.seek(32_000_000)
        left=128_000_000
        while left:
            b=f.read(min(left,4_000_000));require(b);dest.write(b);left-=len(b)
    body.unlink();shutil.rmtree(part);key.unlink()
    target=digest(raw)
    for k in ("glyph.bin","bank.bin"):(out/k).write_bytes(items[k])
    (out/"ix").write_bytes(exe.read_bytes())
    (out/"checkpoint.xz").write_bytes(items["checkpoint.xz"])
    delta=d/"packed.bin"
    with delta.open("wb") as f:call("xz","-dc",out/"checkpoint.xz",stdout=f)
    if row["mode"]=="original":state=delta
    else:
        state=d/"state.bin";call(exe,"delta-restore",out/"glyph.bin",out/"bank.bin",delta,state)
    require(digest(state)==m["state_sha256"])
    records=[]
    for arm,seed in (("cold","cold"),("warm",state)):
        arc=out/(arm+".arc");back=d/"back.bin"
        with raw.open("rb") as f,arc.open("wb") as a:
            enc=call(exe,"long-encode",out/"glyph.bin",out/"bank.bin",seed,stdin=f,stdout=a,stderr=subprocess.PIPE)
        with arc.open("rb") as a,back.open("wb") as b:
            dec=call(exe,"long-decode",out/"glyph.bin",out/"bank.bin",seed,stdin=a,stdout=b,stderr=subprocess.PIPE)
        require(back.stat().st_size==raw.stat().st_size and digest(back)==target and enc.stderr==dec.stderr)
        receipt=enc.stderr.decode().strip()
        require(receipt.startswith("LONG_STATE|") and "|raw_bytes=128000000|blocks=16|" in receipt and receipt.endswith("|initializations=1"))
        back.unlink()
        common=sum((out/k).stat().st_size for k in ("ix","glyph.bin","bank.bin"))
        ck=(out/"checkpoint.xz").stat().st_size if arm=="warm" else 0
        # Exact logical member bytes. Physical archive/manifest overhead is separate.
        rec={"arm":arm,"raw_bytes":raw.stat().st_size,"raw_sha256":target,"archive_bytes":arc.stat().st_size,"archive_sha256":digest(arc),"checkpoint_bytes":ck,"common_bytes":common,"member_bytes":common+ck+arc.stat().st_size,"receipt":receipt}
        records.append(rec);print("LONG_MEMORY|"+json.dumps(rec,sort_keys=True),flush=True)
    manifest={"status":"PASS","scope":"WIKI10_CONTINUOUS_128MB_MEMORY_AMORTIZATION","source_part":19,"source_part_sha256":pin["raw_sha256"],"offset":32_000_000,"checkpoint_mode":row["mode"],"checkpoint_raw_sha256":m["state_sha256"],"rows":records,"members":{k:digest(out/k) for k in ("ix","glyph.bin","bank.bin","checkpoint.xz","cold.arc","warm.arc")},"training_input_retained":False,"holdout_previously_evaluated_in_full":True}
    dump(out/"RESULT.json",manifest)
