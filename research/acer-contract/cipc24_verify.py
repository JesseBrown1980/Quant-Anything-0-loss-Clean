#!/usr/bin/env python3
"""Independent plan math, full paid wire decoder and direct state reference."""
import pathlib,hashlib,struct,json
P=1299079
root=pathlib.Path("plans");out=pathlib.Path("paid-result")
def sha(b):return hashlib.sha256(b).hexdigest()
def wordhash(x):return sha(struct.pack("<"+"Q"*len(x),*x))
def unpack(b,n):
    assert len(b)==(21*n+7)//8
    a=int.from_bytes(b,"little")
    x=[(a>>(21*i))&((1<<21)-1) for i in range(n)]
    assert a>>(21*n)==0 and all(v<P for v in x)
    return x
def mul(a,b):
    x,y,z,w=a;A,B,C,D=b
    return ((x*A+y*C)%P,(x*B+y*D)%P,(z*A+w*C)%P,(z*B+w*D)%P)
def power(a,t):
    r=(1,0,0,1)
    while t:
        if t&1:r=mul(r,a)
        a=mul(a,a);t//=2
    return r
def signed(b,pos):
    v=0;shift=0
    while True:
        c=b[pos];pos+=1;v|=(c&127)<<shift;shift+=7
        assert shift<=133
        if c<128:
            assert shift==7 or c!=0
            return (v//2 if v%2==0 else -(v//2)-1),pos
def decode(b,n):
    assert b[:8] in (b"BROW23V1",b"PACK23V1") and struct.unpack_from("<I",b,8)[0]==n
    pos=12;result=[]
    for _ in range(n//27):
        k=struct.unpack_from("<H",b,pos)[0];pos+=2
        c=b[pos:pos+k];pos+=k;assert c[0]==1
        if b[:8]==b"PACK23V1":
            assert len(c)==136;x=unpack(c[1:72],27)
        else:
            at=1;x=[0]*27
            for i in range(9):
                center,at=signed(c,at);a,at=signed(c,at);d,at=signed(c,at)
                r=c[at];at+=1;assert r<3
                x[i],x[i+9],x[i+18]=center+a,center+d,center+r-a-d
            assert at+64==len(c)
        assert all(0<=v<P for v in x) and wordhash(x).encode()==c[-64:]
        result.extend(x)
    assert pos==len(b) and len(result)==n
    return result
def phase(x,r):return [x[i-i%3+(i%3+3-r)%3] for i in range(len(x))]
def direct(n,seed,t):
    f=[(13*i+7)%P for i in range(n)]
    x=[(7*i*i+3*i+1+seed*(i+17))%P for i in range(n)]
    a=x[:];u=x[:];v=[(19*i+4+seed)%P for i in x]
    for _ in range(t):
        a=[(a[i]+a[i-1]-a[i-2]+f[i])%P for i in range(n)]
        b=[(v[i]+7*u[i]*u[i-1])%P for i in range(n)]
        bn=[(b[i]+u[i-1])%P for i in range(n)]
        an=[(u[i]+bn[i-1])%P for i in range(n)]
        v=[(bn[i]-7*an[i]*an[i-1])%P for i in range(n)];u=an
    return [z for r in range(3) for f in (a,u,v) for z in phase(f,r)]
def rows(path,prefix):
    return [dict(x.split("=",1) for x in s.split("|")[1:]) for s in path.read_text().splitlines() if s.startswith(prefix+"|")]

import sys
def phases(x,n,r):return [v for j in range(3) for v in phase(x[j*n:(j+1)*n],r)]
def pack(x):
    assert all(0<=v<P for v in x)
    z=sum(v<<(21*i) for i,v in enumerate(x))
    return z.to_bytes((21*len(x)+7)//8,"little")
def wire(x):
    b=bytearray(b"PACK23V1"+struct.pack("<I",len(x)))
    for i in range(0,len(x),27):
        c=x[i:i+27];v=b"\x01"+pack(c)+wordhash(c).encode()
        b.extend(struct.pack("<H",len(v)));b.extend(v)
    return bytes(b)
out=pathlib.Path("phase-result")
if sys.argv[1]=="prepare":
    src=pathlib.Path("accepted-paid");receipt=pathlib.Path("accepted-play/PAID-PLAY.json")
    cert=json.loads(receipt.read_text());assert cert["status"]=="PASS" and cert["exact_states"]==12
    rows=[]
    for r in cert["rows"]:
        n,seed=int(r["sites"]),int(r["seed"]);stem=f"{n}-{seed}"
        b=(src/f"{stem}.wire").read_bytes();x=decode(b,9*n)
        assert r["selected"]=="packed" and int(r["selected_bytes"])==len(b) and wordhash(x)==r["state_sha256"]
        rows.append({"n":n,"seed":seed,"source_bytes":len(b),"state_sha256":wordhash(x),"source_sha256":sha(b)})
    assert len(rows)==12 and len({(r["n"],r["seed"]) for r in rows})==12
    (out/"EXPECT.json").write_text(json.dumps({"source_receipt_sha256":sha(receipt.read_bytes()),"rows":rows},sort_keys=True,indent=2)+"\n")
else:
    e=json.loads((out/"EXPECT.json").read_text());rows=[]
    for r in e["rows"]:
        n,seed=r["n"],r["seed"];b=(out/f"{n}-{seed}.omega").read_bytes()
        assert b[:8]==b"OMEG2401" and struct.unpack_from("<I",b,8)[0]==n
        k=b[12];assert k<3
        c=decode(b[141:],3*n)
        x=[v for j in range(3) for v in phases(c,n,(j-k)%3)]
        assert (c,k)==min((phases(x[:3*n],n,j),j) for j in range(3))
        assert wordhash(x)==r["state_sha256"]==b[13:77].decode()
        original=wire(x)
        assert len(original)==r["source_bytes"] and sha(original)==r["source_sha256"]==b[77:141].decode()
        rows.append(dict(r,canonical_bytes=len(b),bundle_sha256=sha(b)))
    assert len(rows)==12
    result={"status":"PASS","scope":"THREE_RELATED_PHASES_NOT_INDEPENDENT_STATES","exact_original_wires":12,"source_bytes":sum(r["source_bytes"] for r in rows),"canonical_bytes":sum(r["canonical_bytes"] for r in rows),"source_receipt_sha256":e["source_receipt_sha256"],"rows":rows}
    pathlib.Path("PHASE-PLAY.json").write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
    print("PHASE_PLAY|"+json.dumps({k:v for k,v in result.items() if k!="rows"},sort_keys=True))
