#!/usr/bin/env python3
"""Matched candidate-budget comparison after three-generation transfer.
The existing historical rule is a control, not an assumed improvement.
All candidates are proposed using calibration only; holdout never selects.
"""
import json,os,pathlib,sys,tempfile
from transfer_learning import (W,N,DOMAINS,sha,require,open_state,seal,split_bank,
    make_bank,add_credit,discovery,measure,tarwrite,read_tar)
from generational_learning import generated
ARMS=("historical","frequency","opportunity","protected")
PINS={"wiki":"8af4be7c60f4bebfd3c49aed099d8ecbcf12975659c7c652edca1755616b04ed",
 "code":"e979987404ce105df4846a5efb677c17e9f50e55a1496a696a4169fa69fc093c",
 "table":"27f2f504878f204820f80b092d433c8c76f8ae48af4c428d55a948fadcf4e23b"}
def dump(p,r):p.write_text(json.dumps(r,sort_keys=True)+"\n")
def prepare():
    samples={}
    for j,(p,off) in enumerate(((12,12),(13,12),(17,12),(12,13))):
        raw=(W/f"stream-{p:02}.bin").read_bytes();require(len(raw)==14*N)
        samples[f"wiki-{j}.bin"]=raw[off*N:(off+1)*N]
        for d in ("code","table"):samples[f"{d}-{j}.bin"]=generated(d,101,j)
    require(len(samples)==12 and len({sha(b) for b in samples.values()})==12)
    dest=pathlib.Path("new-input");dest.mkdir(exist_ok=True)
    tarwrite(dest/"INPUT.tar",samples)
    dump(dest/"INPUT.json",{"sha256":sha((dest/"INPUT.tar").read_bytes()),"members":{k:sha(v) for k,v in samples.items()}})
def select(arm,eligible,s,exp):
    def credit(p):
        return sum(1024*s["stats"].get(x,(0,0))[0]//(s["stats"].get(x,(0,0))[1]+2) for x in set(p))
    def historic(v):return (-credit(v[0]),-v[1],v[0])
    require(len(eligible)>=4)
    if arm=="historical":return eligible[:1]+sorted(eligible[1:],key=historic)[:3]
    if arm=="frequency":return eligible[:4]
    if arm=="opportunity":
        return eligible[:1]+sorted(eligible[1:],key=lambda v:(-v[1]*sum(len(exp[x]) for x in v[0]),-v[1],v[0]))[:3]
    if arm=="protected":
        return eligible[:3]+sorted(eligible[3:],key=historic)[:1]
    raise ValueError(arm)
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
            initial=items[f"{d}-persistent.state"];require(sha(initial)==PINS[d])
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
    require(exact==135 and restarts==24)
    r={"scope":"PROTECTED_HISTORICAL_CREDIT_VS_FREQUENCY_AND_OPPORTUNITY",
      "domains":results,"exact_codec_replays":exact,"candidate_trials":96,"restart_checks":restarts,
      "equal_candidate_budgets":True,"initial_capsule_sha256":c["sha256"],"input_sha256":i["sha256"],
      "total_holdout_gains":{a:sum(v["final"][a]["holdout_gain"] for v in results.values()) for a in ARMS},
      "historical_training_bytes":0,"promotion":"NONE_AUTOMATIC","synthetic_code_table":True,
      "wiki_not_independent_corpus":True,"original_neural_weights_updated":False}
    dump(out/"RANKING.json",r)
    print("PROTECTED_RANKING|"+json.dumps(r,sort_keys=True),flush=True)
if __name__=="__main__":
    {"prepare":prepare,"run":run}[sys.argv[1]]()
