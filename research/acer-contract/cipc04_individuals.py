#!/usr/bin/env python3
"""Individual exposure tournament: duplicates intentionally retained, matched unique control.
All-entry freezes include original held-out GGUF bodies; those evaluations are in-sample.
"""
import hashlib,json,os,pathlib,shutil,subprocess,time,errno
P=pathlib.Path
root=P("individual-work");root.mkdir()
out=P("individual-result");out.mkdir()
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
rows_in=inv["files"]
assert len(rows_in)==142 and sum(r["bytes"] for r in rows_in)==5056270056
assert len({(r["type"],r["repo"],r["revision"],r["path"]) for r in rows_in})==len(rows_in)
assert all(r["status"]!="gated" for r in rows_in)
# Full arms see absolutely every repository entry; comparison arms use the
# same evaluation exclusion policy. Every eligible repeated entry votes once.
holdout={r["sha256"] for r in m["files"] if r["split"]!="train"}
def quarantine(r):
    label=(r["repo"]+"/"+r["path"]).upper()
    return any(x in label for x in ("WIKIPEDIA","WIKI10","ENWIKI","FABLE"))
excluded_ids={r["identity"] for r in rows_in if quarantine(r)}
excluded_sha=holdout|{r["lfs_sha256"] for r in rows_in if quarantine(r) and r["lfs_sha256"]}
def authenticate(r,path):
    call("curl","--fail","--location","--retry","4","--silent","--show-error",r["url"],"-o",path)
    assert path.stat().st_size==r["bytes"]
    h=hashlib.sha256();git=hashlib.sha1();git.update(("blob "+str(r["bytes"])+"\0").encode())
    with path.open("rb") as f:
        assert f.read(4)==b"GGUF";f.seek(0)
        while b:=f.read(4*1024*1024):h.update(b);git.update(b)
    digest=h.hexdigest()
    if r["lfs_sha256"]:assert digest==r["lfs_sha256"]
    else:assert git.hexdigest()==r["git_blob"]
    return digest
# Resolve SHA256 identities for quarantined non-LFS bodies before admission.
for r in rows_in:
    if quarantine(r) and not r["lfs_sha256"]:
        tmp=root/"preflight.gguf";excluded_sha.add(authenticate(r,tmp));tmp.unlink()
arms=("WA-unique","WA-individuals","WA-all","A-all")
fifos={};procs={};exposure={k:{"participants":0,"bytes":0} for k in arms}
for name in arms:
    paths=[root/(name+f"-a{i:03}.fifo") for i in range(len(rows_in))]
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
seen=set();all_seen=set();admitted=[]
try:
    for i,r in enumerate(rows_in):
        body=root/"participant.gguf"
        digest=authenticate(r,body)
        safe=digest not in excluded_sha and r["identity"] not in excluded_ids and not quarantine(r)
        duplicate=digest in all_seen;all_seen.add(digest)
        unique=safe and digest not in seen
        if safe:seen.add(digest)
        selected={"WA-unique":unique,"WA-individuals":safe,"WA-all":True,"A-all":True}
        # Each participant has its own stream boundary, even an identical
        # byte body. Empty streams implement exclusion in control arms.
        for name in arms:
            with writer(fifos[name][i],procs[name][0]) as sink:
                if selected[name]:
                    with body.open("rb") as f:shutil.copyfileobj(f,sink,4*1024*1024)
                    exposure[name]["participants"]+=1;exposure[name]["bytes"]+=r["bytes"]
        rec={"participant":i,"repo":r["repo"],"type":r["type"],"revision":r["revision"],"path":r["path"],
             "bytes":r["bytes"],"sha256":digest,"duplicate_content":duplicate,"selected":selected}
        admitted.append(rec);print("INDIVIDUAL_GGUF|"+json.dumps(rec,sort_keys=True),flush=True)
        body.unlink()
        dump(out/"INDIVIDUAL-ADMISSION.json",{"status":"IN_PROGRESS","participants":admitted,"exposure":exposure})
    assert exposure["WA-all"]==exposure["A-all"]=={"participants":142,"bytes":5056270056}
    assert exposure["WA-individuals"]["participants"]>exposure["WA-unique"]["participants"]
    assert exposure["WA-unique"]["participants"]==len(seen)
    assert {r["sha256"] for r in admitted if r["selected"]["WA-individuals"]}=={r["sha256"] for r in admitted if r["selected"]["WA-unique"]}
    print("INDIVIDUAL_EXPOSURE|"+json.dumps(exposure,sort_keys=True),flush=True)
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
        with raw.open("rb") as f:
            while b:=f.read(4*1024*1024):whole.update(b)
        if i<19:
            for name in arms:
                if name.startswith("WA"):
                    with writer(fifos[name][len(rows_in)+i],procs[name][0]) as sink,raw.open("rb") as f:
                        shutil.copyfileobj(f,sink,4*1024*1024)
        else:raw.rename(root/"w-test.bin")
        shutil.rmtree(p)
        print("INDIVIDUAL_WIKI|part="+str(i)+"|exact=1",flush=True)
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
             "baseline_member_bytes":reference["package_bytes"],"gain_bytes":reference["package_bytes"]-cost,"exact":True,"evaluation_contains_trained_GGUFs":name.endswith("-all") and domain in ("a","wa")}
        rows.append(row);print("INDIVIDUAL_EVAL|"+json.dumps(row,sort_keys=True),flush=True)
        arc.unlink();dst.unlink()
dump(out/"INDIVIDUAL-ADMISSION.json",{"status":"PASS","participants":admitted,"exposure":exposure})
by={(r["stack"],r["domain"]):r for r in rows}
gains={d:by["WA-unique",d]["member_bytes"]-by["WA-individuals",d]["member_bytes"] for d in ("w","a","wa")}
dump(out/"INDIVIDUAL-RESULT.json",{"scope":"ACCOUNT_WIDE_INDIVIDUAL_EXPOSURES","status":"PASS","exposure":exposure,"unique_sha256":len(all_seen),
    "source_boundary_reset_per_participant":True,"duplicate_gain_bytes":gains,"related_artifact_overlap_not_ruled_out":True,
    "all_entry_GGUF_evaluations_in_sample":True,"rows":rows})
