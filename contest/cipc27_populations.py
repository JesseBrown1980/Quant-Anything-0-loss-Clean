#!/usr/bin/env python3
"""Full W and A populations, exact additive joint freeze before probability quantization."""
import errno,hashlib,json,os,pathlib,shutil,subprocess,sys,time
P=pathlib.Path
def sha(p):
    with P(p).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def call(*a,**kw):return subprocess.run(list(map(str,a)),check=True,**kw)
def dump(p,x):P(p).write_text(json.dumps(x,sort_keys=True,indent=2)+"\n")
def load(p):return json.loads(P(p).read_text())
def writer(path,proc):
    while True:
        assert proc.poll() is None,"trainer stopped before opening input"
        try:fd=os.open(path,os.O_WRONLY|os.O_NONBLOCK)
        except OSError as e:
            if e.errno!=errno.ENXIO:raise
            time.sleep(1);continue
        os.set_blocking(fd,True)
        return os.fdopen(fd,"wb")
def xz(src,dst):
    with P(dst).open("wb") as f:call("xz","-3","-c",src,stdout=f)
def unxz(src,dst):
    with P(dst).open("wb") as f:call("xz","-dc",src,stdout=f)
def freeze(arm):
    b=P("counter").resolve();out=P("population");out.mkdir()
    work=P("work");work.mkdir()
    if arm=="W":
        m=load("source-tools/wiki10.json")
        assert m["source_bytes"]==10000000000 and m["source_sha256"]=="b7419346497fd83c3eb6db5069b6c5f001fd28f6ff3791bbb08c29cd21c6a729"
        paths=[work/"wiki.fifo"]
        unxz("source-tools/source-recovery.key.xz",work/"recover.key")
    else:
        assert arm=="A"
        inv=load("expanded-inventory/HF-GGUF-INVENTORY.json")
        m=load("accepted-all/INDIVIDUAL-ADMISSION.json")
        assert m["status"]=="PASS" and m["exposure"]["A-all"]=={"participants":142,"bytes":5056270056}
        assert len(inv["files"])==len(m["participants"])==142
        paths=[work/f"{i:03}.fifo" for i in range(142)]
    for p in paths:os.mkfifo(p)
    log=(out/"COUNT.log").open("w")
    proc=subprocess.Popen([str(b),"counts",str(work/"all.counts"),*map(str,paths)],stdout=log)
    rows=[];whole=hashlib.sha256()
    try:
        if arm=="W":
            # One FIFO remains open for all twenty ordered parts; no reset of the
            # two-byte context at artificial 500 MB boundaries.
            with writer(paths[0],proc) as sink:
                for i,r in enumerate(m["parts"]):
                    p=work/"rooms";p.mkdir()
                    call("gh","run","download",m["source_run"],"-n",f"wiki10-quant-part-{i:02}","-D",p)
                    assert sha(p/"rooms.bin")==r["rooms_sha256"] and sha(p/"stubs.bin")==r["stubs_sha256"]
                    body=work/"body.bin";call("source-tools/quant","unpack",work/"recover.key",2,p/"rooms.bin",body)
                    assert body.stat().st_size==500000000 and sha(body)==r["raw_sha256"]
                    with body.open("rb") as f:
                        while chunk:=f.read(4*1024*1024):whole.update(chunk);sink.write(chunk)
                    rows.append({"id":i,"bytes":500000000,"sha256":r["raw_sha256"]})
                    body.unlink();shutil.rmtree(p);print("FULL_WIKI|"+json.dumps(rows[-1]),flush=True)
            assert whole.hexdigest()==m["source_sha256"] and len(rows)==20
        else:
            for i,(r,a) in enumerate(zip(inv["files"],m["participants"])):
                assert a["participant"]==i and r["repo"]==a["repo"] and r["revision"]==a["revision"] and r["path"]==a["path"] and r["bytes"]==a["bytes"]
                body=work/"body.gguf"
                call("curl","--fail","--location","--retry","4","--silent","--show-error",r["url"],"-o",body)
                assert body.stat().st_size==r["bytes"] and sha(body)==a["sha256"]
                with body.open("rb") as f,writer(paths[i],proc) as sink:
                    assert f.read(4)==b"GGUF";f.seek(0)
                    while chunk:=f.read(4*1024*1024):whole.update(chunk);sink.write(chunk)
                rows.append({"id":i,"repo":r["repo"],"revision":r["revision"],"path":r["path"],"bytes":r["bytes"],"sha256":a["sha256"]})
                body.unlink();print("FULL_GGUF|"+json.dumps(rows[-1]),flush=True)
        assert proc.wait()==0
    finally:
        if proc.poll() is None:proc.kill();proc.wait()
        log.close()
    n=sum(r["bytes"] for r in rows)
    assert n==(10000000000 if arm=="W" else 5056270056)
    call(b,"key-counts",work/"all.counts",work/"all.key")
    if arm=="A":
        unxz("accepted-all/A-all.key.xz",work/"old.key")
        assert sha(work/"all.key")==sha(work/"old.key")
    xz(work/"all.counts",out/"counts.xz");xz(work/"all.key",out/"key.xz")
    dump(out/"POPULATION.json",{"status":"PASS","arm":arm,"source_bytes":n,"ordered_sha256":whole.hexdigest(),"sources":rows,"source_boundaries":"one continuous Wiki10 stream" if arm=="W" else "reset per GGUF entry; duplicate identities retained","counts_sha256":sha(work/"all.counts"),"key_sha256":sha(work/"all.key"),"counts_xz_bytes":(out/"counts.xz").stat().st_size,"key_xz_bytes":(out/"key.xz").stat().st_size,"key_matches_original_A":arm=="A"})
    shutil.rmtree(work)
def combine():
    out=P("joint");out.mkdir();b=P("counter").resolve()
    w=P("pop-W");a=P("pop-A")
    wr=load(w/"POPULATION.json");ar=load(a/"POPULATION.json")
    assert wr["status"]==ar["status"]=="PASS" and wr["source_bytes"]==10000000000 and ar["source_bytes"]==5056270056
    for p,r,name in ((w,wr,"W"),(a,ar,"A")):
        unxz(p/"counts.xz",name+".counts");assert sha(name+".counts")==r["counts_sha256"]
    call(b,"merge-counts","W.counts","A.counts","WA.counts")
    call(b,"key-counts","WA.counts","WA.key")
    xz("WA.counts",out/"counts.xz");xz("WA.key",out/"key.xz")
    dump(out/"POPULATION.json",{"status":"PASS","arm":"WA","source_bytes":15056270056,"source_records":162,"parent_receipts":{"W":sha(w/"POPULATION.json"),"A":sha(a/"POPULATION.json")},"source_boundaries":"W continuous; A reset per entry; reset between W and A","counts_sha256":sha("WA.counts"),"key_sha256":sha("WA.key"),"counts_xz_bytes":(out/"counts.xz").stat().st_size,"key_xz_bytes":(out/"key.xz").stat().st_size,"raw_training_repeated":False})
if __name__=="__main__":
    if sys.argv[1]=="WA":combine()
    else:freeze(sys.argv[1])
