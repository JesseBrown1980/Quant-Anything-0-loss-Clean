#!/usr/bin/env python3
"""Direct public Wiki10 -> original reversible rooms. No raw disk copy; no GGUF.
Python is I/O orchestration only. Quant and reverse are the unchanged Rust codec.
"""
import hashlib
import os
from pathlib import Path
import subprocess
import time

N = 10_000_000_000
URL = "https://archive.org/download/enwiki-20180101/enwiki-20180101-pages-articles.xml.bz2"
EXPECTED = "b7419346497fd83c3eb6db5069b6c5f001fd28f6ff3791bbb08c29cd21c6a729"
ACER = "14a033c63a5d03eecdc205e8f7875ece7985a4d278877b0214980d5b3d675f52"
BIN = "work/asolaria_codex"
KEY = "work/key.raw"
OUT = Path("derived")
META = OUT / "function-bank"
ROOM = 3200
BLOCK = 4 * 1024 * 1024

def hash_file(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        while b := f.read(BLOCK):
            h.update(b)
    return h.hexdigest()

def row(s):
    print(s, flush=True)

def fields(line):
    return dict(s.split("=",1) for s in line.strip().split("|")[1:] if "=" in s)

def main():
    OUT.mkdir(exist_ok=True)
    META.mkdir(exist_ok=True)
    manifest = []
    source = hashlib.sha256()
    raw_digests = []
    start = time.monotonic_ns()
    net = subprocess.Popen(["curl","--fail","--location","--proto","=https","--proto-redir","=https","--connect-timeout","15","--silent","--show-error",URL], stdout=subprocess.PIPE)
    dec = subprocess.Popen(["bzip2","-dc"],stdin=net.stdout,stdout=subprocess.PIPE)
    net.stdout.close()
    try:
        for i in range(20):
            n=500_000_000
            p=OUT / ("part-%02d" % i); p.mkdir(exist_ok=True)
            rooms=p/"rooms.bin"; stubs=p/"stubs.bin"
            enc=subprocess.Popen([BIN,"pack",KEY,"2","/dev/stdin",str(rooms),str(stubs)],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
            h=hashlib.sha256()
            remaining=n
            try:
                while remaining:
                    b=dec.stdout.read(min(BLOCK,remaining))
                    if not b: raise RuntimeError("short source")
                    source.update(b);h.update(b);enc.stdin.write(b);remaining-=len(b)
                enc.stdin.close()
                log=enc.stdout.read().decode()
                assert enc.wait()==0,log
            finally:
                if enc.poll() is None:
                    enc.kill();enc.wait()
            d=fields(log)
            assert int(d["body_bytes_taken"])==n
            assert rooms.stat().st_size==int(d["rooms"])*ROOM
            assert stubs.stat().st_size==int(d["rooms"])*8
            raw_digests.append(h.hexdigest())
            row("W10_PACK|part=%02d|raw=%d|rooms=%s|rooms_bytes=%d|stubs_bytes=%d|raw_sha256=%s|elapsed_ns=%d"%(i,n,d["rooms"],rooms.stat().st_size,stubs.stat().st_size,h.hexdigest(),time.monotonic_ns()-start))
    finally:
        for p in (dec,net):
            if p.poll() is None:p.terminate()
            p.wait()
    assert source.hexdigest()==EXPECTED,source.hexdigest()
    ingest_ns=time.monotonic_ns()-start
    restored=hashlib.sha256();total=0
    for i in range(20):
        p=OUT / ("part-%02d" % i);rooms=p/"rooms.bin";stubs=p/"stubs.bin"
        # Independently verify every stub and full file digest before decoding.
        hr=hashlib.sha256();hs=hashlib.sha256();k=0
        with rooms.open("rb") as f,stubs.open("rb") as s:
            while b:=f.read(ROOM):
                assert len(b)==ROOM
                x=s.read(8);assert x==hashlib.sha256(b).digest()[:8]
                hr.update(b);hs.update(x);k+=1
            assert s.read(1)==b""
        rd,wr=os.pipe()
        proc=subprocess.Popen([BIN,"unpack",KEY,"2",str(rooms),"/dev/fd/"+str(wr)],pass_fds=(wr,),stdout=subprocess.PIPE)
        os.close(wr);h=hashlib.sha256();n=0
        with os.fdopen(rd,"rb") as f:
            while b:=f.read(BLOCK):
                h.update(b);restored.update(b);n+=len(b)
        log=proc.communicate()[0].decode();assert proc.returncode==0,log
        assert n==500_000_000 and h.hexdigest()==raw_digests[i]
        d=fields(log);assert int(d["body_bytes"])==n and d["body_sha256"]==h.hexdigest() and int(d["rooms"])==k
        r="W10_PART|part=%02d|raw_bytes=%d|raw_sha256=%s|rooms=%d|rooms_bytes=%d|rooms_sha256=%s|stubs_bytes=%d|stubs_sha256=%s|restore=EXACT"%(i,n,h.hexdigest(),k,rooms.stat().st_size,hr.hexdigest(),stubs.stat().st_size,hs.hexdigest())
        (p/"RESULT.hbp").write_text(r+"\n");manifest.append(r);row(r)
        total+=rooms.stat().st_size+stubs.stat().st_size
    assert restored.hexdigest()==EXPECTED
    import shutil
    for src,name in [("master-key/masterkey.xz","masterkey.xz"),("master-key/order.txt","order.txt"),("rust/src/main.rs","main.rs"),("rust/Cargo.toml","Cargo.toml"),(__file__,"wiki10_direct_rooms.py"),(BIN,"asolaria_codex-linux-x86_64")]:
        shutil.copyfile(src,META/name)
    instruction="Compile main.rs with Rust 1.81: rustc +1.81.0 --edition=2021 -O main.rs -o asolaria_codex\nExpand masterkey.xz with xz -dc to key.raw. For each part-00 through part-19 in order: asolaria_codex unpack key.raw 2 part-NN/rooms.bin part-NN.raw. Concatenate decoded pieces in numeric order; expected SHA256 "+EXPECTED+". No Internet corpus required. Stubs and RESULT.hbp verify stored rooms. The 2018 public source is not the Acer body.\n"
    (META/"RESTORE.txt").write_text(instruction)
    meta_bytes=sum(p.stat().st_size for p in META.iterdir() if p.is_file())
    result="W10_DIRECT_ROOMS_PASS|source_bytes=%d|source_sha256=%s|historical_match=%d|parts=20|rooms_and_stubs_bytes=%d|function_bank_bytes=%d|restore_sha256=%s|ingest_ns=%d|total_ns=%d|raw_persisted=0|gguf=0|recursive_quant=NOT_RUN"%(N,EXPECTED,int(EXPECTED==ACER),total,meta_bytes,restored.hexdigest(),ingest_ns,time.monotonic_ns()-start)
    (META/"MANIFEST.hbp").write_text("\n".join(manifest+[result])+"\n")
    (META/"SHA256SUMS").write_text("\n".join(hash_file(p)+"  "+p.name for p in sorted(META.iterdir()) if p.is_file() and p.name!="SHA256SUMS")+"\n")
    row(result)

if __name__=="__main__":
    main()
