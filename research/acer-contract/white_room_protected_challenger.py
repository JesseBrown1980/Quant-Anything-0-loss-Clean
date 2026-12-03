#!/usr/bin/env python3
"""Preserve original inference, allow learned functions to compete.
All four policies use the same four-trial budget. No automatic promotion.
The learned head is frozen; only the ordinary White Room state updates.
"""
import hashlib,json,struct
from white_room_resume import W,POOL_SHA,play,freeze,rank,update,measure,sha
from white_room_relationship_ablation import PIN
from white_room_neural_resume import score_families
from white_room_adaptive_head import features,dot,open_head
HEAD_SHA="600f3fc8178127df2220d2693457ea6822c89569aba2146f3dda78238c9b2eab"
BINDING="2c0e14d28f922412d6bbae39adbfcfd5477ae4f3609104ac3a32f3ad0a0befa1"
N=1000000
POLICIES=("fixed_feedback","fixed_g3","fixed_challenger","challenger_only")

def synthetic(domain,batch):
    lines=[];total=0;i=0
    while total<N:
        if domain=="code":
            # Different deterministic functions from the prior head evaluation.
            if batch==0:
                line=f"fn calc_{i}(x: i32) -> i32 {{ (x - {i%113}) * {2+i%11} }}\n"
            elif batch==1:
                line=f"pub fn value_{i}(a: i64, b: i64) -> i64 {{ a + b * {1+i%19} }}\n"
            else:
                line=f"fn check_{i}(x: usize) -> bool {{ x % {2+i%17} == {i%2} }}\n"
        else:
            line=f"{batch};row_{i};unit_{(i*11)%43};{(i*i+batch*17)%65521};flag_{i%7}\n"
        b=line.encode();lines.append(b);total+=len(b);i+=1
    return b"".join(lines)[:N]

def datasets():
    wiki=[]
    for p in (17,18,19):
        raw=(W/f"stream-{p:02}.bin").read_bytes()
        assert len(raw)==2*N
        wiki.append((f"{p}-second-MB",raw[N:]))
    return {"wiki":wiki,
            "code":[(f"new-code-{i}",synthetic("code",i)) for i in range(3)],
            "table":[(f"new-table-{i}",synthetic("table",i)) for i in range(3)]}

def main():
    blob=(W/"IX.bin").read_bytes();assert sha(blob)==POOL_SHA
    pool=list(struct.iter_unpack("<HH",blob[44:2092]));assert len(pool)==512
    glyph=(W/"FROZEN-MERGES.bin").read_bytes();assert hashlib.sha256(glyph).digest()==blob[8:40]
    exp=[bytes([i]) for i in range(256)]
    for a,b in struct.iter_unpack("<HH",glyph[8:]):exp.append(exp[a]+exp[b])
    lengths=list(map(len,exp));assert len(exp)==1024
    families,excluded=score_families(pool,exp);names,feat=features(families)
    binding=hashlib.sha256(blob+json.dumps([names,feat],separators=(",",":")).encode()).digest()
    assert binding.hex()==BINDING
    head=(W/"ADAPTIVE-HEAD.bin").read_bytes();assert sha(head)==HEAD_SHA
    learned=open_head(head,binding,len(names));assert learned==[0,0,-2]
    fixed=[1]*len(names)
    arm="feedback";snapshot=(W/"RESUME-feedback-12.bin").read_bytes()
    assert sha(snapshot)==PIN[arm]
    data=datasets();assert len({sha(x) for batches in data.values() for _,x in batches})==9
    report={};exact=0;checks=0
    for domain,batches in data.items():
        states={p:play(snapshot,blob,arm) for p in POLICIES}
        rows=[]
        for label,payload in batches:
            base,_=measure(blob,[],payload);exact+=1
            row={"batch":label,"source_sha256":sha(payload)}
            for name,s in states.items():
                g=rank(pool,lengths,s["tried"],s["stats"],arm,s["round"]+1)
                fb=g[1:]
                available=[i for i in range(512) if i not in s["tried"] and i not in fb]
                anchor=min(available,key=lambda i:(-dot(fixed,feat[i]),i))
                challenger=min(available,key=lambda i:(-dot(learned,feat[i]),i))
                rival=min((i for i in available if i!=anchor),key=lambda i:(-dot(learned,feat[i]),i))
                if name=="fixed_feedback":chosen=[anchor,*fb]
                elif name=="fixed_g3":chosen=[anchor,g[0] if g[0]!=anchor else fb[2],*fb[:2]]
                elif name=="fixed_challenger":chosen=[anchor,rival,*fb[:2]]
                else:chosen=[challenger,*fb]
                assert len(set(chosen))==4 and not set(chosen)&s["tried"]
                if name!="challenger_only":assert anchor in chosen
                before,_=measure(blob,s["ids"],payload);exact+=1
                costs=[]
                for i in chosen:
                    c,h=measure(blob,s["ids"]+[i],payload);exact+=1
                    costs.append((c,i,h))
                good=[t for t in costs if t[0]<before];win=min(good) if good else None
                update(s,pool,[(i,before-c) for c,i,_ in costs],win[1] if win else None)
                snap=freeze(s,blob,arm);assert play(snap,blob,arm)==s;checks+=1
                row[name]={"prior_gain":base-before,"post_gain":base-(win[0] if win else before),
                  "chosen":chosen,"trial_receipts":costs,"winner":win[1] if win else None,
                  "protected_anchor":anchor if name!="challenger_only" else None,
                  "state_bytes":len(snap),"state_sha256":sha(snap)}
            if not rows:
                assert len({row[p]["prior_gain"] for p in POLICIES})==1
                assert len({row[p]["protected_anchor"] for p in POLICIES if p!="challenger_only"})==1
            rows.append(row)
        gains={p:sum(r[p]["prior_gain"] for r in rows) for p in POLICIES}
        report[domain]={"trajectory":rows,"prior_gain":gains,
           "protected_vs_fixed":gains["fixed_challenger"]-gains["fixed_feedback"],
           "protected_vs_g3":gains["fixed_challenger"]-gains["fixed_g3"],
           "protected_vs_unprotected":gains["fixed_challenger"]-gains["challenger_only"],
           "final_ids":{p:s["ids"] for p,s in states.items()}}
    assert exact==189 and checks==36
    result={"scope":"PROTECTED_ORIGINAL_NEURAL_ANCHOR_WITH_FROZEN_LEARNED_CHALLENGER",
      "domains":report,"families":names,"excluded":excluded,
      "exact_replays":exact,"state_replays":checks,"candidate_budget":4,
      "head_sha256":HEAD_SHA,"learned_weights":learned,
      "same_initial_snapshot":PIN[arm],"original_weights_changed":False,
      "head_updates":False,"domain_resets":True,"synthetic_transfer_only":True,
      "wiki_slices":"SECOND_MB_PARTITIONS_17_18_19","promotion":"NONE_AUTOMATIC"}
    (W/"PROTECTED-CHALLENGER.json").write_text(json.dumps(result,sort_keys=True)+"\n")
    print("PROTECTED_CHALLENGER|"+json.dumps(result,sort_keys=True),flush=True)
if __name__=="__main__":main()
