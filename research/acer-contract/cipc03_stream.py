#!/usr/bin/env python3
"""Stream authenticated additional GGUF bytes into 64-bit-count master keys.
Baseline A and WA training source preserved; evaluate the same holdout.
No model weight execution/averaging. No raw new GGUF persistence.
"""
import hashlib,json,os,pathlib,shutil,subprocess,time,errno
import requests
P=pathlib.Path
root=P("expanded-work");root.mkdir()
out=P("expanded-result");out.mkdir()
B=P("wide-count-rust/target/release/asolaria_codex").resolve()
inv=json.loads(P("expanded-inventory/HF-GGUF-INVENTORY.json").read_text())
baseline=P("accepted-core")
receipt=json.loads((baseline/"CIPC-CORE.json").read_text())
assert receipt["status"]=="PASS" and receipt["wiki_source_run"]==46547067299
refs={(r["stack"],r["domain"]):r for r in receipt["rows"]}
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def call(*a,**kw):return subprocess.run([str(x) for x in a],check=True,**kw)
def dump(p,x):p.write_text(json.dumps(x,sort_keys=True,indent=2)+"\n")
def fields(s):return dict(x.split("=",1) for x in s.strip().split("|")[1:] if "=" in x)
# Restore the exact original A training and evaluation bodies from the
# accepted constellation archive, retaining source order.
c=P("accepted-constellation")
m=json.loads((c/"ASOLARIA-MANIFEST.json").read_text())
assert len(m["files"])==48 and m["exact_individual_reconstruction"]
with (c/"ASOLARIA-CONSTELLATION.bin").open("rb") as source,(root/"a-train.bin").open("wb") as train,(root/"a-test.bin").open("wb") as test:
    for r in m["files"]:
        assert source.tell()==r["all_offset"]
        left=r["bytes"];h=hashlib.sha256()
        while left:
            b=source.read(min(left,4*1024*1024));assert b;left-=len(b);h.update(b)
            if r["split"]=="train":train.write(b)
            elif r["split"]=="test":test.write(b)
        assert h.hexdigest()==r["sha256"]
    assert not source.read(1)
assert sha(root/"a-train.bin")==m["train_sha256"] and sha(root/"a-test.bin")==refs["A","a"]["raw_sha256"]
# Ensure the wider counter variant exactly reproduces the original A key.
call(B,"train",root/"check.key",2,root/"a-train.bin")
with (root/"old-A.key").open("wb") as f:call("xz","-dc",baseline/"A.key.xz",stdout=f)
assert sha(root/"check.key")==sha(root/"old-A.key")
print("WIDE_COUNTER_BASELINE|A_key_exact=1",flush=True)
source_pin=json.loads(P(__file__).with_name("cipc02_wiki10_manifest.json").read_text())
extra=[r for r in inv["files"] if r["status"]=="candidate"]
assert extra,"No additional unique candidates after quarantine"
known={r["sha256"] for r in m["files"]}
# A and WA receive the same concatenated expanded A corpus. WA additionally
# receives the original 19 individually authenticated Wiki10 training parts.
fifos={}
procs={}
for name in ("A-expanded","WA-expanded"):
    paths=[root/(name+"-a.fifo")]
    if name.startswith("WA"):paths += [root/(name+f"-w{i:02}.fifo") for i in range(19)]
    for p in paths:os.mkfifo(p)
    fifos[name]=paths
    log=(out/(name+".train.hbp")).open("w")
    procs[name]=(subprocess.Popen([str(B),"train",str(root/(name+".key")),"2",*map(str,paths)],stdout=log),log)
def writer(path,proc):
    while True:
        assert proc.poll() is None,"trainer terminated before opening pipe"
        try:fd=os.open(path,os.O_WRONLY|os.O_NONBLOCK)
        except OSError as e:
            if e.errno!=errno.ENXIO:raise
            time.sleep(1);continue
        os.set_blocking(fd,True)
        return os.fdopen(fd,"wb")
def feed(f,sinks):
    while b:=f.read(4*1024*1024):
        for s in sinks:s.write(b)
added=[]
total=0
session=requests.Session()
try:
    sinks=[writer(fifos[k][0],procs[k][0]) for k in procs]
    try:
        with (root/"a-train.bin").open("rb") as f:feed(f,sinks)
        for r in extra:
            # Small Git objects are staged for SHA256 dedup before admission.
            # LFS objects are streamed directly; only freeze after validation.
            if not r["lfs_sha256"]:
                with session.get(r["url"],stream=True,timeout=(30,120)) as response:
                    response.raise_for_status()
                    tmp=root/"git-body";h=hashlib.sha256();git=hashlib.sha1()
                    git.update(("blob "+str(r["bytes"])+"\0").encode())
                    n=0
                    with tmp.open("wb") as f:
                        for b in response.iter_content(4*1024*1024):
                            if not b:continue
                            n+=len(b);h.update(b);git.update(b);f.write(b)
                    assert n==r["bytes"] and git.hexdigest()==r["git_blob"]
                    digest=h.hexdigest()
                    with tmp.open("rb") as f:assert f.read(4)==b"GGUF"
                    if digest in known:tmp.unlink();continue
                    with tmp.open("rb") as f:feed(f,sinks)
                    tmp.unlink()
            else:
                digest=r["lfs_sha256"]
                if digest in known:continue
                h=hashlib.sha256();n=0;magic=b""
                with session.get(r["url"],stream=True,timeout=(30,120)) as response:
                    response.raise_for_status()
                    for b in response.iter_content(4*1024*1024):
                        if not b:continue
                        if len(magic)<4:magic=(magic+b)[:4]
                        n+=len(b);h.update(b)
                        for s in sinks:s.write(b)
                assert magic==b"GGUF" and n==r["bytes"] and h.hexdigest()==digest
            known.add(digest);total+=n
            rec={"repo":r["repo"],"revision":r["revision"],"path":r["path"],"bytes":n,"sha256":digest}
            added.append(rec);print("EXPANDED_GGUF|"+json.dumps(rec,sort_keys=True),flush=True)
            dump(out/"ADMITTED.json",{"files":added,"bytes":total,"status":"IN_PROGRESS"})
    finally:
        for s in sinks:s.close()
    assert added and total>0
    with (root/"prior.key").open("wb") as f:call("xz","-dc","master-key/masterkey.xz",stdout=f)
    whole=hashlib.sha256()
    for i,r in enumerate(source_pin["parts"]):
        p=root/"wiki";p.mkdir()
        call("gh","run","download",source_pin["source_run"],"-n",f"wiki10-quant-part-{i:02}","-D",p)
        old=fields((p/"RESULT.hbp").read_text())
        assert all(old[k]==r[k] for k in ("raw_sha256","rooms_sha256","stubs_sha256"))
        assert sha(p/"rooms.bin")==r["rooms_sha256"] and sha(p/"stubs.bin")==r["stubs_sha256"]
        raw=p/"body.bin";call(B,"unpack",root/"prior.key",2,p/"rooms.bin",raw)
        assert raw.stat().st_size==500000000 and sha(raw)==r["raw_sha256"]
        sink=writer(fifos["WA-expanded"][i+1],procs["WA-expanded"][0]) if i<19 else None
        try:
            with raw.open("rb") as f:
                while b:=f.read(4*1024*1024):
                    whole.update(b)
                    if sink:sink.write(b)
        finally:
            if sink:sink.close()
        if i==19:raw.rename(root/"w-test.bin")
        shutil.rmtree(p)
        print("EXPANDED_WIKI|part="+str(i)+"|exact=1",flush=True)
    assert whole.hexdigest()==source_pin["source_sha256"]
    for p,log in procs.values():assert p.wait()==0;log.close()
finally:
    for p,log in procs.values():
        if p.poll() is None:p.kill();p.wait()
        if not log.closed:log.close()
with (root/"wa-test.bin").open("wb") as f:
    for name in ("w","a"):
        with (root/(name+"-test.bin")).open("rb") as s:shutil.copyfileobj(s,f,4*1024*1024)
rows=[]
for name in procs:
    key=root/(name+".key");assert key.stat().st_size==33554432
    packed=out/(name+".key.xz")
    with packed.open("wb") as f:call("xz","-6","-c",key,stdout=f)
    with (root/"verify.key").open("wb") as f:call("xz","-dc",packed,stdout=f)
    assert sha(root/"verify.key")==sha(key)
    for domain in ("w","a","wa"):
        src=root/(domain+"-test.bin");n=src.stat().st_size
        assert sha(src)==refs["WA",domain]["raw_sha256"]
        arc=root/"eval.arc";dst=root/"back.bin"
        call(B,"enc",key,2,src,n,arc);call(B,"dec",key,2,arc,n,dst)
        assert dst.stat().st_size==n and sha(dst)==sha(src)
        cost=arc.stat().st_size+packed.stat().st_size+B.stat().st_size
        reference=refs["WA" if name.startswith("WA") else "A",domain]
        row={"stack":name,"domain":domain,"raw_bytes":n,"raw_sha256":sha(src),"archive_bytes":arc.stat().st_size,
             "key_bytes":packed.stat().st_size,"decoder_bytes":B.stat().st_size,"member_bytes":cost,
             "baseline_member_bytes":reference["package_bytes"],"gain_bytes":reference["package_bytes"]-cost,"exact":True}
        rows.append(row);print("EXPANDED_EVAL|"+json.dumps(row,sort_keys=True),flush=True)
        arc.unlink();dst.unlink()
dump(out/"ADMITTED.json",{"files":added,"bytes":total,"status":"PASS"})
dump(out/"EXPANDED-RESULT.json",{"scope":"PUBLIC_ACCOUNT_EXPANSION_MASTER_KEY","status":"PASS","added_files":len(added),"added_bytes":total,
    "baseline_A_key_exact":True,"holdout_related_model_overlap_not_ruled_out":True,"rows":rows})
