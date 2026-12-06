#!/usr/bin/env python3
"""Crown II bounded root playback: Python stdlib + local xz + Linux executable ABI.
No repo, source corpus, trained key, expanded machine or restart checkpoint input.
Run: python3 -I -B bootstrap.py crown2.codex OUT
"""
import hashlib,json,lzma,os,pathlib,shutil,struct,subprocess,sys,tempfile
P=pathlib.Path
MAGIC=b"CROWN2R1"
NAMES=("W.counts.xz","A.counts.xz","counter","checkpoint","complete.wire")
def need(v):
    if not v:raise ValueError("Crown II verification failed")
def sha(p):
    with P(p).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def digest(b):return hashlib.sha256(b).hexdigest()
def exact(f,n):
    b=f.read(n);need(len(b)==n);return b
def inflate(b,n):
    need(0<=n<=64*1024*1024)
    d=lzma.LZMADecompressor();a=d.decompress(b,max_length=n+1)
    need(len(a)==n and d.eof and not d.unused_data);return a
def varint(f):
    x=0
    for i in range(10):
        b=exact(f,1)[0];need(i<9 or b<=1);x|=(b&127)<<(7*i)
        if b<128:need(i==0 or b!=0);return x
    raise ValueError("varint")
def counts(src,dst,mode):
    if mode=="dense":
        with lzma.open(src,"rb") as f,dst.open("wb") as w:shutil.copyfileobj(f,w,1<<20)
        return
    need(mode=="sparse")
    with lzma.open(src,"rb") as f,dst.open("wb") as w:
        need(exact(f,8)==b"CNT30V01");n=exact(f,8);w.write(b"CNT27001"+n);mass=0
        for _ in range(65536):
            mask=exact(f,32);buf=bytearray(4096)
            for i in range(256):
                if mask[i//8]&(1<<(i%8)):
                    a,b=varint(f),varint(f);need(a or b);struct.pack_into("<QQ",buf,i*16,a,b);mass+=a+b
            w.write(buf)
        need(not f.read(1) and mass==8*int.from_bytes(n,"little"))
def xz(src,dst):
    with dst.open("wb") as f:subprocess.run(["xz","-3","-c",str(src)],stdout=f,check=True)
def run(*a,**kw):subprocess.run(list(map(str,a)),check=True,**kw)
def unpack(codex,w):
    with codex.open("rb") as f:
        need(exact(f,8)==MAGIC)
        n,m=struct.unpack("<II",exact(f,8));need(0<n<=1<<20 and 0<m<=4<<20)
        h=exact(f,32);mb=inflate(exact(f,n),m);need(hashlib.sha256(mb).digest()==h)
        meta=json.loads(mb)
        need(meta["version"]==1 and tuple(e["name"] for e in meta["entries"])==NAMES)
        for e in meta["entries"]:
            need(0<e["packed_bytes"]<=64<<20 and 0<e["bytes"]<=64<<20)
            b=exact(f,e["packed_bytes"]);need(digest(b)==e["packed_sha256"])
            if e["codec"]=="xz":b=inflate(b,e["bytes"])
            else:need(e["codec"]=="raw")
            need(len(b)==e["bytes"] and digest(b)==e["sha256"])
            (w/e["name"]).write_bytes(b)
        need(not f.read(1))
    return meta
def play(codex,out):
    need(not out.exists())
    with tempfile.TemporaryDirectory(prefix="crown2-") as t:
        w=P(t);meta=unpack(codex,w)
        # No executable runs until the whole codex has been verified.
        for exe in ("counter","checkpoint"):os.chmod(w/exe,0o700)
        rows=meta["populations"];need([r["arm"] for r in rows]==["W","A","WA"])
        for r in rows[:2]:
            a=r["arm"];counts(w/(a+".counts.xz"),w/(a+".counts"),r["mode"])
            need(sha(w/(a+".counts"))==r["counts_sha256"])
        run(w/"counter","merge-counts",w/"W.counts",w/"A.counts",w/"WA.counts")
        for r in rows:
            a=r["arm"];p=w/(a+".counts");k=w/(a+".key")
            need(sha(p)==r["counts_sha256"]);run(w/"counter","key-counts",p,k)
            need(sha(k)==r["key_sha256"])
            for kind,src in (("counts",p),("key",k)):
                dst=w/"regenerated.xz";xz(src,dst);need(sha(dst)==r[kind+"_xz_sha256"]);dst.unlink()
            p.unlink()
            if a!="A":k.unlink()
        b=meta["body"];need(sha(w/"A.key")==b["key_sha256"])
        need(sha(w/"complete.wire")==b["reference_wire_sha256"])
        env=dict(os.environ,CROWN_HISTORY=str(w/"history.tmp"),CROWN_HISTORY_RING="131072")
        run(w/"checkpoint","decode",w/"complete.wire",w/"restored.bin",w/"A.key",b["total"],env=env)
        need((w/"restored.bin").stat().st_size==b["total"] and sha(w/"restored.bin")==b["source"]["sha256"])
        need(not (w/"history.tmp").exists())
        # Regenerate the operational checkpoint on demand, not from saved state.
        with (w/"restored.bin").open("rb") as f,(w/"prefix.bin").open("wb") as dst:
            remaining=b["cut"]
            while remaining:
                data=exact(f,min(1<<20,remaining));dst.write(data);remaining-=len(data)
        run(w/"checkpoint","freeze",w/"prefix.bin",w/"prefix.wire",w/"A.key",b["cut"],b["total"],w/"state.bin",env=env)
        need(sha(w/"state.bin")==b["state_sha256"] and (w/"state.bin").stat().st_size==b["state_bytes"])
        need(sha(w/"history.tmp")==b["history_sha256"] and sha(w/"prefix.wire")==b["prefix_wire_sha256"])
        out.mkdir()
        shutil.move(w/"restored.bin",out/"restored.bin")
        result={"status":"PASS","scope":"TWO_FILE_ROOT_FULL_STATISTICS_AND_BOUNDED_BODY","population_bytes":15056270056,"exact_frozen_members":6,"exact_original_body_bytes":b["total"],"restored_sha256":b["source"]["sha256"],"regenerated_checkpoint_bytes":b["state_bytes"],"regenerated_checkpoint_sha256":b["state_sha256"],"retained_checkpoint_bytes":0,"retained_history_bytes":0,"original_source_required":False,"expanded_key_required":False,"codex_sha256":sha(codex),"codex_bytes":codex.stat().st_size,"bootstrap_bytes":P(__file__).stat().st_size,"host_dependencies":"Python 3.11+ stdlib, xz, Linux x86-64 ABI; not counted as bundled files"}
        result["root_bytes"]=result["bootstrap_bytes"]+result["codex_bytes"]
        (out/"RESULT.json").write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
        print("CROWN2_ROOT_PLAY|"+json.dumps(result,sort_keys=True),flush=True)
    # TemporaryDirectory removes regenerated machines, counts, keys, checkpoint, history.
if __name__=="__main__":
    need(len(sys.argv)==3);play(P(sys.argv[1]).resolve(),P(sys.argv[2]).resolve())
