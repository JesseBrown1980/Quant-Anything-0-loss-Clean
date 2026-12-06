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
fr=rows(root/"FREEZE.log","PLAN_FREEZE");pr=rows(out/"PLAY.log","PAID_REPLAY")
assert len(fr)==4 and len(pr)==12
totals={"baseline_plan_bytes":0,"compact_plan_bytes":0,"brown_bytes":0,"packed_bytes":0,"selected_bytes":0}
for n in (27,81,243,6561):
    t=243 if n==6561 else 6561
    f=[(13*i+7)%P for i in range(n)]
    b=(root/f"{n}.plan").read_bytes()
    assert b[:8]==b"NTTPL023" and struct.unpack_from("<IQ",b,8)==(n,t)
    tag=f"CIPC23|CIPC22:4cee28c883017516706041f6f7576f3af0f4d47d|p={P}|n={n}|steps={t}|force={wordhash(f)}"
    assert b[20:84]==sha(tag.encode()).encode() and b[-64:]==sha(b[:-64]).encode()
    fields=unpack(b[84:-64],6*n)
    # Independently obtain spectral force with geometric sums of i*w^i.
    # sum i*r^i = -n/(1-r) when r!=1 and r^n=1.
    w=pow(3,(P-1)//n,P)
    for j in range(n):
        z=pow(w,j,P);fz=(13*n*(n-1)//2+7*n)%P if j==0 else (-13*n*pow((1-z)%P,P-2,P))%P
        a=power(((1+z-z*z)%P,fz,0,1),t)
        m=power(((1+z*z)%P,z,z,1),t)
        assert fields[6*j:6*j+6]==list(a[:2]+m)
    row=next(r for r in fr if int(r["sites"])==n)
    assert row["status"]=="PASS" and int(row["compact_bytes"])==len(b) and int(row["baseline_bytes"])==148+64*n
    totals["compact_plan_bytes"]+=len(b);totals["baseline_plan_bytes"]+=148+64*n
    for seed in (1,2,3):
        row=next(r for r in pr if int(r["sites"])==n and int(r["seed"])==seed)
        wire=(out/f"{n}-{seed}.wire").read_bytes();x=decode(wire,9*n)
        assert row["status"]=="PASS" and wordhash(x)==row["state_sha256"] and x==direct(n,seed,t)
        assert len(wire)==int(row["selected_bytes"])==min(int(row["brown_bytes"]),int(row["packed_bytes"]))
        assert row["selected"]==("brown" if wire[:8]==b"BROW23V1" else "packed")
        for k in ("brown_bytes","packed_bytes","selected_bytes"):totals[k]+=int(row[k])
        try:decode(wire[:-1],9*n)
        except (AssertionError,IndexError,struct.error):pass
        else:raise AssertionError("truncated wire accepted")
r={"status":"PASS","scope":"FIXED_CONTEXT_NATIVE_NTT_COMPACT_PLAN_AND_PAID_OUTPUT","exact_states":12,"independent_modal_checks":sum((27,81,243,6561)),"plan_builds":4,"reused_plans":12,"totals":totals,"rows":pr,"freeze":fr}
pathlib.Path("PAID-PLAY.json").write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
print("PAID_PLAY|"+json.dumps({k:v for k,v in r.items() if k not in ("rows","freeze")},sort_keys=True))
