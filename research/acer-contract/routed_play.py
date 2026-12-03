#!/usr/bin/env python3
"""Standalone reference playback for the experimental IX routed tar.
Only the package and Python 3/Linux x86-64 are required. No learning, router,
source samples, or candidate trials. SHA-256 checks detect corruption, not
malicious replacement of the entire package; use a trusted external digest.
"""
import hashlib, pathlib, struct, subprocess, tarfile, tempfile, sys
MAGIC=b"IXROUT01"
HEAD=struct.Struct("<8sHH32s32s32s32s")
ROW=struct.Struct("<IIB32s32s32s")
def digest(b):return hashlib.sha256(b).digest()
def require(ok):
    if not ok:raise ValueError("routed archive integrity/format failure")
def manifest(b):
    require(len(b)>=HEAD.size)
    magic,nb,nr,dh,eh,ph,total=HEAD.unpack_from(b)
    require(magic==MAGIC and 1<=nb<=32 and 1<=nr<=64)
    require(len(b)==HEAD.size+32*nb+ROW.size*nr)
    banks=[b[HEAD.size+32*i:HEAD.size+32*(i+1)] for i in range(nb)]
    require(len(set(banks))==nb)
    rows=[ROW.unpack_from(b,HEAD.size+32*nb+ROW.size*i) for i in range(nr)]
    for n,p,idx,*_ in rows:require(0<p<n<=1000000 and idx<nb)
    return dh,eh,ph,total,banks,rows
def play(path,output,expected_sha=None,expected_decoder=None):
    path=pathlib.Path(path)
    require(path.stat().st_size<=128*1024*1024)
    if expected_sha is not None:require(digest(path.read_bytes()).hex()==expected_sha)
    with tarfile.open(path,"r:") as t:
        members=t.getmembers()
        require(len(members)<=164 and all(m.isfile() and 0<=m.size<=16*1024*1024 for m in members))
        require(len({m.name for m in members})==len(members))
        names={m.name for m in members}
        def read(name):
            require(name in names)
            f=t.extractfile(name);require(f is not None)
            return f.read()
        dh,eh,ph,total,bank_hashes,rows=manifest(read("routes.bin"))
        expected={"routes.bin","glyph.bin","ix","routed_play.py"}
        expected|={f"bank-{i:02}.bin" for i in range(len(bank_hashes))}
        expected|={f"part-{i:03}.{kind}" for i in range(len(rows)) for kind in ("prefix","suffix")}
        require(names==expected)
        glyph=read("glyph.bin");decoder=read("ix");player=read("routed_play.py")
        require(len(glyph)==3080 and glyph[:8]==b"ACERGM01" and digest(glyph)==dh)
        require(digest(decoder)==eh and digest(player)==ph)
        require(player==pathlib.Path(__file__).read_bytes())
        if expected_decoder is not None:require(eh.hex()==expected_decoder)
        banks=[]
        for i,h in enumerate(bank_hashes):
            b=read(f"bank-{i:02}.bin")
            require(digest(b)==h and len(b)>=44 and b[:8]==b"ACERIX01" and b[8:40]==dh)
            n1,n2=struct.unpack_from("<HH",b,40)
            require(n1<=512 and n2<=512 and len(b)==44+4*(n1+n2))
            banks.append(b)
        # Validate every compressed member and its dictionary/route binding
        # before executing any decoder.
        payload=[]
        for i,(n,p,idx,rh,ah,bh) in enumerate(rows):
            a,b=read(f"part-{i:03}.prefix"),read(f"part-{i:03}.suffix")
            for arc,h,bank_index in ((a,ah,0),(b,bh,idx)):
                require(digest(arc)==h and len(arc)>=72)
                require(arc[:8]==b"ASIXPL01" and arc[8:40]==dh and arc[40:72]==bank_hashes[bank_index])
            payload.append((a,b))
        with tempfile.TemporaryDirectory() as temp:
            root=pathlib.Path(temp)
            exe=root/"ix";exe.write_bytes(decoder);exe.chmod(0o700)
            gp=root/"glyph.bin";gp.write_bytes(glyph)
            bp=[]
            for i,b in enumerate(banks):
                p=root/f"bank-{i:02}.bin";p.write_bytes(b);bp.append(p)
            combined=hashlib.sha256();out=bytearray();receipts=[]
            for (n,p,idx,rh,ah,bh),(a,b) in zip(rows,payload):
                parts=[]
                for arc,k,length in ((a,0,p),(b,idx,n-p)):
                    d=subprocess.run([str(exe),"decode",str(gp),str(bp[k])],input=arc,capture_output=True,check=True,timeout=30)
                    require(len(d.stdout)==length);parts.append(d.stdout)
                raw=b"".join(parts);require(digest(raw)==rh)
                combined.update(raw);out.extend(raw)
                receipts.append((n,rh.hex(),idx))
            require(combined.digest()==total)
            pathlib.Path(output).write_bytes(out)
            return {"raw_bytes":len(out),"raw_sha256":total.hex(),"records":receipts,"decoder_sha256":eh.hex(),
              "package_bytes":path.stat().st_size,"banks":len(banks)}
if __name__=="__main__":
    if len(sys.argv)!=4:raise SystemExit("usage: routed_play.py trusted-archive.tar output.bin expected-sha256")
    print(play(sys.argv[1],sys.argv[2],sys.argv[3]))
