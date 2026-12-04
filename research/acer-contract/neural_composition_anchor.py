#!/usr/bin/env python3
"""Frozen original neural inference on newly composed glyph pairs; matched frequency anchors and SHA control."""
import json,os,pathlib,sys,tempfile,subprocess,hashlib,struct
from l012_verify import reference
NEURAL=[]
from transfer_learning import (W,N,DOMAINS,sha,require,open_state,seal,split_bank,
    make_bank,add_credit,discovery,measure,tarwrite,read_tar)
from generational_learning import generated
ARMS=("frequency","neural_anchor","sha_anchor","opportunity_anchor")
PINS={"wiki":"9950deea86a3a8aa4df9ae83fe076fb1aae5c6d34d444826337eb417ee66fa7e",
 "code":"bef0b8b960ae46579dd99551f153cce494b2f1567f1f5096cc89f8466fe6bb9c",
 "table":"3fbc0dd5be03bbb6ff21c90f7ad09032fa4202b7fc91a64b52914906d5cc9635"}
def dump(p,r):p.write_text(json.dumps(r,sort_keys=True)+"\n")
def prepare():
    samples={}
    for j,(p,off) in enumerate(((12,14),(13,14),(17,14),(12,15))):
        raw=(W/f"stream-{p:02}.bin").read_bytes();require(len(raw)==16*N)
        samples[f"wiki-{j}.bin"]=raw[off*N:(off+1)*N]
        for d in ("code","table"):samples[f"{d}-{j}.bin"]=generated(d,151,j)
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
def select(arm,eligible,s,exp):
    require(len(eligible)>=4)
    if arm=="frequency":return eligible[:4]
    tail=eligible[3:]
    if arm=="neural_anchor":choice=neural_order(tail,exp)[0]
    elif arm=="sha_anchor":choice=min(tail,key=lambda v:(sha(b"COMPOSE-CONTROL-v1"+struct.pack("<HH",*v[0])),v[0]))
    elif arm=="opportunity_anchor":choice=min(tail,key=lambda v:(-v[1]*sum(len(exp[x]) for x in v[0]),v[0]))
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
            initial=(pathlib.Path("ranked")/f"{d}-frequency.state").read_bytes();require(sha(initial)==PINS[d])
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
    require(exact==135 and restarts==24 and len(NEURAL)==6)
    r={"scope":"ORIGINAL_Q16_NEURAL_COMPOSITION_ANCHOR_VS_MATCHED_CONTROLS",
      "domains":results,"exact_codec_replays":exact,"candidate_trials":96,"restart_checks":restarts,
      "equal_candidate_budgets":True,"initial_capsule_sha256":c["sha256"],"input_sha256":i["sha256"],
      "total_holdout_gains":{a:sum(v["final"][a]["holdout_gain"] for v in results.values()) for a in ARMS},
      "historical_training_bytes":0,"promotion":"NONE_AUTOMATIC","synthetic_code_table":True,
      "wiki_not_independent_corpus":True,"original_neural_weights_updated":False,"neural_scoring_receipts":NEURAL,"model_bytes":sum(p.stat().st_size for p in pathlib.Path("models/weights").glob("*.q16")),"decoder_model_bytes":0}
    dump(out/"RANKING.json",r)
    print("NEURAL_COMPOSITION|"+json.dumps(r,sort_keys=True),flush=True)
if __name__=="__main__":
    {"prepare":prepare,"run":run}[sys.argv[1]]()
