#!/usr/bin/env python3
"""Independent integer reconstruction of all three probability keys and joint counts."""
import functools,hashlib,json,lzma,pathlib,struct
P=pathlib.Path
def sha(p):
    with P(p).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def dyadic(n,e):
    k=max(0,n.bit_length()-53)
    if k:
        q,r=divmod(n,1<<k)
        h=1<<(k-1)
        n=q+int(r>h or (r==h and q&1));e+=k
    return n,e
def divround(a,b):
    d=a.bit_length()-b.bit_length()
    if d>=0:
        if a<b<<d:d-=1
    elif a<<(-d)<b:d-=1
    k=52-d
    if k>=0:num,den=a<<k,b
    else:num,den=a,b<<(-k)
    q,r=divmod(num,den)
    return q+int(2*r>den or (2*r==den and q&1)),-k
@functools.lru_cache(maxsize=131072)
def probability(a,b):
    if a==b==0:return 2048
    m=7205759403792794
    x,e=dyadic((b<<54)+m,-54)
    y,f=dyadic(((a+b)<<53)+m,-53)
    q,g=divround(x,y)
    e=e-f+g+12
    v=q<<e if e>=0 else (q+(1<<(-e-1)))>>(-e)
    return max(1,min(4095,v))
roots=[P("pop-W"),P("pop-A"),P("pop-WA")]
receipts=[json.loads((p/"POPULATION.json").read_text()) for p in roots]
expected=[10000000000,5056270056,15056270056]
assert [r["arm"] for r in receipts]==["W","A","WA"]
assert [r["source_bytes"] for r in receipts]==expected
assert all(r["status"]=="PASS" for r in receipts)
assert receipts[2]["parent_receipts"]=={k:sha(p/"POPULATION.json") for k,p in zip(("W","A"),roots)}
cf=[lzma.open(p/"counts.xz","rb") for p in roots];kf=[lzma.open(p/"key.xz","rb") for p in roots]
ch=[hashlib.sha256() for _ in roots];kh=[hashlib.sha256() for _ in roots]
mass=[0,0,0];nodes=0;shared=0;used=[0,0,0]
try:
    for i,f in enumerate(cf):
        h=f.read(16);assert h==b"CNT27001"+struct.pack("<Q",expected[i]);ch[i].update(h)
    while True:
        chunks=[f.read(16*65536) for f in cf]
        if not chunks[0]:
            assert all(not b for b in chunks);break
        assert len(set(map(len,chunks)))==1 and len(chunks[0])%16==0
        for h,b in zip(ch,chunks):h.update(b)
        n=len(chunks[0])//16
        keys=[f.read(2*n) for f in kf]
        assert all(len(b)==2*n for b in keys)
        for h,b in zip(kh,keys):h.update(b)
        pairs=[struct.iter_unpack("<QQ",b) for b in chunks]
        probs=[struct.iter_unpack("<H",b) for b in keys]
        for w,a,j,wp,ap,jp in zip(*pairs,*probs):
            assert j==(w[0]+a[0],w[1]+a[1])
            for i,(v,p) in enumerate(zip((w,a,j),(wp,ap,jp))):
                assert probability(*v)==p[0]
                mass[i]+=sum(v);used[i]+=int(any(v))
            shared+=int(any(w) and any(a));nodes+=1
        if nodes%(1<<20)==0:print("FULL_VERIFY|nodes="+str(nodes),flush=True)
    assert nodes==1<<24 and mass==[8*n for n in expected]
    assert all(not f.read(1) for f in kf)
    for i,r in enumerate(receipts):
        assert ch[i].hexdigest()==r["counts_sha256"] and kh[i].hexdigest()==r["key_sha256"]
finally:
    for f in cf+kf:f.close()
result={"status":"PASS","scope":"EXACT_FULL_POPULATION_SUFFICIENT_STATISTICS_NOT_CROWN_ADAPTIVE_STATE","source_bytes":expected,"nodes_per_population":nodes,"independently_verified_key_entries":3*nodes,"bit_observation_mass":mass,"occupied_nodes":used,"shared_occupied_nodes":shared,"populations":receipts,"joint_retrained_raw_bytes":0}
P("FULL-POPULATION-PLAY.json").write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
print("FULL_POPULATION_PLAY|"+json.dumps({k:v for k,v in result.items() if k!="populations"},sort_keys=True),flush=True)
