#!/usr/bin/env python3
"""CIPC-02 phase 1: full-volume original Asolaria master-key learning.
This is not the full live GNN/FNN/Quant stack. Train/test split and whole-source
freezes are separate. Only authenticated Wiki10 rooms and tracked local slices.
"""
import hashlib, json, os, pathlib, shutil, subprocess, time
P=pathlib.Path
W=P("cipc-work"); W.mkdir()
O=P("cipc-result"); O.mkdir()
B=P("rust/target/release/asolaria_codex").resolve()
RUN="46547067299"
PIN="14a033c63a5d03eecdc205e8f7875ece7985a4d278877b0214980d5b3d675f52"
FRAME=65520
def sha(p):
    with open(p,"rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()
def call(*a,**kw):
    return subprocess.run([str(x) for x in a],check=True,**kw)
def fields(s):
    return dict(x.split("=",1) for x in s.strip().split("|")[1:] if "=" in x)
def dump(p,obj): p.write_text(json.dumps(obj,sort_keys=True,indent=2)+"\n")
def concat(paths,out):
    with out.open("wb") as f:
        for p in paths:
            with p.open("rb") as s: shutil.copyfileobj(s,f,4*1024*1024)
roots=["kernel-and-key","rust/src","rust-leaves/src","research/acer-contract","research/joined-quant","research/gnn-residual"]
names=subprocess.check_output(["git","ls-files","-z","--",*roots]).decode().split("\0")
files=[P(n) for n in sorted(set(names)) if n and P(n).is_file() and not P(n).is_symlink() and not P(n).name.startswith("cipc02_")]
assert files
# File-level deterministic split. This is a repository slice, not the full
# private Asolaria root, not an independence claim about preexisting models.
test=[p for p in files if int(hashlib.sha256(str(p).encode()).hexdigest(),16)%5==0]
train=[p for p in files if p not in test]
assert train and test
manifest={"commit":subprocess.check_output(["git","rev-parse","HEAD"]).decode().strip(),
          "scope":"LOCAL_ASOLARIA_REPOSITORY_SLICE_NOT_FULL_SYSTEM",
          "files":[{"path":str(p),"bytes":p.stat().st_size,"sha256":sha(p),"split":"test" if p in test else "train"} for p in files]}
dump(O/"ASOLARIA-MANIFEST.json",manifest)
for name,paths in [("a-train",train),("a-test",test)]:
    concat(paths,W/(name+".bin"))
assert (W/"a-train.bin").stat().st_size>0 and (W/"a-test.bin").stat().st_size>0
# Two distinct freezes: holdout-safe and full source, no evaluation of full
# source freezes as if they were unseen.
modes={"W":(False,19),"WA":(True,19),"W-full":(False,20),"WA-full":(True,20)}
fifos={}
procs={}
for name,(use_a,count) in modes.items():
    fs=[W/f"{name}-{i:02}.fifo" for i in range(count)]
    for f in fs: os.mkfifo(f)
    fifos[name]=fs
    args=[*map(str,(files if count==20 else train))] if use_a else []
    log=open(O/(name+".train.hbp"),"w")
    procs[name]=(subprocess.Popen([str(B),"train",str(W/(name+".key")),"2",*args,*map(str,fs)],stdout=log),log)
for name,paths in [("A",train),("A-full",files)]:
    with (O/(name+".train.hbp")).open("w") as log:
        call(B,"train",W/(name+".key"),2,*paths,stdout=log)
with (W/"prior.key").open("wb") as f: call("xz","-dc","master-key/masterkey.xz",stdout=f)
fullhash=hashlib.sha256()
receipts=[]
try:
    for i in range(20):
        part=f"part-{i:02}"; root=W/"input"; root.mkdir()
        call("gh","run","download",RUN,"-n","wiki10-quant-"+part,"-D",root)
        row=fields((root/"RESULT.hbp").read_text())
        assert sha(root/"rooms.bin")==row["rooms_sha256"] and sha(root/"stubs.bin")==row["stubs_sha256"]
        raw=W/"wiki-part.bin"
        result=call(B,"unpack",W/"prior.key",2,root/"rooms.bin",raw,capture_output=True,text=True)
        assert raw.stat().st_size==500000000 and sha(raw)==row["raw_sha256"]
        receipts.append({"part":part,"bytes":raw.stat().st_size,"sha256":row["raw_sha256"]})
        sinks=[]
        try:
            for name,fs in fifos.items():
                if i<len(fs):
                    assert procs[name][0].poll() is None
                    sinks.append(open(fs[i],"wb"))
            with raw.open("rb") as f:
                if i==0:
                    (W/"w-train-sample.bin").write_bytes(f.read(8*FRAME));f.seek(0)
                if i==19:
                    (W/"w-test-sample.bin").write_bytes(f.read(8*FRAME));f.seek(0)
                while b:=f.read(4*1024*1024):
                    fullhash.update(b)
                    for sink in sinks: sink.write(b)
        finally:
            for sink in sinks: sink.close()
        shutil.rmtree(root)
        if i==19: raw.rename(W/"w-test.bin")
        else: raw.unlink()
        print("CIPC_INPUT|"+json.dumps(receipts[-1],sort_keys=True),flush=True)
    assert fullhash.hexdigest()==PIN
    for name,(p,log) in procs.items():
        assert p.wait()==0;log.close()
finally:
    for p,log in procs.values():
        if p.poll() is None: p.kill();p.wait()
        if not log.closed: log.close()
for name,source in [("a-train-sample","a-train"),("a-test-sample","a-test")]:
    with (W/(source+".bin")).open("rb") as f: (W/(name+".bin")).write_bytes(f.read(8*FRAME))
for name in ("w-train-sample","w-test-sample","a-train-sample","a-test-sample"):
    shutil.copyfile(W/(name+".bin"),O/(name+".bin"))
for name in ("W","A","WA","W-full","A-full","WA-full"):
    key=W/(name+".key"); assert key.stat().st_size==33554432
    with (O/(name+".key.xz")).open("wb") as f: call("xz","-6","-c",key,stdout=f)
    with (W/"check.key").open("wb") as f: call("xz","-dc",O/(name+".key.xz"),stdout=f)
    assert sha(key)==sha(W/"check.key");(W/"check.key").unlink()
# Neutral comparison: cold uniform prior, not the historically trained key.
with (W/"cold.key").open("wb") as f:
    for _ in range(32): f.write(bytes([0,8])*524288)
assert (W/"cold.key").stat().st_size==33554432
with (O/"cold.key.xz").open("wb") as f: call("xz","-6","-c",W/"cold.key",stdout=f)
concat([W/"w-test.bin",W/"a-test.bin"],W/"wa-test.bin")
rows=[]
for name in ("cold","W","A","WA"):
    for domain in ("w","a","wa"):
        src=W/(domain+"-test.bin"); arc=W/"eval.arc"; dst=W/"eval.back"; n=src.stat().st_size
        t=time.monotonic_ns()
        call(B,"enc",W/(name+".key"),2,src,n,arc)
        call(B,"dec",W/(name+".key"),2,arc,n,dst)
        assert dst.stat().st_size==n and sha(dst)==sha(src)
        row={"stack":name,"domain":domain,"raw_bytes":n,"raw_sha256":sha(src),"archive_bytes":arc.stat().st_size,
             "frozen_key_bytes":(O/(name+".key.xz")).stat().st_size,"decoder_bytes":B.stat().st_size,"elapsed_ns":time.monotonic_ns()-t,"exact":True}
        row["package_bytes"]=row["archive_bytes"]+row["frozen_key_bytes"]+row["decoder_bytes"]
        rows.append(row);print("CIPC_EVAL|"+json.dumps(row,sort_keys=True),flush=True)
        arc.unlink();dst.unlink()
gains={}
for domain in ("w","a","wa"):
    d={r["stack"]:r["package_bytes"] for r in rows if r["domain"]==domain}
    gains[domain]=min(d["W"],d["A"])-d["WA"]
dump(O/"CIPC-CORE.json",{"scope":"ORIGINAL_MASTER_KEY_ONLY","wiki_full_sha256":fullhash.hexdigest(),"wiki_full_bytes":10000000000,
     "wiki_holdout_part":19,"wiki_train_bytes":9500000000,"source_parts":receipts,
     "full_freezes_not_holdout_tested":True,"package_excludes_transport_container_overhead":True,
     "rows":rows,"joint_gain_bytes":gains,"status":"PASS"})
