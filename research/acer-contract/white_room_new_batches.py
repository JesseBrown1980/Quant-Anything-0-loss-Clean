#!/usr/bin/env python3
"""Prequential learning on nine different Wiki10 partition prefixes.
Frozen prior bank evaluated BEFORE each batch can update it.
Final held-out partitions are not opened until every bank is frozen.
The candidate pool/base vocabulary were learned earlier from partition 00.
"""
import json,pathlib,struct,subprocess
from g3_nine_exposures import bank_for,sha,emit
from white_room_feedback import verify,append
W=pathlib.Path("work")
TRAIN=list(range(9))
HOLD=[14,15,16]
ARMS=("frequency","length","g3","feedback","feedback_length")
N=1000000

def sample(i):
    b=(W/f"stream-{i:02}.bin").read_bytes()
    assert len(b)==N
    return b

def main():
    original=(W/"IX.bin").read_bytes()
    assert original[:8]==b"ACERIX01" and len(original)==4140
    assert struct.unpack_from("<HH",original,40)==(512,512)
    pool=list(struct.iter_unpack("<HH",original[44:2092]))
    assert len(set(pool))==512 and all(max(p)<1024 for p in pool)
    glyph=(W/"FROZEN-MERGES.bin").read_bytes()
    assert glyph[:8]==b"ACERGM01" and len(glyph)==3080
    lengths=[1]*256
    for a,b in struct.iter_unpack("<HH",glyph[8:]):
        assert max(a,b)<len(lengths);lengths.append(lengths[a]+lengths[b])
    assert len(lengths)==1024
    size=[lengths[a]+lengths[b] for a,b in pool]
    def bank(ids):return bank_for(original[:40],[pool[i] for i in ids])
    assert bank([])==(W/"IX-CONTROL.bin").read_bytes()
    def measure(ids,data):
        b=bank(ids);p=W/"stream-candidate.bin";p.write_bytes(b)
        args=[str(W/"ix"),"encode",str(W/"FROZEN-MERGES.bin"),str(p)]
        e=subprocess.run(args,input=data,capture_output=True,check=True)
        d=subprocess.run([args[0],"decode",*args[2:]],input=e.stdout,capture_output=True,check=True)
        assert d.stdout==data and e.stderr.replace(b"phase=encode",b"phase=decode")==d.stderr
        return len(e.stdout)+len(b),sha(e.stdout)
    states={a:{"ids":[],"history":[],"trajectory":[]} for a in ARMS}
    hashes=[]
    for exposure,part in enumerate(TRAIN,1):
        data=sample(part);h=sha(data);assert h not in hashes;hashes.append(h)
        base,_=measure([],data)
        for arm,state in states.items():
            path=W/f"STREAM-{arm}.hbp"
            if exposure==1:assert not path.exists();path.touch()
            rows,prev=verify(path);assert len(rows)==5*(exposure-1)
            # Reconstruct the entire mutable catalog and gain history from
            # authenticated persisted records, not a source-dependent cache.
            ids=[];history=[];tried=set()
            for tag,r in rows:
                if tag=="WR_TRIAL":
                    i=int(r["candidate"]);assert r["before"]==sha(bank(ids))
                    assert i not in tried;tried.add(i)
                    history.append((i,int(r["gain"])))
                elif r["winner"]!="none":
                    ids.append(int(r["winner"]))
                    assert r["bank"]==sha(bank(ids))
                else:assert r["bank"]==sha(bank(ids))
            assert ids==state["ids"] and history==state["history"]
            before,_=measure(ids,data) # pre-update: genuinely predictive cost
            available=[i for i in range(512) if i not in tried]
            vectors=[[i+1,pool[i][0],pool[i][1],0,4,1,0,exposure,0] for i in available]
            request="".join(" ".join(map(str,row))+"\n" for row in vectors)
            out=subprocess.run(["./g3-grid"],input=request,text=True,capture_output=True,check=True).stdout.splitlines()
            assert len(out)==len(available)
            g=dict(zip(available,map(int,out)))
            order=sorted(available,key=lambda i:(-g[i],i))
            if arm=="frequency":chosen=available[:4]
            elif arm=="length":chosen=sorted(available,key=lambda i:(-size[i],i))[:4]
            elif arm=="g3" or not history:chosen=order[:4]
            else:
                totals={};counts={}
                for i,reward in history:
                    for x in set(pool[i]):
                        totals[x]=totals.get(x,0)+reward;counts[x]=counts.get(x,0)+1
                def prior(i):return sum(1024*totals.get(x,0)//(counts.get(x,0)+2) for x in set(pool[i]))
                if arm=="feedback_length":
                    learned=sorted(available,key=lambda i:(-prior(i),-size[i],-g[i],i))
                    length=next(i for i in sorted(available,key=lambda i:(-size[i],i)) if i!=order[0])
                    anchors=[order[0],length]
                else:
                    learned=sorted(available,key=lambda i:(-prior(i),-g[i],i))
                    anchors=[order[0]]
                chosen=anchors+[i for i in learned if i not in anchors][:4-len(anchors)]
            assert len(set(chosen))==4
            trials=[(*measure(ids+[i],data),i) for i in chosen]
            # Tuple layout: measured cost, archive SHA, candidate id.
            good=[t for t in trials if t[0]<before]
            win=min(good,key=lambda t:(t[0],t[2])) if good else None
            for nc,digest,i in trials:
                verdict="KEEP" if win and i==win[2] else "COMPACT" if nc>=before else "HOLD"
                prev=append(path,"WR_TRIAL",{"exposure":exposure,"part":part,"source":h,"candidate":i,
                    "a":pool[i][0],"b":pool[i][1],"before":sha(bank(ids)),"candidate_bank":sha(bank(ids+[i])),
                    "cost":nc,"gain":before-nc,"archive_sha256":digest,"verdict":verdict},prev)
                history.append((i,before-nc))
            if win:ids.append(win[2])
            after=win[0] if win else before
            prev=append(path,"WR_FREEZE",{"exposure":exposure,"part":part,"winner":win[2] if win else "none",
                "cost":after,"bank":sha(bank(ids))},prev)
            verify(path)
            state["ids"]=ids;state["history"]=history
            row={"exposure":exposure,"part":part,"prior_gain":base-before,"post_gain":base-after,
                 "accepted":len(ids),"bank_bytes":len(bank(ids)),"ledger_bytes":path.stat().st_size}
            state["trajectory"].append(row)
            emit("STREAM_EXPOSURE",{"arm":arm,**row})
    # Freeze all candidates before evaluating any of the final holdouts.
    for arm,state in states.items():
        (W/f"STREAM-{arm}.bin").write_bytes(bank(state["ids"]))
    held=[sample(i) for i in HOLD]
    hh=[sha(b) for b in held];assert len(set(hashes+hh))==12
    hb=[measure([],b)[0] for b in held]
    result={}
    for arm,state in states.items():
        ids=state["ids"];path=W/f"STREAM-{arm}.hbp"
        rows,_=verify(path);assert len(rows)==45 and len(state["history"])==36
        corrupt=path.read_bytes().replace(b"|gain=",b"|gain=9",1)
        assert subprocess.run(["./white-room-ledger"],input=corrupt,capture_output=True).returncode!=0
        gains=[a-measure(ids,b)[0] for a,b in zip(hb,held)]
        prior=sum(r["prior_gain"] for r in state["trajectory"])
        result[arm]={"accepted":ids,"prequential_gain":prior,"heldout_gains":gains,
          "bank_bytes":len(bank(ids)),"bank_sha256":sha(bank(ids)),"ledger_bytes":path.stat().st_size,
          "prequential_gain_after_ledger":prior-path.stat().st_size,
          "exact_candidate_trials":36,"exact_final_holdouts":3,"trajectory":state["trajectory"]}
    report={"scope":"NEW_BATCH_PREQUENTIAL_WHITE_ROOM_ADAPTER","training_parts":TRAIN,"training_sha256":hashes,
      "heldout_parts":HOLD,"heldout_sha256":hh,"bytes_per_part":N,"arms":result,
      "candidate_pool_origin":"PARTITION_00_FIRST_10MB","decoder_seed_bytes":0,"decoder_ledger_required":0,
      "cost_scope":"ARCHIVE_PLUS_CATALOG_PER_SAMPLE_COMMON_DECODER_AND_BASE_GLYPH_BANK_CANCEL",
      "neural_retraining":"NOT_RUN","archive_replaced":False}
    (W/"STREAM-FINAL.json").write_text(json.dumps(report,sort_keys=True)+"\n")
    emit("STREAM_FINAL",report)
if __name__=="__main__":main()
