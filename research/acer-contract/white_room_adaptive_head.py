#!/usr/bin/env python3
"""Train a small integer neural-family ranking head on measured trial outcomes.
Original checkpoint weights remain immutable. Fixed and adaptive heads share
features, initial state, trial budgets and admission rule. Freeze the head
before synthetic-domain transfer; reset the catalog and feedback state.
"""
import hashlib,json,struct
from white_room_resume import W,POOL_SHA,play,freeze,rank,update,measure,sha
from white_room_relationship_ablation import PIN,datasets
from white_room_neural_resume import score_families

def features(families):
    names=sorted(families)
    columns=[]
    for name in names:
        sums=[0]*512
        for v in families[name]:
            order=sorted(range(512),key=lambda i:(-v[i],i))
            for j,i in enumerate(order):sums[i]+=j
        order=sorted(range(512),key=lambda i:(sums[i],i))
        col=[0]*512
        for j,i in enumerate(order):col[i]=511-j
        columns.append(col)
    return names,list(zip(*columns))

def dot(w,x):return sum(a*b for a,b in zip(w,x))
def fit(w,feat,trials):
    # One fixed-order pairwise perceptron pass, using only measured gains.
    w=list(w);mistakes=0
    for i,g in sorted(trials):
        for j,h in sorted(trials):
            if g<=h:continue
            delta=[a-b for a,b in zip(feat[i],feat[j])]
            if dot(w,delta)<=0:
                w=[max(-4096,min(4096,a+(1 if d>0 else -1 if d<0 else 0))) for a,d in zip(w,delta)]
                mistakes+=1
    return w,mistakes

def seal(w,binding):
    assert all(-4096<=x<=4096 for x in w)
    b=b"WRHEAD01"+binding+struct.pack("<H",len(w))+struct.pack("<"+"h"*len(w),*w)
    return b+hashlib.sha256(b).digest()
def open_head(b,binding,k):
    assert len(b)==74+2*k and b[:8]==b"WRHEAD01"
    assert b[8:40]==binding and struct.unpack_from("<H",b,40)==(k,)
    assert hashlib.sha256(b[:-32]).digest()==b[-32:]
    w=list(struct.unpack_from("<"+"h"*k,b,42))
    assert seal(w,binding)==b
    return w

def main():
    blob=(W/"IX.bin").read_bytes();assert sha(blob)==POOL_SHA
    pool=list(struct.iter_unpack("<HH",blob[44:2092]));assert len(pool)==512
    glyph=(W/"FROZEN-MERGES.bin").read_bytes();assert hashlib.sha256(glyph).digest()==blob[8:40]
    exp=[bytes([i]) for i in range(256)]
    for a,b in struct.iter_unpack("<HH",glyph[8:]):exp.append(exp[a]+exp[b])
    lengths=list(map(len,exp));assert len(exp)==1024
    families,excluded=score_families(pool,exp);names,feat=features(families)
    k=len(names);assert k>0
    binding=hashlib.sha256(blob+json.dumps([names,feat],separators=(",",":")).encode()).digest()
    arm="feedback";snapshot=(W/"RESUME-feedback-12.bin").read_bytes();assert sha(snapshot)==PIN[arm]
    data=datasets();assert len({sha(x) for batches in data.values() for _,x in batches})==8
    initial=[1]*k;trained=initial[:];exact=0;report={};replays=0
    for domain,batches in data.items():
        assert domain in ("wiki","code","table")
        states={a:play(snapshot,blob,arm) for a in ("fixed","adaptive")}
        heads={"fixed":initial[:],"adaptive":trained[:]}
        rows=[]
        for label,payload in batches:
            base,_=measure(blob,[],payload);exact+=1
            row={"batch":label,"source_sha256":sha(payload)}
            for name,s in states.items():
                w=heads[name]
                g=rank(pool,lengths,s["tried"],s["stats"],arm,s["round"]+1)
                ids=[i for i in range(512) if i not in s["tried"] and i not in g[1:]]
                anchor=min(ids,key=lambda i:(-dot(w,feat[i]),i))
                chosen=[anchor,*g[1:]];assert len(set(chosen))==4
                before,_=measure(blob,s["ids"],payload);exact+=1
                costs=[]
                for i in chosen:
                    c,h=measure(blob,s["ids"]+[i],payload);exact+=1
                    costs.append((c,i,h))
                good=[t for t in costs if t[0]<before];win=min(good) if good else None
                trials=[(i,before-c) for c,i,_ in costs]
                update(s,pool,trials,win[1] if win else None)
                new,mistakes=fit(w,feat,trials) if name=="adaptive" and domain=="wiki" else (w[:],0)
                saved=seal(new,binding);heads[name]=open_head(saved,binding,k);assert heads[name]==new
                state=freeze(s,blob,arm);assert play(state,blob,arm)==s;replays+=1
                row[name]={"prior_gain":base-before,"post_gain":base-(win[0] if win else before),
                  "chosen":chosen,"trial_receipts":costs,"weights_before":w,"weights_after":new,
                  "pairwise_updates":mistakes,"head_sha256":sha(saved),"state_sha256":sha(state)}
            if not rows:
                assert row["fixed"]["prior_gain"]==row["adaptive"]["prior_gain"]
                if domain=="wiki":assert row["fixed"]["chosen"]==row["adaptive"]["chosen"]
            rows.append(row)
        if domain=="wiki":
            trained=heads["adaptive"][:]
            (W/"ADAPTIVE-HEAD.bin").write_bytes(seal(trained,binding))
        else:assert heads["adaptive"]==trained
        sums={name:sum(r[name]["prior_gain"] for r in rows) for name in states}
        report[domain]={"trajectory":rows,"prior_gain":sums,"adaptive_minus_fixed":sums["adaptive"]-sums["fixed"],
          "head_frozen_for_domain":domain!="wiki"}
    assert exact==88 and replays==16
    b=(W/"ADAPTIVE-HEAD.bin").read_bytes();assert open_head(b,binding,k)==trained
    rejected=0
    for offset in (0,8,40,42,len(b)-1):
        bad=bytearray(b);bad[offset]^=1
        try:open_head(bad,binding,k)
        except AssertionError:rejected+=1
        else:raise AssertionError("corrupt head accepted")
    result={"scope":"INTEGER_PAIRWISE_NEURAL_FAMILY_HEAD_ON_ACTUAL_CODEC_TRIAL_GAINS",
      "families":names,"excluded":excluded,"initial_weights":initial,"trained_weights":trained,
      "head_bytes":len(b),"head_sha256":sha(b),"feature_binding_sha256":binding.hex(),
      "exact_replays":exact,"state_and_head_replays":replays,"corruption_rejected":rejected,
      "domains":report,"original_checkpoint_weights_updated":False,"training_domain":"wiki",
      "transfer_domains":"SYNTHETIC_ONLY","samples_reused_from_prior_benchmarks":True,
      "promotion":"NONE_AUTOMATIC"}
    (W/"ADAPTIVE-HEAD.json").write_text(json.dumps(result,sort_keys=True)+"\n")
    print("ADAPTIVE_HEAD|"+json.dumps(result,sort_keys=True),flush=True)
if __name__=="__main__":main()
