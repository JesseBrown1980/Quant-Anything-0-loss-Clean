#!/usr/bin/env python3
"""Original Quant8 and neural inference on acquired compositions; four matched selection arms."""
import json,os,pathlib,sys,tempfile,subprocess,hashlib,struct
from l012_verify import reference
NEURAL=[]
QUANT=[]
from transfer_learning import (W,N,DOMAINS,sha,require,open_state,seal,split_bank,
    make_bank,add_credit,discovery,measure,tarwrite,read_tar)
from generational_learning import generated
ARMS=("frequency","neural_anchor","quant_anchor","hybrid_anchor")
PINS={"wiki":"e29ce5232198b850bae9d3e0a759ad28fac3e89e02b92e426ba7f2a52ad6c910",
 "code":"3af692763b53109f94aec45ff6a8bb9bfaa4e3932c99b7a8a4681e8f90656b68",
 "table":"e195b1803196005d38ec3096fb8c07b12659a5c316752eefa7fd539231b108fb"}
def dump(p,r):p.write_text(json.dumps(r,sort_keys=True)+"\n")
def prepare():
    samples={}
    for j,(p,off) in enumerate(((12,16),(13,16),(17,16),(12,17))):
        raw=(W/f"stream-{p:02}.bin").read_bytes();require(len(raw)==18*N)
        samples[f"wiki-{j}.bin"]=raw[off*N:(off+1)*N]
        for d in ("code","table"):samples[f"{d}-{j}.bin"]=generated(d,191,j)
    require(len(samples)==12 and len({sha(b) for b in samples.values()})==12)
    dest=pathlib.Path("new-input");dest.mkdir(exist_ok=True)
    tarwrite(dest/"INPUT.tar",samples)
    dump(dest/"INPUT.json",{"sha256":sha((dest/"INPUT.tar").read_bytes()),"members":{k:sha(v) for k,v in samples.items()}})
def neural_order(eligible,exp):
    # Original feature contract: first six digest bytes mapped to Q16.
    # Evaluate every remaining candidate, not only original 512-pair pool.
    pairs=[p for p,_ in eligible]
    hashes=[(hashlib.sha256(exp[a]).digest(),hashlib.sha256(exp[b]).digest()) for a,b in pairs]
    features=[[x*65536//255 for h in pair for x in h[:6]] for pair in hashes]
    files=sorted(p for p in pathlib.Path("models/weights").glob("*.q16") if not p.name.startswith("gslgnn"))
    l4=sorted(pathlib.Path("models/weights").glob("gslgnn*.q16"))
    require(len(files)==7 and len(l4)==2)
    def execute(cmd,req):
        a=subprocess.run(cmd,input=req,text=True,capture_output=True,check=True,timeout=180).stdout
        b=subprocess.run(cmd,input=req,text=True,capture_output=True,check=True,timeout=180).stdout
        require(a==b)
        return [list(map(int,line.split())) for line in a.splitlines()]
    a=execute(["./l012-rank",*map(str,files)],"".join(" ".join(map(str,x))+"\n" for x in features))
    b=execute(["./l4-ix-rank",*map(str,l4)],"".join(x.hex()+" "+y.hex()+"\n" for x,y in hashes))
    require(len(a)==len(b)==len(pairs) and all(len(x)==7 for x in a) and all(len(x)==2 for x in b))
    for j in sorted({0,len(pairs)-1}):
        require(a[j]==[reference(p,features[j]) for p in files])
    names=[p.name for p in files+l4]
    vectors=list(zip(*(x+y for x,y in zip(a,b))))
    groups={};seen=set();excluded={}
    for name,v in zip(names,vectors):
        if len(set(v))==1:excluded[name]="CONSTANT";continue
        if v in seen:excluded[name]="DUPLICATE";continue
        seen.add(v)
        family="l4" if name.startswith("gslgnn") else name.split("_")[0]
        # Competition ranks: equal scores receive equal rank.
        lookup={};order=sorted(v,reverse=True)
        for j,x in enumerate(order):lookup.setdefault(x,j)
        groups.setdefault(family,[]).append([lookup[x] for x in v])
    # Constant-only score vectors fall back to frequency; no fabricated signal.
    # Integer family-normalized rank sum; frequency is deterministic tiebreak.
    score=[sum(1024*sum(v[j] for v in g)//len(g) for g in groups.values()) for j in range(len(pairs))]
    order=sorted(range(len(pairs)),key=lambda j:(score[j],-eligible[j][1],pairs[j]))
    NEURAL.append({"pairs":len(pairs),"families":{k:len(v) for k,v in groups.items()},
      "excluded":excluded,"score_sha256":sha(json.dumps([pairs,a,b],separators=(",",":")).encode()),
      "reference_comparisons":len({0,len(pairs)-1})*7,"selected":list(pairs[order[0]])})
    return [eligible[j] for j in order]
# Source-derived independent Python integer reference from all_quant_ix.py.
QSIZE=1024
def prime(n):return n>=2 and all(n%d for d in range(2,n) if d*d<=n)
PP=[0]*QSIZE
for p in range(2,QSIZE):
    if prime(p):
        v,k=p,1
        while v<QSIZE:
            PP[v]=1 if k==1 else k+1 if k<=3 else 5
            v*=p;k+=1

def q8(data):
    p=[0]*QSIZE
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


def quant_order(eligible,exp):
    req="".join(exp[a].hex()+" "+exp[b].hex()+"\n" for (a,b),_ in eligible)
    cmd=["./quant8-ix-rank"]
    raw=subprocess.run(cmd,input=req,text=True,capture_output=True,check=True,timeout=180).stdout
    require(raw==subprocess.run(cmd,input=req,text=True,capture_output=True,check=True,timeout=180).stdout)
    rows=raw.splitlines();require(len(rows)==len(eligible))
    ds=[]
    for ((a,b),_),line in zip(eligible,rows):
        d,t,h,n=line.split()
        qa,qb,qab=q8(exp[a]),q8(exp[b]),q8(exp[a]+exp[b])
        require(int(d)==distance(qa,qb) and int(n)==len(pack(qab,False))==3200)
        require(t==sha(pack(qab,False)) and h==sha(pack(qab,True)))
        ds.append(int(d))
    lookup={}
    for j,d in enumerate(sorted(ds)):lookup.setdefault(d,j)
    ranks={v[0]:lookup[d] for v,d in zip(eligible,ds)}
    order=sorted(eligible,key=lambda v:(ranks[v[0]],-v[1],v[0]))
    QUANT.append({"pairs":len(rows),"exact_reference_comparisons":len(rows),
      "score_sha256":sha(raw.encode()),"distinct_distances":len(set(ds)),
      "selected":list(order[0][0])})
    return order,ranks
def select(arm,eligible,s,exp):
    require(len(eligible)>=4)
    if arm=="frequency":return eligible[:4]
    tail=eligible[3:]
    if arm=="neural_anchor":choice=neural_order(tail,exp)[0]
    elif arm=="quant_anchor":choice=quant_order(tail,exp)[0][0]
    elif arm=="hybrid_anchor":
        order=neural_order(tail,exp)
        nr={v[0]:j for j,v in enumerate(order)}
        _,qr=quant_order(tail,exp)
        choice=min(tail,key=lambda v:(nr[v[0]]+qr[v[0]],-v[1],v[0]))
    else:raise ValueError(arm)
    return eligible[:3]+[choice]
def step(root,g,s,cal,raw,arm):
    first,second,exp=split_bank(s["bank"],g);seen=set(exp)
    rows,h=discovery(root,g,s["bank"],cal)
    eligible=[]
    for a,b,n in rows:
        require(0<=a<1024+len(first) and 0<=b<1024+len(first) and n>0)
        p=(a,b)
        if n>=8 and max(p)>=1024 and p not in s["tried"] and p not in second and exp[a]+exp[b] not in seen and len(exp[a])+len(exp[b])<=160:
            eligible.append((p,n))
    chosen=select(arm,eligible,s,exp)
    require(len(chosen)==4 and len({p for p,n in chosen})==4)
    before,bh=measure(root,s["bank"],raw)
    trials=[]
    for p,n in chosen:
        bank=make_bank(g,first,second+[p])
        cost,d=measure(root,bank,raw);gain=before-cost
        trials.append({"pair":list(p),"count":n,"cost":cost,"gain":gain,"archive_sha256":d})
        s["tried"].add(p);add_credit(s["stats"],p,gain)
    winner=min((t for t in trials if t["gain"]>0),key=lambda t:(t["cost"],t["pair"]),default=None)
    if winner:s["bank"]=make_bank(g,first,second+[tuple(winner["pair"])])
    s["round"]+=1
    b=seal(s,g);require(open_state(b,g)==s)
    return {"prior_cost":before,"prior_archive_sha256":bh,"calibration_sha256":sha(cal),
      "source_sha256":sha(raw),"discovery_sha256":h,"eligible_count":len(eligible),
      "trials":trials,"winner":winner,"state_sha256":sha(b),"state_bytes":len(b)}
def run():
    source=pathlib.Path("previous");c=json.loads((source/"CAPSULE.json").read_text())
    require(c["generation"]==3)
    items=read_tar(source/"CAPSULE.tar",c["sha256"],c["members"])
    ip=pathlib.Path("new-input");i=json.loads((ip/"INPUT.json").read_text())
    data=read_tar(ip/"INPUT.tar",i["sha256"],i["members"])
    require(set(data)=={f"{d}-{j}.bin" for d in DOMAINS for j in range(4)})
    g=items["glyph.bin"];out=pathlib.Path("result");out.mkdir(exist_ok=True)
    results={};exact=0;restarts=0
    with tempfile.TemporaryDirectory() as t:
        root=pathlib.Path(t);(root/"glyph.bin").write_bytes(g)
        exe=root/"ix-compose";exe.write_bytes(items["ix-compose"]);exe.chmod(0o700);os.link(exe,root/"ix")
        for d in DOMAINS:
            initial=(pathlib.Path("ranked")/f"{d}-neural_anchor.state").read_bytes();require(sha(initial)==PINS[d])
            seed=open_state(initial,g);oldfirst,oldsecond,_=split_bank(seed["bank"],g)
            states={a:open_state(initial,g) for a in ARMS};rounds=[]
            for j in (1,2):
                cal,learn=data[f"{d}-{j-1}.bin"],data[f"{d}-{j}.bin"]
                r={}
                for a in ARMS:
                    s=states[a];r[a]=step(root,g,s,cal,learn,a);exact+=5
                    states[a]=open_state(seal(s,g),g);restarts+=1
                rounds.append(r)
            hold=data[f"{d}-3.bin"];fixed,h=measure(root,seed["bank"],hold);exact+=1
            final={}
            for a,s in states.items():
                first,second,_=split_bank(s["bank"],g)
                require(first==oldfirst and second[:len(oldsecond)]==oldsecond)
                cost,dig=measure(root,s["bank"],hold);exact+=1
                b=seal(s,g);(out/f"{d}-{a}.state").write_bytes(b)
                final[a]={"holdout_gain":fixed-cost,"holdout_cost":cost,"holdout_archive_sha256":dig,
                    "new_definitions":len(second)-len(oldsecond),"state_sha256":sha(b),"state_bytes":len(b)}
            results[d]={"rounds":rounds,"final":final,"frozen_holdout_cost":fixed,"frozen_holdout_sha256":h,
                        "holdout_sha256":sha(hold)}
    require(exact==135 and restarts==24 and len(NEURAL)==12 and len(QUANT)==12)
    r={"scope":"ORIGINAL_QUANT8_AND_NEURAL_COMPOSITION_ANCHORS",
      "domains":results,"exact_codec_replays":exact,"candidate_trials":96,"restart_checks":restarts,
      "equal_candidate_budgets":True,"initial_capsule_sha256":c["sha256"],"input_sha256":i["sha256"],
      "total_holdout_gains":{a:sum(v["final"][a]["holdout_gain"] for v in results.values()) for a in ARMS},
      "historical_training_bytes":0,"promotion":"NONE_AUTOMATIC","synthetic_code_table":True,
      "wiki_not_independent_corpus":True,"original_neural_weights_updated":False,"neural_scoring_receipts":NEURAL,"quant_scoring_receipts":QUANT,"quant_tuple_bytes":3200,"quant_tuple_inverse":"NOT_CLAIMED","model_bytes":sum(p.stat().st_size for p in pathlib.Path("models/weights").glob("*.q16")),"decoder_model_bytes":0}
    dump(out/"RANKING.json",r)
    print("QUANT_COMPOSITION|"+json.dumps(r,sort_keys=True),flush=True)
if __name__=="__main__":
    {"prepare":prepare,"run":run}[sys.argv[1]]()
