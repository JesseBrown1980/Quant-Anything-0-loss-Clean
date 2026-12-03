#!/usr/bin/env python3
"""Independent integer oracle for L0/L1/L2, plus real IX glyph-pair scores."""
import hashlib,json,pathlib,struct,subprocess
W=pathlib.Path("work")
S=65536
def sha(b):return hashlib.sha256(b).hexdigest()
def tz(a,b):return (abs(a)//b)*(-1 if a<0 else 1)
def relu(x):return [max(0,v) for v in x]
def mix(a,b):return [tz(46341*x,S)+tz(32768*y,S) for x,y in zip(a,b)]
def reference(path,features):
    b=path.read_bytes()
    assert b[:8]==b"Q16L0121"
    v=iter(x[0] for x in struct.iter_unpack("<i",b[9:]))
    def layer(n,m):
        w=[[next(v) for _ in range(m)] for _ in range(n)]
        bias=[next(v) for _ in range(n)]
        return lambda x:[tz(sum(a*c for a,c in zip(row,x)),S)+z for row,z in zip(w,bias)]
    c1,c2=layer(64,6),layer(64,64)
    f1=layer(64,128)
    a,c=features[:6],features[6:]
    h0,h1=relu(c1(a)),relu(c1(mix(a,c)))
    h=relu(f1(c2(h0)+c2(mix(h0,h1))))
    if b[8]==0: score=layer(1,64)(h)[0]
    elif b[8]==1:
        emb=layer(64,64)(h)
        d=[sum((next(v)-x)**2 for x in emb) for _ in range(6)]
        score=min(d[:3])-min(d[3:])
    else:
        assert b[8]==2
        a=layer(32,64);c=layer(2,32)
        z=c(relu(a(h)));score=z[1]-z[0]
    assert next(v,None) is None
    return score

def main():
    files=sorted(p for p in (W/"weights").glob("*.q16") if not p.name.startswith("gslgnn"))
    assert len(files)==7
    glyph=(W/"FROZEN-MERGES.bin").read_bytes()
    assert glyph[:8]==b"ACERGM01" and len(glyph)==3080
    exp=[bytes([i]) for i in range(256)]
    for a,b in struct.iter_unpack("<HH",glyph[8:]):
        assert max(a,b)<len(exp)
        exp.append(exp[a]+exp[b])
    original=(W/"IX.bin").read_bytes()
    assert original[:8]==b"ACERIX01" and len(original)==4140
    pool=list(struct.iter_unpack("<HH",original[44:2092]))
    assert len(set(pool))==512
    features=[[x*S//255 for g in (exp[a],exp[b]) for x in hashlib.sha256(g).digest()[:6]] for a,b in pool]
    samples=[[0]*12,[S]*12]+[[S if j==i else 0 for j in range(12)] for i in range(12)]
    samples+=features[:32]
    cmd=["./l012-rank",*map(str,files)]
    def execute(xs):
        data="".join(" ".join(map(str,row))+"\n" for row in xs)
        raw=subprocess.run(cmd,input=data,text=True,capture_output=True,check=True).stdout
        assert raw==subprocess.run(cmd,input=data,text=True,capture_output=True,check=True).stdout
        return [list(map(int,line.split())) for line in raw.splitlines()]
    rows=execute(samples)
    assert len(rows)==len(samples)
    for x,y in zip(samples,rows):
        assert y==[reference(p,x) for p in files],(x,y)
    scores=execute(features)
    assert len(scores)==512 and all(len(s)==7 for s in scores)
    # The two checkpoint aliases must remain exactly identical in inference.
    for i,p in enumerate(files):
        for j,q in enumerate(files[:i]):
            if sha(p.read_bytes())==sha(q.read_bytes()):
                assert all(r[i]==r[j] for r in scores)
    report={"scope":"SOURCE_DERIVED_TWO_NODE_Q16_INFERENCE","checkpoints":[p.name for p in files],
            "reference_comparisons":len(samples)*len(files),"glyph_pair_scores":len(scores)*len(files),
            "distinct_scores":[len({r[j] for r in scores}) for j in range(len(files))],
            "bank_bytes":[p.stat().st_size for p in files],
            "original_float_parity":"NOT_RUN","compression_gain":"NOT_MEASURED","training":"NOT_RUN"}
    (W/"L012-SCORES.json").write_text(json.dumps({"report":report,"scores":scores,"pairs":pool},sort_keys=True)+"\n")
    print("L012_FINAL|"+json.dumps(report,sort_keys=True),flush=True)
if __name__=="__main__":main()
