#!/usr/bin/env python3
"""Exact layout tournament for the accepted CIPC33 two-file root."""
import hashlib,io,json,lzma,pathlib,struct,subprocess,sys,tempfile,shutil
P=pathlib.Path
MAGIC=b"C2LAY034";TREE=b"C2TREE01";LIMIT=64<<20
def need(x):
    if not x:raise ValueError("layout invariant")
def sha(b):return hashlib.sha256(b).hexdigest()
def exact(f,n):
    b=f.read(n);need(len(b)==n);return b
def get(f):
    v=0
    for i in range(10):
        b=exact(f,1)[0];need(i<9 or b<=1);v|=(b&127)<<(7*i)
        if b<128:need(i==0 or b);return v
    raise ValueError("varint")
def put(v):
    need(0<=v<1<<64);b=bytearray()
    while v>=128:b.append((v&127)|128);v>>=7
    b.append(v);return bytes(b)
def join(parts):
    return b"".join(struct.pack("<Q",len(b))+b for b in parts)
def split(raw,n):
    f=io.BytesIO(raw);parts=[]
    for _ in range(n):
        size=struct.unpack("<Q",exact(f,8))[0];need(size<=LIMIT);parts.append(exact(f,size))
    need(not f.read(1));return parts
def xz(b):return lzma.compress(b,preset=6)
def expand(b):
    d=lzma.LZMADecompressor();v=d.decompress(b,max_length=LIMIT+1)
    need(len(v)<=LIMIT and d.eof and not d.unused_data);return v
def transform(raw,mode):
    f=io.BytesIO(raw);h=exact(f,16);need(h[:8]==b"TREE3301")
    masks=bytearray();values=bytearray();gaps=bytearray();mass=0
    for _ in range(65536):
        m=exact(f,32);masks.extend(m);ids=[]
        for i in range(256):
            if m[i//8]&(1<<(i%8)):
                a=get(f);need(a>0);mass+=a;values.extend(put(a));ids.append(i)
        if mode=="gaps":
            gaps.extend(put(len(ids)));prev=-1
            for i in ids:gaps.extend(put(i-prev-1));prev=i
    need(not f.read(1) and mass==int.from_bytes(h[8:],"little"))
    if mode=="gaps":layout=bytes(gaps)
    elif mode=="transpose":layout=b"".join(masks[i::32] for i in range(32))
    else:need(mode=="split");layout=bytes(masks)
    return join([h,layout,bytes(values)])
def reverse(raw,mode):
    h,layout,values=split(raw,3);need(len(h)==16 and h[:8]==b"TREE3301")
    f=io.BytesIO(values);g=io.BytesIO(layout);out=io.BytesIO();out.write(h);mass=0
    if mode=="transpose":
        need(len(layout)==65536*32);m=bytearray(len(layout))
        for i in range(32):m[i::32]=layout[i*65536:(i+1)*65536]
        g=io.BytesIO(m)
    for _ in range(65536):
        if mode=="gaps":
            n=get(g);need(n<=256);mask=bytearray(32);prev=-1
            for _ in range(n):
                i=prev+1+get(g);need(i<256);mask[i//8]|=1<<(i%8);prev=i
        else:need(mode in ("split","transpose"));mask=exact(g,32)
        out.write(mask)
        for _ in range(sum(x.bit_count() for x in mask)):
            a=get(f);need(a>0);mass+=a;out.write(put(a))
    need(not g.read(1) and not f.read(1) and mass==int.from_bytes(h[8:],"little"))
    return out.getvalue()
def read_tree(raw):
    f=io.BytesIO(raw);need(exact(f,8)==TREE)
    n=struct.unpack("<I",exact(f,4))[0];h=exact(f,32);m=exact(f,n);need(sha(m)==h.hex())
    meta=json.loads(m);need(len(meta["records"])==5 and all(r["mode"]=="leaves" for r in meta["records"][:2]))
    prefix=raw[:f.tell()]
    chunks=split(raw[f.tell():],7)
    for r,b in zip(meta["records"],chunks[2:]):need(sha(b)==r["sha256"])
    return prefix,chunks
def decode_pair(z,mode,kind):
    if mode=="raw":return split(z,2)
    a,b=split(expand(z),2)
    if kind=="leaves" and mode!="solid":a,b=reverse(a,mode),reverse(b,mode)
    return [xz(a),xz(b)]
def pair_options(a,b,kind):
    raw=[expand(a),expand(b)]
    opts=[("raw",join([a,b]))]
    for mode in (("solid","split","transpose","gaps") if kind=="leaves" else ("solid","bcj")):
        v=raw if mode in ("solid","bcj") else [transform(x,mode) for x in raw]
        data=join(v)
        if mode=="bcj":
            z=lzma.compress(data,format=lzma.FORMAT_XZ,filters=[{"id":lzma.FILTER_X86},{"id":lzma.FILTER_LZMA2,"preset":6}])
        else:z=xz(data)
        need(decode_pair(z,mode,kind)==[a,b]);opts.append((mode,z))
    chosen=min(opts,key=lambda x:(len(x[1]),x[0]!="raw",x[0]))
    return chosen,dict((k,len(v)) for k,v in opts)
def pack():
    r=P("root");proof=json.loads(P("accepted/RESULT.json").read_text())
    boot=(r/"bootstrap.py").read_bytes();raw=(r/"crown2.codex").read_bytes()
    need(proof["status"]=="PASS" and proof["selected"]=="candidate" and proof["selected_bytes"]==len(boot)+len(raw))
    prefix,c=read_tree(raw)
    leaf,ls=pair_options(c[2],c[3],"leaves")
    machine,ms=pair_options(c[4],c[5],"machine")
    parts=[xz(boot),prefix,c[0],c[1],leaf[1],machine[1],c[6]]
    m=dict(version=1,base_sha256=sha(raw),base_boot_sha256=sha(boot),leaf_mode=leaf[0],machine_mode=machine[0],parts=[sha(x) for x in parts])
    mb=json.dumps(m,sort_keys=True,separators=(",",":")).encode()
    out=P("candidate");out.mkdir();shutil.copyfile(__file__,out/"bootstrap.py")
    (out/"crown2.codex").write_bytes(MAGIC+struct.pack("<I",len(mb))+bytes.fromhex(sha(mb))+mb+join(parts))
    size=sum(p.stat().st_size for p in out.iterdir());baseline=len(boot)+len(raw)
    selected="candidate" if size<baseline else "base"
    shutil.copytree(out if selected=="candidate" else r,"winner")
    result=dict(status="FROZEN",scope="CIPC33_EXACT_ROOT_LAYOUT",baseline_bytes=baseline,candidate_bytes=size,selected=selected,selected_bytes=min(size,baseline),bytes_saved=max(0,baseline-size),leaf_candidates=ls,machine_candidates=ms,leaf_mode=leaf[0],machine_mode=machine[0],base_sha256=sha(raw),base_boot_sha256=sha(boot))
    P("metrics").mkdir();P("metrics/RESULT.json").write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
    print("LAYOUT_FREEZE|"+json.dumps(result,sort_keys=True),flush=True)
def unwrap(src,out,only):
    f=io.BytesIO(src.read_bytes());need(exact(f,8)==MAGIC)
    n=struct.unpack("<I",exact(f,4))[0];need(n<=1<<20);h=exact(f,32);mb=exact(f,n);need(sha(mb)==h.hex())
    m=json.loads(mb);need(m["version"]==1)
    p=split(f.read(),7);need([sha(x) for x in p]==m["parts"])
    boot=expand(p[0]);need(sha(boot)==m["base_boot_sha256"])
    leaf=decode_pair(p[4],m["leaf_mode"],"leaves")
    machine=decode_pair(p[5],m["machine_mode"],"machine")
    raw=p[1]+join([p[2],p[3]]+leaf+machine+[p[6]])
    need(sha(raw)==m["base_sha256"])
    if only:
        out.mkdir();(out/"bootstrap.py").write_bytes(boot);(out/"crown2.codex").write_bytes(raw)
    else:
        with tempfile.TemporaryDirectory(prefix="crown-layout-") as d:
            w=P(d);(w/"bootstrap.py").write_bytes(boot);(w/"crown2.codex").write_bytes(raw)
            subprocess.run([sys.executable,"-I","-B",str(w/"bootstrap.py"),str(w/"crown2.codex"),str(out.resolve())],check=True)
    print("LAYOUT_RESTORE|exact_predecessor=1|status=PASS",flush=True)
if __name__=="__main__":
    if sys.argv[1:]==["--pack"]:pack()
    else:
        need(len(sys.argv) in (3,4));unwrap(P(sys.argv[1]),P(sys.argv[2]),len(sys.argv)==4 and sys.argv[3]=="--unwrap-only")
