#!/usr/bin/env python3
"""Predictive-state sufficiency and actual continued learning after restart.
Full original HBP history is preserved separately, never inferred from this
summary. Python is the experimental state/receipt harness; original integer
Rust IX and G3 executables perform coding and projection.
"""
import hashlib,json,pathlib,struct,subprocess
from white_room_compact import unpack,parse,bank
from g3_nine_exposures import sha
W=pathlib.Path("work")
POOL_SHA="aad8370f66540c88d5a788a51c3104d2e0f9be106ff39f710a42acdcb2782877"
MEM_SHA="05ea23398a0c5b801e547a3914148b120cccccd2a6d46ba2db262f1cbda3bbf4"
ARMS=("feedback","feedback_length")
def empty():return {"round":0,"tried":set(),"ids":[],"stats":{}}
def update(s,pool,trials,winner):
    assert len(trials)==4 and len(set(i for i,_ in trials))==4
    for i,g in trials:
        assert 0<=i<512 and i not in s["tried"]
        s["tried"].add(i)
        for x in set(pool[i]):
            total,count=s["stats"].get(x,(0,0))
            s["stats"][x]=(total+g,count+1)
    if winner is not None:
        assert winner in [i for i,g in trials if g>0]
        s["ids"].append(winner)
    s["round"]+=1
def freeze(s,pool_blob,arm):
    b=bytearray(b"WRPRED01"+bytes.fromhex(sha(pool_blob)))
    b.extend(struct.pack("<BBHH",ARMS.index(arm),s["round"],len(s["ids"]),len(s["stats"])))
    bitmap=sum(1<<i for i in s["tried"])
    b.extend(bitmap.to_bytes(64,"little"))
    for i in s["ids"]:b.extend(struct.pack("<H",i))
    for i,(total,count) in sorted(s["stats"].items()):b.extend(struct.pack("<HqH",i,total,count))
    return bytes(b)+hashlib.sha256(b).digest()
def play(b,pool_blob,arm):
    assert len(b)>=142 and hashlib.sha256(b[:-32]).digest()==b[-32:]
    assert b[:8]==b"WRPRED01" and b[8:40]==bytes.fromhex(sha(pool_blob))
    aid,r,ni,ns=struct.unpack_from("<BBHH",b,40)
    assert aid==ARMS.index(arm) and r<=128 and ni<=r and ns<=1024
    assert len(b)==142+2*ni+12*ns
    bits=int.from_bytes(b[46:110],"little")
    s={"round":r,"tried":{i for i in range(512) if bits>>i&1},"ids":[],"stats":{}}
    assert len(s["tried"])==4*r
    pos=110
    for _ in range(ni):
        i=struct.unpack_from("<H",b,pos)[0];pos+=2
        assert i in s["tried"] and i not in s["ids"];s["ids"].append(i)
    last=-1
    for _ in range(ns):
        i,t,c=struct.unpack_from("<HqH",b,pos);pos+=12
        assert last<i<1024 and 0<c<=4*r
        last=i;s["stats"][i]=(t,c)
    pool=list(struct.iter_unpack("<HH",pool_blob[44:2092]))
    counts={}
    for i in s["tried"]:
        for x in set(pool[i]):counts[x]=counts.get(x,0)+1
    assert counts=={i:c for i,(_,c) in s["stats"].items()}
    assert freeze(s,pool_blob,arm)==b
    return s
def rank(pool,lengths,tried,stats,arm,exposure):
    a=[i for i in range(512) if i not in tried]
    req="".join(" ".join(map(str,[i+1,*pool[i],0,4,1,0,exposure,0]))+"\n" for i in a)
    out=subprocess.run(["./g3-grid"],input=req,text=True,capture_output=True,check=True).stdout.splitlines()
    assert len(out)==len(a);g=dict(zip(a,map(int,out)))
    order=sorted(a,key=lambda i:(-g[i],i))
    if not tried:return order[:4]
    def prior(i):return sum(1024*stats.get(x,(0,0))[0]//(stats.get(x,(0,0))[1]+2) for x in set(pool[i]))
    size=lambda i:sum(lengths[x] for x in pool[i])
    if arm=="feedback_length":
        learned=sorted(a,key=lambda i:(-prior(i),-size(i),-g[i],i))
        anchor=[order[0],next(i for i in sorted(a,key=lambda i:(-size(i),i)) if i!=order[0])]
    else:
        learned=sorted(a,key=lambda i:(-prior(i),-g[i],i));anchor=[order[0]]
    return anchor+[i for i in learned if i not in anchor][:4-len(anchor)]
def reference(history,pool):
    # Independent full-history recomputation, not incremental state update.
    endpoints={x for i,_ in history for x in pool[i]}
    return {x:(sum(g for i,g in history if x in pool[i]),sum(1 for i,_ in history if x in pool[i])) for x in endpoints}
def measure(pool_blob,ids,data):
    b=bank(pool_blob,ids);p=W/"resume-candidate.bin";p.write_bytes(b)
    args=[str(W/"ix"),"encode",str(W/"FROZEN-MERGES.bin"),str(p)]
    e=subprocess.run(args,input=data,capture_output=True,check=True)
    d=subprocess.run([args[0],"decode",*args[2:]],input=e.stdout,capture_output=True,check=True)
    assert d.stdout==data and e.stderr.replace(b"phase=encode",b"phase=decode")==d.stderr
    return len(e.stdout)+len(b),sha(e.stdout)
def main():
    pool_blob=(W/"IX.bin").read_bytes();assert sha(pool_blob)==POOL_SHA
    pool=list(struct.iter_unpack("<HH",pool_blob[44:2092]));assert len(pool)==512
    glyph=(W/"FROZEN-MERGES.bin").read_bytes();assert hashlib.sha256(glyph).digest()==pool_blob[8:40]
    lengths=[1]*256
    for a,b in struct.iter_unpack("<HH",glyph[8:]):lengths.append(lengths[a]+lengths[b])
    mem=(W/"WR-COMPACT.bin").read_bytes();assert sha(mem)==MEM_SHA
    old=unpack(mem);report={};checks=0;tamper=0;exact=0
    for arm in ARMS:
        ledger,frozen=old[arm];rows=parse(ledger);s=empty();history=[]
        for e in range(9):
            ts=[r for _,r in rows[5*e:5*e+4]];fr=rows[5*e+4][1]
            chosen=[int(t["candidate"]) for t in ts]
            assert rank(pool,lengths,s["tried"],s["stats"],arm,e+1)==chosen
            assert rank(pool,lengths,{i for i,_ in history},reference(history,pool),arm,e+1)==chosen
            trials=[(int(t["candidate"]),int(t["gain"])) for t in ts]
            winner=None if fr["winner"]=="none" else int(fr["winner"])
            update(s,pool,trials,winner);history.extend(trials)
            assert s["stats"]==reference(history,pool)
            s=play(freeze(s,pool_blob,arm),pool_blob,arm);checks+=1
        assert bank(pool_blob,s["ids"])==frozen
        initial=freeze(s,pool_blob,arm);(W/f"RESUME-{arm}-9.bin").write_bytes(initial)
        for offset in (0,8,40,46,len(initial)-1):
            bad=bytearray(initial);bad[offset]^=1
            try:play(bad,pool_blob,arm)
            except AssertionError:tamper+=1
            else:raise AssertionError("corruption accepted")
        # Reset from predictive state; reference history is used ONLY as a
        # shadow verifier and is never read by the resumed selection path.
        del s;s=play((W/f"RESUME-{arm}-9.bin").read_bytes(),pool_blob,arm)
        cold=empty();trajectory=[];initial_ids=s["ids"][:]
        for e,part in enumerate((9,10,11),10):
            data=(W/f"stream-{part:02}.bin").read_bytes();assert len(data)==1000000
            base,_=measure(pool_blob,[],data);exact+=1
            record={"part":part,"source_sha256":sha(data)}
            for name,state in (("resumed",s),("cold",cold)):
                chosen=rank(pool,lengths,state["tried"],state["stats"],arm,e)
                if name=="resumed":
                    expected=rank(pool,lengths,{i for i,_ in history},reference(history,pool),arm,e)
                    assert chosen==expected;checks+=1
                before,_=measure(pool_blob,state["ids"],data);exact+=1
                costs=[]
                for i in chosen:
                    cost,digest=measure(pool_blob,state["ids"]+[i],data);exact+=1
                    costs.append((cost,i,digest))
                good=[x for x in costs if x[0]<before];win=min(good) if good else None
                trials=[(i,before-cost) for cost,i,_ in costs]
                update(state,pool,trials,win[1] if win else None)
                if name=="resumed":
                    history.extend(trials);assert state["stats"]==reference(history,pool)
                snap=freeze(state,pool_blob,arm);assert play(snap,pool_blob,arm)==state
                record[name]={"prior_gain":base-before,"post_gain":base-(win[0] if win else before),
                   "chosen":chosen,"trials":costs,"winner":win[1] if win else None,
                   "state_bytes":len(snap),"state_sha256":sha(snap)}
            trajectory.append(record)
        final=freeze(s,pool_blob,arm);(W/f"RESUME-{arm}-12.bin").write_bytes(final)
        (W/f"RESUME-{arm}-12-catalog.bin").write_bytes(bank(pool_blob,s["ids"]))
        report[arm]={"initial_state_bytes":len(initial),"initial_state_sha256":sha(initial),
          "initial_ledger_bytes":len(ledger),"initial_ids":initial_ids,"final_ids":s["ids"],
          "final_state_bytes":len(final),"cold_final_ids":cold["ids"],"trajectory":trajectory,
          "resumed_prior_gain":sum(r["resumed"]["prior_gain"] for r in trajectory),
          "cold_prior_gain":sum(r["cold"]["prior_gain"] for r in trajectory)}
    result={"scope":"EXACT_PREDICTIVE_SUFFICIENT_STATE_FOR_TWO_FIXED_RANKERS","arms":report,
      "ranking_reference_checks":checks,"corruption_rejected":tamper,"exact_codec_replays":exact,
      "shared_pool_bytes":len(pool_blob),"state_harness_source_bytes":pathlib.Path(__file__).stat().st_size,
      "old_ledger_needed_for_resume":0,"full_evidence_retained_separately":True,
      "new_batches_not_previously_used_by_PR48":True,"unseen_corpus_generalization":"NOT_CLAIMED",
      "neural_weight_update":"NOT_RUN"}
    (W/"RESUME-FINAL.json").write_text(json.dumps(result,sort_keys=True)+"\n")
    print("WR_RESUME|"+json.dumps(result,sort_keys=True),flush=True)
if __name__=="__main__":main()
