#!/usr/bin/env python3
"""Original frozen trained inference as one candidate slot in resumed learning.
Matched control retains G3 slot; the other three candidates use identical
feedback rule within each arm. No learned model weights are updated.
"""
import hashlib,json,struct,subprocess
from white_room_resume import W,POOL_SHA,play,freeze,rank,update,measure,sha
from white_room_relationship_ablation import PIN,datasets

def score_families(pool,exp):
    recovered=json.loads((W/"L012-SCORES.json").read_text())
    assert [tuple(p) for p in recovered["pairs"]]==pool
    names=recovered["report"]["checkpoints"];scores=recovered["scores"]
    assert len(names)==7 and len(scores)==512 and all(len(r)==7 for r in scores)
    features="".join(sha(exp[a])+" "+sha(exp[b])+"\n" for a,b in pool)
    args=["./l4-ix-rank",str(W/"weights/gslgnn_w9_3_seq47.pt.q16"),str(W/"weights/gslgnn_w9_3_seq47_v2.pt.q16")]
    raw=subprocess.run(args,input=features,text=True,capture_output=True,check=True).stdout.splitlines()
    l4=[list(map(int,r.split())) for r in raw]
    assert len(l4)==512 and all(len(r)==2 for r in l4)
    families={};seen=set();excluded={}
    for j,name in enumerate(names+["l4_v1","l4_v2"]):
        v=tuple(r[j] for r in scores) if j<7 else tuple(r[j-7] for r in l4)
        if len(set(v))==1:excluded[name]="CONSTANT";continue
        if v in seen:excluded[name]="IDENTICAL_SCORE_VECTOR";continue
        seen.add(v)
        family="baseline" if name.startswith("baseline") else "contrastive" if name.startswith("contrastive") else "prototype" if name.startswith("prototype") else "l4"
        families.setdefault(family,[]).append(v)
    assert families
    return families,excluded

def neural_order(ids,families):
    def fuse(orders):
        sums={i:0 for i in ids}
        for order in orders:
            assert set(order)==set(ids)
            for j,i in enumerate(order):sums[i]+=j
        return sorted(ids,key=lambda i:(sums[i],i))
    return fuse([fuse([sorted(ids,key=lambda i:(-v[i],i)) for v in group]) for group in families.values()])

def main():
    blob=(W/"IX.bin").read_bytes();assert sha(blob)==POOL_SHA
    pool=list(struct.iter_unpack("<HH",blob[44:2092]));assert len(pool)==512
    glyph=(W/"FROZEN-MERGES.bin").read_bytes();assert hashlib.sha256(glyph).digest()==blob[8:40]
    exp=[bytes([i]) for i in range(256)]
    for a,b in struct.iter_unpack("<HH",glyph[8:]):exp.append(exp[a]+exp[b])
    lengths=list(map(len,exp));assert len(exp)==1024
    families,excluded=score_families(pool,exp)
    arm="feedback";snapshot=(W/"RESUME-feedback-12.bin").read_bytes()
    assert sha(snapshot)==PIN[arm]
    data=datasets();assert len({sha(x) for batch in data.values() for _,x in batch})==8
    report={};exact=0
    for domain,batches in data.items():
        states={k:play(snapshot,blob,arm) for k in ("g3","neural")}
        assert states["g3"]==states["neural"]
        trajectory=[]
        for batch,payload in batches:
            baseline,_=measure(blob,[],payload);exact+=1
            row={"batch":batch,"source_sha256":sha(payload)}
            for name,s in states.items():
                g=rank(pool,lengths,s["tried"],s["stats"],arm,s["round"]+1)
                available=[i for i in range(512) if i not in s["tried"]]
                neural=neural_order(available,families)
                anchor=next(i for i in neural if i not in g[1:])
                chosen=g if name=="g3" else [anchor,*g[1:]]
                assert len(set(chosen))==4 and all(i in available for i in chosen)
                before,_=measure(blob,s["ids"],payload);exact+=1
                costs=[]
                for i in chosen:
                    cost,h=measure(blob,s["ids"]+[i],payload);exact+=1
                    costs.append((cost,i,h))
                good=[t for t in costs if t[0]<before];winner=min(good) if good else None
                update(s,pool,[(i,before-c) for c,i,_ in costs],winner[1] if winner else None)
                snap=freeze(s,blob,arm);assert play(snap,blob,arm)==s
                row[name]={"prior_gain":baseline-before,"post_gain":baseline-(winner[0] if winner else before),
                    "selected":chosen,"g3_anchor":g[0],"neural_anchor":anchor,"trial_receipts":costs,
                    "winner":winner[1] if winner else None,"state_sha256":sha(snap),"state_bytes":len(snap)}
            if not trajectory:assert row["g3"]["prior_gain"]==row["neural"]["prior_gain"] and row["g3"]["selected"][1:]==row["neural"]["selected"][1:]
            trajectory.append(row)
        gains={k:sum(r[k]["prior_gain"] for r in trajectory) for k in states}
        report[domain]={"prior_gain":gains,"neural_minus_g3":gains["neural"]-gains["g3"],
            "trajectory":trajectory,"final_ids":{k:s["ids"] for k,s in states.items()}}
    assert exact==88
    result={"scope":"FROZEN_NEURAL_ANCHOR_VS_G3_IN_RESUMED_FEEDBACK",
        "families":{k:len(v) for k,v in families.items()},"excluded_scores":excluded,
        "domains":report,"exact_replays":exact,"candidate_budget":4,
        "encoder_only_models":True,"original_neural_weight_update":False,
        "same_initial_snapshot":PIN[arm],"promotion":"NONE_AUTOMATIC"}
    (W/"NEURAL-RESUME.json").write_text(json.dumps(result,sort_keys=True)+"\n")
    print("NEURAL_RESUME|"+json.dumps(result,sort_keys=True),flush=True)
if __name__=="__main__":main()
