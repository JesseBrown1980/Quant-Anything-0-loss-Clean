#!/usr/bin/env python3
"""Exact count-tree factorization, followed by the accepted Crown II playback.
Python integer-only experimental reference. No raw corpus or outside artifacts at PLAY.
"""
import hashlib,io,json,lzma,pathlib,struct,subprocess,sys,tempfile,shutil
P=pathlib.Path
MAGIC=b"C2TREE01";BASE=b"CROWN2R1";LIMIT=64<<20
def need(x):
    if not x:raise ValueError("tree root invariant")
def digest(b):return hashlib.sha256(b).hexdigest()
def exact(f,n):
    b=f.read(n);need(len(b)==n);return b
def get(f):
    x=0
    for i in range(10):
        b=exact(f,1)[0];need(i<9 or b<=1);x|=(b&127)<<(7*i)
        if b<128:need(i==0 or b!=0);return x
    raise ValueError("varint")
def put(f,x):
    need(0<=x<1<<64)
    while x>=128:f.write(bytes([(x&127)|128]));x>>=7
    f.write(bytes([x]))
def read_block(f):
    mask=exact(f,32);a=[(0,0)]*256
    for i in range(256):
        if mask[i//8]&(1<<(i%8)):
            a[i]=(get(f),get(f));need(any(a[i]))
    return a
def write_block(f,a):
    mask=bytearray(32)
    for i,v in enumerate(a):
        if any(v):mask[i//8]|=1<<(i%8)
    f.write(mask)
    for x,y in a:
        if x or y:put(f,x);put(f,y)
def check(a):
    need(a[0]==(0,0))
    for i in range(1,128):
        need(sum(a[2*i])==a[i][0] and sum(a[2*i+1])==a[i][1])
def transform(src,mode):
    f=io.BytesIO(lzma.decompress(src));need(exact(f,8)==b"CNT30V01")
    n=exact(f,8);out=io.BytesIO();out.write(b"TREE3301"+n)
    total=0
    for _ in range(65536):
        a=read_block(f);check(a);t=sum(a[1]);total+=t
        if mode=="tree":
            put(out,t)
            for x,y in a[1:]:
                if x or y:put(out,min(x,y)*2+int(x>y))
        else:
            leaves=[v for pair in a[128:] for v in pair]
            mask=bytearray(32)
            for i,v in enumerate(leaves):
                if v:mask[i//8]|=1<<(i%8)
            out.write(mask)
            for v in leaves:
                if v:put(out,v)
    need(not f.read(1) and total==int.from_bytes(n,"little"))
    return lzma.compress(out.getvalue(),preset=6)
def reverse(src,mode):
    f=io.BytesIO(lzma.decompress(src));need(exact(f,8)==b"TREE3301")
    n=exact(f,8);out=io.BytesIO();out.write(b"CNT30V01"+n);total=0
    for _ in range(65536):
        a=[(0,0)]*256
        if mode=="tree":
            t=get(f);totals=[0]*512;totals[1]=t
            for i in range(1,256):
                z=totals[i]
                if z:
                    v=get(f);m=v//2;need(2*m<=z and not (2*m==z and v&1))
                    x,y=(z-m,m) if v&1 else (m,z-m)
                    a[i]=(x,y);totals[2*i]=x;totals[2*i+1]=y
        else:
            need(mode=="leaves");mask=exact(f,32)
            leaves=[get(f) if mask[i//8]&(1<<(i%8)) else 0 for i in range(256)]
            for i in range(128,256):a[i]=(leaves[2*(i-128)],leaves[2*(i-128)+1])
            for i in range(127,0,-1):a[i]=(sum(a[2*i]),sum(a[2*i+1]))
        check(a);total+=sum(a[1]);write_block(out,a)
    need(not f.read(1) and total==int.from_bytes(n,"little"))
    # Original CIPC30 sparse stream was XZ -3. Exact compressed bytes are tested.
    return subprocess.run(["xz","-3","-c"],input=out.getvalue(),stdout=subprocess.PIPE,check=True).stdout
def split_base(raw):
    f=io.BytesIO(raw);need(exact(f,8)==BASE)
    n,m=struct.unpack("<II",exact(f,8));h=exact(f,32);b=exact(f,n);meta=lzma.decompress(b)
    need(len(meta)==m and bytes.fromhex(digest(meta))==h)
    entries=json.loads(meta)["entries"]
    header=raw[:f.tell()];members=[exact(f,e["packed_bytes"]) for e in entries]
    need(not f.read(1))
    for e,b in zip(entries,members):need(digest(b)==e["packed_sha256"])
    need([e["name"] for e in entries]==["W.counts.xz","A.counts.xz","counter","checkpoint","complete.wire"])
    return header,members
def pack():
    r=P("root");proof=json.loads(P("accepted/RESULT.json").read_text())
    boot=(r/"bootstrap.py").read_bytes();raw=(r/"crown2.codex").read_bytes()
    need(proof["status"]=="PASS" and proof["codex_sha256"]==digest(raw) and proof["root_bytes"]==len(boot)+len(raw))
    header,members=split_base(raw);records=[];data=[];rows=[]
    for i,b in enumerate(members):
        options=[("raw",b)]
        if i<2:
            for mode in ("tree","leaves"):
                z=transform(b,mode);need(reverse(z,mode)==b);options.append((mode,z))
        mode,z=min(options,key=lambda x:(len(x[1]),x[0]!="raw",x[0]))
        records.append(dict(mode=mode,bytes=len(z),sha256=digest(z),original_sha256=digest(b),original_bytes=len(b)))
        rows.append(dict(index=i,original_bytes=len(b),candidates={k:len(v) for k,v in options},selected=mode,selected_bytes=len(z)));data.append(z)
        print("TREE_MEMBER|"+json.dumps(rows[-1],sort_keys=True),flush=True)
    meta=dict(version=1,base_sha256=digest(raw),base_bytes=len(raw),bootstrap_sha256=digest(boot),records=records)
    mb=json.dumps(meta,sort_keys=True,separators=(",",":")).encode()
    chunks=[lzma.compress(boot,preset=6),header]+data
    out=P("candidate");out.mkdir();shutil.copyfile(__file__,out/"bootstrap.py")
    with (out/"crown2.codex").open("wb") as f:
        f.write(MAGIC+struct.pack("<I",len(mb))+bytes.fromhex(digest(mb))+mb)
        for b in chunks:f.write(struct.pack("<Q",len(b)));f.write(b)
    size=sum(p.stat().st_size for p in out.iterdir());baseline=len(raw)+len(boot)
    selected="candidate" if size<baseline else "base"
    shutil.copytree(out if selected=="candidate" else r,"winner")
    m=dict(status="FROZEN",rows=rows,baseline_bytes=baseline,candidate_bytes=size,selected=selected,selected_bytes=min(size,baseline),bytes_saved=max(0,baseline-size),base_sha256=digest(raw),base_bootstrap_sha256=digest(boot),scope="EXACT_PREFIX_TREE_FACTOR_REBUILDS_PRIOR_ROOT",host_runtime_excluded=True)
    P("metrics").mkdir();P("metrics/RESULT.json").write_text(json.dumps(m,sort_keys=True,indent=2)+"\n")
    print("TREE_FREEZE|"+json.dumps(m,sort_keys=True),flush=True)
def unwrap(src,out,only):
    f=io.BytesIO(src.read_bytes());need(exact(f,8)==MAGIC);n=struct.unpack("<I",exact(f,4))[0];need(n<1<<20)
    h=exact(f,32);mb=exact(f,n);need(bytes.fromhex(digest(mb))==h);m=json.loads(mb)
    need(m["version"]==1 and len(m["records"])==5)
    def chunk():
        n=struct.unpack("<Q",exact(f,8))[0];need(n<=LIMIT);return exact(f,n)
    boot=lzma.decompress(chunk());header=chunk();need(digest(boot)==m["bootstrap_sha256"])
    parts=[header]
    for r in m["records"]:
        b=chunk();need(len(b)==r["bytes"] and digest(b)==r["sha256"])
        if r["mode"]!="raw":b=reverse(b,r["mode"])
        need(len(b)==r["original_bytes"] and digest(b)==r["original_sha256"]);parts.append(b)
    need(not f.read(1));raw=b"".join(parts);need(len(raw)==m["base_bytes"] and digest(raw)==m["base_sha256"])
    print("TREE_RESTORE|exact_prior_codex=1|exact_prior_bootstrap=1|status=PASS",flush=True)
    if only:
        out.mkdir();(out/"bootstrap.py").write_bytes(boot);(out/"crown2.codex").write_bytes(raw)
    else:
        with tempfile.TemporaryDirectory(prefix="crown-tree-") as d:
            p=P(d);(p/"bootstrap.py").write_bytes(boot);(p/"crown2.codex").write_bytes(raw)
            subprocess.run([sys.executable,"-I","-B",str(p/"bootstrap.py"),str(p/"crown2.codex"),str(out.resolve())],check=True)
if __name__=="__main__":
    if sys.argv[1:]==["--pack"]:pack()
    else:
        need(len(sys.argv) in (3,4));unwrap(P(sys.argv[1]),P(sys.argv[2]),len(sys.argv)==4 and sys.argv[3]=="--unwrap-only")
