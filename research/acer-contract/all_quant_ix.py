#!/usr/bin/env python3
"""Compare original Quant8 views and authenticated frozen neural rankers.
Ranking is experimental; every retained definition pays its exact byte cost.
All neural/quant ranking state is encoder-only, not required for playback.
"""
import hashlib,json,pathlib,struct,subprocess,sys
from g3_nine_exposures import bank_for,sha,emit
from four_plane_ix_exposures import fingerprint

W=pathlib.Path("work")
N=1024
def prime(n):return n>=2 and all(n%d for d in range(2,n) if d*d<=n)
PP=[0]*N
for p in range(2,N):
    if prime(p):
        v,k=p,1
        while v<N:
            PP[v]=1 if k==1 else k+1 if k<=3 else 5
            v*=p;k+=1

def q8(data):
    p=[0]*N
    for i,x in enumerate(data):
        h=(i*2654435761)&0xffffffff
        p[h&1023]+= -x if h&0x80000000 else x
    m=max(map(abs,p));d=max(1,m)
    q=[(254*x+d)//(2*d) for x in p]
    signs=bytearray(128)
    z=[];t=[];c=[];hist=[0]*256
    for j,x in enumerate(p):
        if x<0:signs[j//8]|=1<<(j%8)
        a=abs(x);k=0
        if not a:k=15
        else:
            while k<15 and a<<(k+1)<=m:k+=1
        z.append(k);t.append(1 if 100*x>33*d else -1 if 100*x< -33*d else 0)
        c.append(3 if 2*x>d else 2 if x>0 else 1 if 2*x> -d else 0)
        hist[q[j]+128]+=1
    vm=sum(PP[j] for j,x in enumerate(q) if x)
    return q,bytes(signs),z,t,c,hist,vm,m

def pack(q,all_views):
    a,b,c,d,e,f,g,h=q
    raw=bytes(x&255 for x in a)+b+bytes(c)
    if all_views:raw+=bytes(x&255 for x in d)+bytes(e)
    raw+=struct.pack("<256I",*f)
    if all_views:raw+=struct.pack("<IQ",g,h)
    return raw

def distance(a,b):
    return sum(sum(abs(x-y) for x,y in zip(a[j],b[j])) for j in (0,2,3,4,5))+sum((x^y).bit_count() for x,y in zip(a[1],b[1]))+abs(a[6]-b[6])+abs(a[7].bit_length()-b[7].bit_length())

def main():
    train=pathlib.Path(sys.argv[1]).read_bytes()
    held=[pathlib.Path(p).read_bytes() for p in sys.argv[2:]]
    assert len(train)==1000000 and len(held)==3 and all(len(b)==1000000 for b in held)
    assert len({sha(b) for b in [train]+held})==4
    original=(W/"IX.bin").read_bytes();assert len(original)==4140
    assert original[:8]==b"ACERIX01" and struct.unpack_from("<HH",original,40)==(512,512)
    header=original[:40]
    pool=list(struct.iter_unpack("<HH",original[44:2092]))
    assert len(set(pool))==512 and all(max(p)<1024 for p in pool)
    glyph=(W/"FROZEN-MERGES.bin").read_bytes();assert glyph[:8]==b"ACERGM01" and len(glyph)==3080
    exp=[bytes([i]) for i in range(256)]
    for a,b in struct.iter_unpack("<HH",glyph[8:]):
        assert max(a,b)<len(exp);exp.append(exp[a]+exp[b])
    empty=bank_for(header,[]);assert empty==(W/"IX-CONTROL.bin").read_bytes()

    request="".join(exp[a].hex()+" "+exp[b].hex()+"\n" for a,b in pool)
    rows=subprocess.run(["./quant8-ix-rank"],input=request,text=True,capture_output=True,check=True).stdout.splitlines()
    assert len(rows)==512
    qdist=[]
    tuple_hashes=[]
    for (a,b),row in zip(pool,rows):
        d,t,h,n=row.split()
        qa,qb,qab=q8(exp[a]),q8(exp[b]),q8(exp[a]+exp[b])
        assert int(d)==distance(qa,qb)
        assert int(n)==len(pack(qab,False))==3200
        assert t==sha(pack(qab,False)) and h==sha(pack(qab,True))
        qdist.append(-int(d));tuple_hashes.append(t)
    print("QUANT8_IX|pairs=512|independent_reference=EXACT|tuple_bytes=3200|all_eight_views=1|unique_tuples="+str(len(set(tuple_hashes))),flush=True)

    recovered=json.loads((W/"L012-SCORES.json").read_text())
    assert [tuple(p) for p in recovered["pairs"]]==pool
    names=recovered["report"]["checkpoints"]
    scores=recovered["scores"];assert len(scores)==512 and len(names)==7
    model_features="".join(sha(exp[a])+" "+sha(exp[b])+"\n" for a,b in pool)
    cmd=["./l4-ix-rank",str(W/"weights/gslgnn_w9_3_seq47.pt.q16"),str(W/"weights/gslgnn_w9_3_seq47_v2.pt.q16")]
    out=subprocess.run(cmd,input=model_features,text=True,capture_output=True,check=True).stdout.splitlines()
    l4=[list(map(int,row.split())) for row in out];assert len(l4)==512 and all(len(r)==2 for r in l4)
    families={}
    seen=set()
    exclusions={}
    for j,name in enumerate(names+["l4_v1","l4_v2"]):
        s=tuple(r[j] for r in scores) if j<7 else tuple(r[j-7] for r in l4)
        if len(set(s))==1:exclusions[name]="CONSTANT";continue
        if s in seen:exclusions[name]="IDENTICAL_SCORE_VECTOR";continue
        seen.add(s)
        family="baseline" if name.startswith("baseline") else "contrastive" if name.startswith("contrastive") else "prototype" if name.startswith("prototype") else "l4"
        families.setdefault(family,[]).append(s)
    assert families
    def rank(ids,vals):return sorted(ids,key=lambda i:(-vals[i],i))
    def fuse(ids,orders):
        sums={i:0 for i in ids}
        for order in orders:
            assert set(order)==set(ids)
            for j,i in enumerate(order):sums[i]+=j
        return sorted(ids,key=lambda i:(sums[i],i))

    def measure(bank,data):
        f=W/"all-candidate.bin";f.write_bytes(bank)
        cmd=[str(W/"ix"),"encode",str(W/"FROZEN-MERGES.bin"),str(f)]
        e=subprocess.run(cmd,input=data,capture_output=True,check=True)
        d=subprocess.run([cmd[0],"decode",*cmd[2:]],input=e.stdout,capture_output=True,check=True)
        assert d.stdout==data
        assert e.stderr.replace(b"phase=encode",b"phase=decode")==d.stderr
        return len(e.stdout)+len(bank)

    base=measure(empty,train);hb=[measure(empty,b) for b in held]
    seed=fingerprint([1]*8)
    report={}
    arms=["frequency","sha_control","length","g3","quant8","neural","hybrid"]
    for arm in arms:
        accepted=[];tried=set();cost=base;trajectory=[]
        for exposure in range(1,10):
            ids=[i for i in range(512) if i not in tried]
            vectors=[[i+1,pool[i][0],pool[i][1],0,4,1,0,exposure] for i in ids]
            query="".join(" ".join(map(str,v))+" "+fingerprint(v)+" "+seed+"\n" for v in vectors)
            raw=subprocess.run(["./four-plane-grid"],input=query,text=True,capture_output=True,check=True).stdout.splitlines()
            assert len(raw)==len(ids)
            sig={i:tuple(map(int,row.split()[:3])) for i,row in zip(ids,raw)}
            g3={i:sig[i][2] for i in ids}
            four={i:sum(sig[i][:2])+min(10000,sig[i][2]) for i in ids}
            neural=fuse(ids,[fuse(ids,[rank(ids,v) for v in group]) for group in families.values()])
            if arm=="frequency":order=ids
            elif arm=="sha_control":order=sorted(ids,key=lambda i:(sha(b"IX-control-v1"+struct.pack("<HH",*pool[i])),i))
            elif arm=="length":order=sorted(ids,key=lambda i:(-sum(len(exp[x]) for x in pool[i]),i))
            elif arm=="g3":order=rank(ids,g3)
            elif arm=="quant8":order=rank(ids,qdist)
            elif arm=="neural":order=neural
            else:order=fuse(ids,[rank(ids,qdist),rank(ids,four),neural])
            good=[]
            for i in order[:4]:
                tried.add(i)
                nc=measure(bank_for(header,[pool[j] for j in accepted+[i]]),train)
                if nc<cost:good.append((nc,i))
                emit("ALL_QUANT_TRIAL",{"arm":arm,"exposure":exposure,"candidate":i,"gain":cost-nc,"exact":True})
            if good:cost,i=min(good);accepted.append(i)
            trajectory.append({"exposure":exposure,"gain":base-cost,"accepted":len(accepted)})
        frozen=bank_for(header,[pool[j] for j in accepted])
        (W/("ALL-"+arm+".bin")).write_bytes(frozen)
        assert measure(frozen,train)==cost
        hc=[measure(frozen,b) for b in held]
        report[arm]={"accepted":accepted,"bank_bytes":len(frozen),"bank_sha256":sha(frozen),"train_gain":base-cost,"heldout_gains":[a-b for a,b in zip(hb,hc)],"heldout_exact":3,"trials":len(tried),"trajectory":trajectory}
    result={"scope":"QUANT8_AND_FROZEN_NEURAL_RANKING_NOT_FULL_28_QUANT_COMPOSITION","arms":report,"training_sha256":sha(train),"heldout_sha256":[sha(b) for b in held],"families":{k:len(v) for k,v in families.items()},"excluded_scores":exclusions,"quant8_tuple_bytes":3200,"decoder_model_required":0,"decoder_seed_bytes":0,"source_runtime_parity":"NOT_RUN"}
    (W/"ALL-QUANT.json").write_text(json.dumps(result,sort_keys=True)+"\n")
    emit("ALL_QUANT_FINAL",result)
if __name__=="__main__":main()
