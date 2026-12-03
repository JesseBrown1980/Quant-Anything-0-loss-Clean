#!/usr/bin/env python3
"""Independent boundary-direction oracle for Q10/Q11/Q12.
All arithmetic is integer; no execution of the original Node module.
"""
import hashlib,json,math,pathlib,random,struct,subprocess
W=pathlib.Path("work")
S=10**30
PI=3141592653589793238462643383280

def trunc(a,b):return (-1 if a<0 else 1)*(abs(a)//b)
def rounded(a,b):
    q,r=divmod(a,b)
    return q+(2*r>=b)
def direction(a):
    # Direct Taylor sin/cos, independent of Rust atan approximation.
    if a>PI:a-=2*PI
    x2=a*a
    sn=st=a;cs=ct=S
    for n in range(1,48):
        st=trunc(-st*x2,S*S*(2*n)*(2*n+1));sn+=st
        ct=trunc(-ct*x2,S*S*(2*n-1)*(2*n));cs+=ct
    return cs,sn

FULL=[direction(PI*(2*k+1)//255) for k in range(255)]
HALF=[direction(PI*(2*k+1)//510) for k in range(255)]
def side(x,y):return 0 if y>0 or (y==0 and x>=0) else 1
def after(x,y,b):
    u,v=b
    a,c=side(x,y),side(u,v)
    return a>c if a!=c else u*y-v*x>=0

def angular(x,y,half=False):
    if y==0:return (255 if half else 128) if x<0 else 0
    if x==0:return 128 if half else 64 if y>0 else 191
    table=HALF if half else FULL
    lo,hi=0,len(table)
    while lo<hi:
        k=(lo+hi)//2
        if after(x,y,table[k]):lo=k+1
        else:hi=k
    return lo

def rad(r,m):
    if m==0:return 0
    q=math.isqrt(255*255*r//m)
    return q+(q<255 and 4*255*255*r>=(2*q+1)**2*m)
def reference(v):
    a,b=min(v),max(v)
    t=bytes(rounded(255*(x-a),b-a) if b!=a else 0 for x in v)
    pairs=list(zip(v[::2],(v+[0])[1::2]))
    triples=[tuple((v[i:i+3]+[0,0])[:3]) for i in range(0,len(v),3)]
    pr=[x*x+y*y for x,y in pairs]
    tr=[x*x+y*y+z*z for x,y,z in triples]
    pm,qm=max(pr),max(tr)
    p=bytes(c for (x,y),r in zip(pairs,pr) for c in (rad(r,pm),angular(x,y)))
    q=bytes(c for (x,y,z),r in zip(triples,tr) for c in (rad(r,qm),angular(z*10**18,math.isqrt((x*x+y*y)*10**36),True),angular(x,y)))
    return t,p,q,a,b,pm,qm

def main():
    glyph=(W/"FROZEN-MERGES.bin").read_bytes()
    assert glyph[:8]==b"ACERGM01" and len(glyph)==3080
    ex=[bytes([i]) for i in range(256)]
    for a,b in struct.iter_unpack("<HH",glyph[8:]):
        assert max(a,b)<len(ex);ex.append(ex[a]+ex[b])
    bank=(W/"IX.bin").read_bytes()
    assert bank[:8]==b"ACERIX01" and len(bank)==4140
    pairs=list(struct.iter_unpack("<HH",bank[44:2092]))
    assert len(set(pairs))==512 and all(max(p)<1024 for p in pairs)
    glyph_cases=[[x-128 for x in ex[a]+ex[b]] for a,b in pairs]
    rng=random.Random(1046)
    axis=[-32767,-255,-1,0,1,255,32767]
    cases=[[x,y,z] for x in axis for y in axis for z in axis]
    cases += [[x] for x in axis]+[[0]*n for n in (1,2,3,27,81,256)]
    cases += [[rng.randint(-32767,32767) for _ in range(rng.randrange(1,82))] for _ in range(500)]
    cases += glyph_cases
    data="".join(" ".join(map(str,v))+"\n" for v in cases)
    def run():return subprocess.run(["./hyper-q10-q12"],input=data,text=True,capture_output=True,check=True).stdout
    raw=run();assert raw==run()
    rows=raw.splitlines();assert len(rows)==len(cases)
    exact_turbo=0
    records=[]
    for i,(v,line) in enumerate(zip(cases,rows)):
        t,p,q,a,b,pm,qm=line.split()
        got=(bytes.fromhex(t),bytes.fromhex(p),bytes.fromhex(q),int(a),int(b),int(pm),int(qm))
        expected=reference(v)
        assert got==expected,(i,v,got,expected)
        assert len(got[0])==len(v) and len(got[1])==2*((len(v)+1)//2) and len(got[2])==3*((len(v)+2)//3)
        if max(v)-min(v)<=255:
            restored=[min(v)+rounded(c*(max(v)-min(v)),255) for c in got[0]]
            assert restored==v
            exact_turbo+=1
        if i>=len(cases)-512:
            records.append({"pair":pairs[i-(len(cases)-512)],"turbo":t,"polar":p,"triple":q,
                "min":int(a),"max":int(b),"polar_radius_squared":int(pm),"triple_radius_squared":int(qm)})
    # Explicit non-injective Turbo example, with identical min/max.
    assert reference([0,1,65534])[0]==reference([0,2,65534])[0]
    # Same angular/radial code with different numeric inputs can occur even
    # with equal max squared radius. Keep these views as observations.
    result={"scope":"BOUNDED_DEFAULT_8BIT_INTEGER_Q10_Q12","cases":len(cases),
      "quant_comparisons":3*len(cases),"glyph_pairs":len(records),
      "turbo_exact_range_le_255":exact_turbo,"turbo_wide_range_collision":True,
      "angular_reference":"INDEPENDENT_FIXED_POINT_SIN_COS_BOUNDARIES",
      "original_js_float_parity":"NOT_RUN","polar_triple_exact_inverse":"NOT_CLAIMED","compression_gain":"NOT_MEASURED"}
    (W/"HYPER-Q10-Q12.json").write_text(json.dumps({"result":result,"glyph_observations":records},sort_keys=True)+"\n")
    print("HYPER_Q10_Q12|"+json.dumps(result,sort_keys=True),flush=True)
if __name__=="__main__":main()
