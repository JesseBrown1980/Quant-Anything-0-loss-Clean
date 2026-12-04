#!/usr/bin/env python3
"""Matched signed G3 projection ablation on inherited Quant8-winning states."""
import json,os,pathlib,sys,tempfile,hashlib,subprocess,math
from quant_composition_anchor import quant_order,QUANT
G3=[]
from transfer_learning import (W,N,DOMAINS,sha,require,open_state,seal,split_bank,
    make_bank,add_credit,discovery,measure,tarwrite,read_tar)
from generational_learning import generated
ARMS=("frequency","quant_anchor","g3_unsigned","g3_signed")
PINS={"wiki":"ce127d4dde444e869a55d9996f0cbd122e41322736b4a7fa2bce981b80ff1b18",
 "code":"0519025f183171d9bec522b598f1dfdbf71ef4fa021d46cdb1f920b5ff837a69",
 "table":"0250ada4a80c3b954a58eed7f74c43db4a51c709352a424cda909854a7e6ca2e"}
def dump(p,r):p.write_text(json.dumps(r,sort_keys=True)+"\n")
def prepare():
    samples={}
    for j,(p,off) in enumerate(((12,18),(13,18),(17,18),(12,19))):
        raw=(W/f"stream-{p:02}.bin").read_bytes();require(len(raw)==20*N)
        samples[f"wiki-{j}.bin"]=raw[off*N:(off+1)*N]
        for d in ("code","table"):samples[f"{d}-{j}.bin"]=generated(d,231,j)
    require(len(samples)==12 and len({sha(b) for b in samples.values()})==12)
    dest=pathlib.Path("new-input");dest.mkdir(exist_ok=True)
    tarwrite(dest/"INPUT.tar",samples)
    dump(dest/"INPUT.json",{"sha256":sha((dest/"INPUT.tar").read_bytes()),"members":{k:sha(v) for k,v in samples.items()}})
# Recover Achlioptas signs directly from the pinned seed, independently of Rust.
MATRIX=[]
for row in range(6):
    m=[]
    for col in range(8):
        k=int(hashlib.sha256(f"revolver-10k|{row}|{col}".encode()).hexdigest()[:12],16)%6
        m.append(1 if k==0 else -1 if k==1 else 0)
    MATRIX.append(m)
def ideal(v):
    n=sum(x*x for x in v)
    p=sum(sum(a*x for a,x in zip(row,v))**2 for row in MATRIX)
    return 10 if not n or not p else math.isqrt(p*100000000//(2*n))
def g3_order(tail,s,signed):
    # Experimental local envelope mapping, not original service metadata:
    # candidate rank, endpoint IDs, zero elapsed, occurrence count, ok,
    # zero timestamp, generation round. Sign uses only prior trial credits.
    vectors=[];masks=[]
    for j,((a,b),n) in enumerate(tail):
        v=[j+1,a,b,0,n,1,0,s["round"]+1]
        credit=sum(1024*s["stats"].get(x,(0,0))[0]//(s["stats"].get(x,(0,0))[1]+2) for x in {a,b})
        vectors.append(v);masks.append(int(credit<0))
    req="".join(" ".join(map(str,v+[mask]))+"\n" for v in vectors for mask in (0,1))
    cmd=["./g3-grid"]
    raw=subprocess.run(cmd,input=req,text=True,capture_output=True,check=True).stdout
    require(raw==subprocess.run(cmd,input=req,text=True,capture_output=True,check=True).stdout)
    scores=list(map(int,raw.split()));require(len(scores)==2*len(tail))
    for j,v in enumerate(vectors):
        x=ideal(v);require(scores[2*j]==x and scores[2*j+1]==-x)
    chosen=min(range(len(tail)),key=lambda j:(-scores[2*j+(masks[j] if signed else 0)],-tail[j][1],tail[j][0]))
    G3.append({"signed":signed,"pairs":len(tail),"reference_comparisons":len(scores),
        "negative_mask_candidates":sum(masks),"selected":list(tail[chosen][0]),
        "selected_mask":masks[chosen],"score_sha256":sha(raw.encode()),
        "input_sha256":sha(req.encode())})
    return tail[chosen]
def select(arm,eligible,s,exp,budget):
    require(0<=budget<=4 and budget<=len(eligible))
    # At saturation, do not invent candidates or change the eligibility rule.
    if budget<4:return eligible[:budget]
    if arm=="frequency":return eligible[:4]
    tail=eligible[3:]
    if arm=="quant_anchor":choice=quant_order(tail,exp)[0][0]
    elif arm=="g3_unsigned":choice=g3_order(tail,s,False)
    elif arm=="g3_signed":choice=g3_order(tail,s,True)
    else:raise ValueError(arm)
    return eligible[:3]+[choice]
def pool(root,g,s,cal):
    first,second,exp=split_bank(s["bank"],g);seen=set(exp)
    rows,h=discovery(root,g,s["bank"],cal)
    eligible=[]
    for a,b,n in rows:
        require(0<=a<1024+len(first) and 0<=b<1024+len(first) and n>0)
        p=(a,b)
        if n>=8 and max(p)>=1024 and p not in s["tried"] and p not in second and exp[a]+exp[b] not in seen and len(exp[a])+len(exp[b])<=160:
            eligible.append((p,n))
    return first,second,exp,eligible,h
def step(root,g,s,cal,raw,arm,budget,p):
    first,second,exp,eligible,h=p
    chosen=select(arm,eligible,s,exp,budget)
    require(len(chosen)==budget and len({p for p,n in chosen})==budget)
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
      "source_sha256":sha(raw),"discovery_sha256":h,"eligible_count":len(eligible),"matched_budget":budget,
      "trials":trials,"winner":winner,"state_sha256":sha(b),"state_bytes":len(b)}
def selftest():
    for n in range(4):
        eligible=[((1024,i),8) for i in range(n)]
        for a in ARMS:require(select(a,eligible,{},[],n)==eligible)
    for a in ARMS:require(select(a,[((1024,i),8) for i in range(6)],{},[],0)==[])
    print("SATURATION_SELFTEST|cases=20|status=PASS")
def run():
    selftest()
    source=pathlib.Path("previous");c=json.loads((source/"CAPSULE.json").read_text())
    require(c["generation"]==3)
    items=read_tar(source/"CAPSULE.tar",c["sha256"],c["members"])
    ip=pathlib.Path("new-input");i=json.loads((ip/"INPUT.json").read_text())
    data=read_tar(ip/"INPUT.tar",i["sha256"],i["members"])
    require(set(data)=={f"{d}-{j}.bin" for d in DOMAINS for j in range(4)})
    g=items["glyph.bin"];out=pathlib.Path("result");out.mkdir(exist_ok=True)
    results={};exact=0;restarts=0;trials_total=0;budgets=[]
    with tempfile.TemporaryDirectory() as t:
        root=pathlib.Path(t);(root/"glyph.bin").write_bytes(g)
        exe=root/"ix-compose";exe.write_bytes(items["ix-compose"]);exe.chmod(0o700);os.link(exe,root/"ix")
        for d in DOMAINS:
            initial=(pathlib.Path("ranked")/f"{d}-quant_anchor.state").read_bytes();require(sha(initial)==PINS[d])
            seed=open_state(initial,g);oldfirst,oldsecond,_=split_bank(seed["bank"],g)
            states={a:open_state(initial,g) for a in ARMS};rounds=[]
            for j in (1,2):
                cal,learn=data[f"{d}-{j-1}.bin"],data[f"{d}-{j}.bin"]
                pools={a:pool(root,g,states[a],cal) for a in ARMS}
                budget=min(4,*(len(p[3]) for p in pools.values()))
                budgets.append({"domain":d,"round":j,"budget":budget,"eligible":{a:len(p[3]) for a,p in pools.items()}})
                r={}
                for a in ARMS:
                    s=states[a];r[a]=step(root,g,s,cal,learn,a,budget,pools[a]);exact+=1+budget;trials_total+=budget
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
    full=sum(b['budget']==4 for b in budgets)
    require(exact==39+trials_total and restarts==24 and len(G3)==2*full and len(QUANT)==full)
    require(trials_total==4*sum(b['budget'] for b in budgets))
    r={"scope":"SIGNED_G3_JL_MASK_ABLATION_VS_QUANT8_AND_FREQUENCY",
      "domains":results,"exact_codec_replays":exact,"candidate_trials":trials_total,"round_budgets":budgets,"full_budget_rounds":full,"saturated_rounds":sum(b["budget"]<4 for b in budgets),"zero_candidate_rounds":sum(b["budget"]==0 for b in budgets),"restart_checks":restarts,
      "equal_candidate_budgets":True,"initial_capsule_sha256":c["sha256"],"input_sha256":i["sha256"],
      "total_holdout_gains":{a:sum(v["final"][a]["holdout_gain"] for v in results.values()) for a in ARMS},
      "historical_training_bytes":0,"promotion":"NONE_AUTOMATIC","synthetic_code_table":True,
      "wiki_not_independent_corpus":True,"original_neural_weights_updated":False,"g3_receipts":G3,"quant_receipts":QUANT,"mask_scope":"NEGATIVE_PRIOR_ENDPOINT_CREDIT_PROXY_NOT_ORIGINAL_PRIVATE_MASK","source_projection":"IDEAL_INTEGER_BEFORE_LEGACY_DECIMAL_ROUNDING","decoder_g3_bytes":0}
    dump(out/"RANKING.json",r)
    print("REVERSE_GAIN|"+json.dumps(r,sort_keys=True),flush=True)
if __name__=="__main__":
    {"prepare":prepare,"run":run}[sys.argv[1]]()
