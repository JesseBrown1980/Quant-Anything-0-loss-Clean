#!/usr/bin/env python3
"""Separate learned relationships from the already selected vocabulary.
Every adaptive arm starts with identical IDs, tried candidates, counts and clock.
Neutralized prior is a one-time intervention, not a permanent no-learning arm.
The frozen-only reference does not receive a trial budget.
"""
import hashlib,json,struct
from white_room_resume import W,POOL_SHA,ARMS,play,freeze,rank,update,measure,sha
PIN={"feedback":"f4f222435120eef14542a646e6bc437f9957922f943d0fa687e65815eedda9ea",
     "feedback_length":"6e4b3b8360a3e0241917c6403946e4a5c3c4129e0a9c43a8c5b36ad114d48911"}
N=1000000
def synthetic(kind,batch):
    # Fixed, non-Wiki generated fixtures; no adaptation of generator to score.
    lines=[];total=0;i=0
    while total<N:
        if kind=="table":
            line=f"{batch},{i},{(i*17+batch)%1021},sensor_{i%37},status_{i%5},value_{(i*i+batch)%1009}\n".encode()
        else:
            line=f"fn item_{batch}_{i}(x: i32) -> i32 {{ (x + {i%97}) * {1+i%7} }}\n".encode()
        lines.append(line);total+=len(line);i+=1
    return b"".join(lines)[:N]
def datasets():
    raw=[(W/f"stream-{p:02}.bin").read_bytes() for p in (12,13)]
    assert all(len(b)==2*N for b in raw)
    return {"wiki":[(f"{p}-{j}",raw[k][j*N:(j+1)*N]) for j in range(2) for k,p in enumerate((12,13))],
      "table":[(f"table-{i}",synthetic("table",i)) for i in range(2)],
      "code":[(f"code-{i}",synthetic("code",i)) for i in range(2)]}
def main():
    blob=(W/"IX.bin").read_bytes();assert sha(blob)==POOL_SHA
    pool=list(struct.iter_unpack("<HH",blob[44:2092]))
    glyph=(W/"FROZEN-MERGES.bin").read_bytes();assert hashlib.sha256(glyph).digest()==blob[8:40]
    lengths=[1]*256
    for a,b in struct.iter_unpack("<HH",glyph[8:]):lengths.append(lengths[a]+lengths[b])
    data=datasets();hashes=[sha(x) for d in data.values() for _,x in d]
    assert len(set(hashes))==len(hashes)==8
    exact=0;report={}
    for arm in ARMS:
        snapshot=(W/f"RESUME-{arm}-12.bin").read_bytes()
        assert sha(snapshot)==PIN[arm]
        original=play(snapshot,blob,arm);assert original["round"]==12
        report[arm]={}
        for domain,batches in data.items():
            full=play(snapshot,blob,arm)
            neutral=play(snapshot,blob,arm)
            neutral["stats"]={x:(0,c) for x,(_,c) in neutral["stats"].items()}
            neutral=play(freeze(neutral,blob,arm),blob,arm)
            assert full["ids"]==neutral["ids"] and full["tried"]==neutral["tried"] and full["round"]==neutral["round"]
            assert {x:c for x,(_,c) in full["stats"].items()}=={x:c for x,(_,c) in neutral["stats"].items()}
            assert any(t!=0 for t,_ in full["stats"].values())
            records=[]
            for batch,payload in batches:
                assert len(payload)==N
                baseline,_=measure(blob,[],payload)
                frozen,_=measure(blob,original["ids"],payload);exact+=2
                row={"batch":batch,"source_sha256":sha(payload),"frozen_prior_gain":baseline-frozen}
                for name,state in (("full",full),("neutral",neutral)):
                    e=state["round"]+1
                    chosen=rank(pool,lengths,state["tried"],state["stats"],arm,e)
                    before,_=measure(blob,state["ids"],payload);exact+=1
                    costs=[]
                    for i in chosen:
                        cost,h=measure(blob,state["ids"]+[i],payload);exact+=1
                        costs.append((cost,i,h))
                    good=[t for t in costs if t[0]<before]
                    winner=min(good) if good else None
                    update(state,pool,[(i,before-c) for c,i,_ in costs],winner[1] if winner else None)
                    snap=freeze(state,blob,arm);assert play(snap,blob,arm)==state
                    row[name]={"prior_gain":baseline-before,"post_gain":baseline-(winner[0] if winner else before),
                       "selected":chosen,"trial_receipts":costs,"winner":winner[1] if winner else None,
                       "state_bytes":len(snap),"state_sha256":sha(snap)}
                if not records:assert row["full"]["prior_gain"]==row["neutral"]["prior_gain"]==row["frozen_prior_gain"]
                records.append(row)
            sums={name:sum(r[name]["prior_gain"] for r in records) for name in ("full","neutral")}
            frozen_gain=sum(r["frozen_prior_gain"] for r in records)
            report[arm][domain]={"batches":records,"prior_gain":sums,"frozen_prior_gain":frozen_gain,
                "full_vs_neutral":sums["full"]-sums["neutral"],
                "full_vs_frozen":sums["full"]-frozen_gain,
                "different_candidate_rounds":sum(r["full"]["selected"]!=r["neutral"]["selected"] for r in records),
                "full_final_ids":full["ids"],"neutral_final_ids":neutral["ids"],
                "initial_state_bytes":len(snapshot),"full_final_state_bytes":len(freeze(full,blob,arm)),
                "neutral_final_state_bytes":len(freeze(neutral,blob,arm))}
    assert exact==192
    result={"scope":"MATCHED_INITIAL_CATALOG_TRIED_COUNTS_CLOCK_GAIN_HISTORY_ABLATION",
      "arms":report,"exact_replays":exact,"adaptive_trial_budget":4,
      "domains_reset_independently":True,"frozen_reference_adaptive":False,
      "prior_history_bytes_needed":0,"shared_pool_bytes":len(blob),
      "synthetic_domains_not_real_world_generalization":True,"original_neural_weights_updated":False,
      "promotion":"NONE_AUTOMATIC"}
    (W/"RELATIONSHIP-ABLATION.json").write_text(json.dumps(result,sort_keys=True)+"\n")
    print("WR_RELATIONSHIP_ABLATION|"+json.dumps(result,sort_keys=True),flush=True)
if __name__=="__main__":main()
