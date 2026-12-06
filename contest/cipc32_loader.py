#!/usr/bin/env python3
"""Recursively unwrap authenticated Crown layers using one shared cold engine."""
import base64,hashlib,lzma,os,pathlib,struct,subprocess,sys,tempfile
P=pathlib.Path
MAGIC=b"C2LAYR01"
BASE=b"CROWN2R1"
FMT="<8sBBQQ32s32s"
SIZE=struct.calcsize(FMT)
LIMIT=64<<20
def need(x):
    if not x:raise ValueError("recursive Crown verification")
def digest(b):return hashlib.sha256(b).digest()
def unpack_xz(b,n):
    need(0<n<=LIMIT)
    d=lzma.LZMADecompressor()
    x=d.decompress(b,max_length=n+1)
    need(len(x)==n and d.eof and not d.unused_data)
    return x
def unwrap(codex,out,only=False):
    need(not out.exists())
    with tempfile.TemporaryDirectory(prefix="crown-layers-") as t:
        w=P(t);raw=codex.read_bytes();need(len(raw)<=LIMIT)
        base=unpack_xz(base64.b85decode(BASE_PACKED),BASE_BYTES)
        need(digest(base).hex()==BASE_SHA)
        (w/"bootstrap.py").write_bytes(base)
        if ENGINE_PACKED:
            engine=unpack_xz(base64.b85decode(ENGINE_PACKED),ENGINE_BYTES)
            need(digest(engine).hex()==ENGINE_SHA)
            (w/"engine").write_bytes(engine);os.chmod(w/"engine",0o700)
        depth=None;steps=0
        while raw.startswith(MAGIC):
            need(len(raw)>=SIZE)
            magic,codec,d,n,packed,original_hash,payload_hash=struct.unpack(FMT,raw[:SIZE])
            need(magic==MAGIC and 1<=d<=3 and 0<n<=LIMIT and packed==len(raw)-SIZE)
            if depth is not None:need(d==depth)
            payload=raw[SIZE:];need(digest(payload)==payload_hash)
            if codec==1:
                previous=unpack_xz(payload,n)
            else:
                need(codec==2 and ENGINE_PACKED)
                (w/"outer.wire").write_bytes(payload)
                env=dict(os.environ,CROWN_HISTORY=str(w/"history.tmp"),CROWN_HISTORY_RING="16777216")
                subprocess.run([str(w/"engine"),"decode",str(w/"outer.wire"),str(w/"previous.bin"),"cold",str(n)],check=True,env=env)
                previous=(w/"previous.bin").read_bytes();(w/"previous.bin").unlink();(w/"outer.wire").unlink()
                need(not (w/"history.tmp").exists())
            need(len(previous)==n and digest(previous)==original_hash)
            steps+=1;depth=d-1;raw=previous
            print("LAYER_RESTORE|layer="+str(d)+"|bytes="+str(n)+"|sha256="+digest(raw).hex(),flush=True)
        need(depth==0 and steps>=1 and raw.startswith(BASE) and len(raw)==BASE_CODEX_BYTES and digest(raw).hex()==BASE_CODEX_SHA)
        (w/"crown2.codex").write_bytes(raw)
        print("LAYER_CHAIN|steps="+str(steps)+"|base_bootstrap_exact=1|base_codex_exact=1|status=PASS",flush=True)
        if only:
            out.mkdir();(out/"bootstrap.py").write_bytes(base);(out/"crown2.codex").write_bytes(raw)
        else:
            subprocess.run([sys.executable,"-I","-B",str(w/"bootstrap.py"),str(w/"crown2.codex"),str(out)],check=True)
if __name__=="__main__":
    need(len(sys.argv) in (3,4))
    unwrap(P(sys.argv[1]).resolve(),P(sys.argv[2]).resolve(),len(sys.argv)==4 and sys.argv[3]=="--unwrap-only")
