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

out=pathlib.Path("recipe-result")
def original_plan(n,t):
    f=[(13*i+7)%P for i in range(n)]
    ctx=f"CIPC23|CIPC22:4cee28c883017516706041f6f7576f3af0f4d47d|p={P}|n={n}|steps={t}|force={wordhash(f)}"
    w=pow(3,(P-1)//n,P);fields=[]
    for j in range(n):
        z=pow(w,j,P)
        fz=(13*n*(n-1)//2+7*n)%P if j==0 else (-13*n*pow((1-z)%P,P-2,P))%P
        a=power(((1+z-z*z)%P,fz,0,1),t)
        m=power(((1+z*z)%P,z,z,1),t)
        fields.extend(a[:2]+m)
    b=b"NTTPL023"+struct.pack("<IQ",n,t)+sha(ctx.encode()).encode()+pack(fields)
    return b+sha(b).encode()
def recover(b,n):
    assert b[:8]==b"GLOBAL25" and struct.unpack_from("<I",b,8)[0]==n and b[-32:]==bytes.fromhex(sha(b[:-32]))
    k=b[12];assert k<3
    c=unpack(b[77:-32],3*n)
    x=[v for r in range(3) for v in phases(c,n,(r-k)%3)]
    assert (c,k)==min((phases(x[:3*n],n,j),j) for j in range(3))
    assert wordhash(x)==b[13:45].hex() and sha(wire(x))==b[45:77].hex()
    return b"OMEG2401"+struct.pack("<I",n)+bytes([k])+b[13:45].hex().encode()+b[45:77].hex().encode()+wire(c)
if sys.argv[1]=="prepare":
    p=pathlib.Path("accepted-plans");s=pathlib.Path("accepted-states")
    a=json.loads(pathlib.Path("accepted-play/PHASE-PLAY.json").read_text())
    assert a["status"]=="PASS" and a["exact_original_wires"]==12
    rows=[]
    for r in a["rows"]:
        b=(s/f'{r["n"]}-{r["seed"]}.omega').read_bytes()
        assert sha(b)==r["bundle_sha256"] and len(b)==r["canonical_bytes"]
        rows.append(r)
    plans=[{"n":n,"sha256":sha((p/f"{n}.plan").read_bytes()),"bytes":(p/f"{n}.plan").stat().st_size} for n in (27,81,243,6561)]
    (out/"EXPECT.json").write_text(json.dumps({"plans":plans,"states":rows,"phase_receipt_sha256":sha(pathlib.Path("accepted-play/PHASE-PLAY.json").read_bytes())},sort_keys=True,indent=2)+"\n")
else:
    e=json.loads((out/"EXPECT.json").read_text());pc=0;sc=0;negative=0
    for row in e["plans"]:
        n=row["n"];t=243 if n==6561 else 6561;b=(out/f"{n}.recipe").read_bytes()
        assert len(b)==132 and b[:8]==b"RECIPE25" and struct.unpack_from("<IQ",b,8)==(n,t)
        assert b[20:52].hex()=="8eef350daeda8d092977fbc5ee50a5944177953e000000000000000000000000"
        assert struct.unpack_from("<QQ",b,52)==(13,7) and b[-32:]==bytes.fromhex(sha(b[:-32]))
        p=original_plan(n,t)
        assert sha(p)==row["sha256"]==b[68:100].hex() and len(p)==row["bytes"]
        pc+=len(b)
    for row in e["states"]:
        n=row["n"];b=(out/f'{n}-{row["seed"]}.global').read_bytes();c=recover(b,n)
        assert sha(c)==row["bundle_sha256"] and len(c)==row["canonical_bytes"]
        sc+=len(b)
        try:recover(b[:-1],n)
        except (AssertionError,IndexError,ValueError,struct.error):negative+=1
        else:raise AssertionError("truncated state accepted")
    assert len(e["plans"])==4 and len(e["states"])==12
    r={"status":"PASS","scope":"FIXED_FORMULA_REGENERATION_AND_WHOLE_STATE_AUTH","exact_plans":4,"exact_states":12,"old_plan_bytes":sum(x["bytes"] for x in e["plans"]),"recipe_bytes":pc,"old_state_bytes":sum(x["canonical_bytes"] for x in e["states"]),"global_bytes":sc,"negative_rejections":negative}
    pathlib.Path("RECIPE-PLAY.json").write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
    print("RECIPE_PLAY|"+json.dumps(r,sort_keys=True))
