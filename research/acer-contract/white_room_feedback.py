#!/usr/bin/env python3
"""Compression-specific White Room adaptation, not the legacy live runtime.
Persist every trial, including mistakes. Reopen and authenticate the ledger at
each exposure. Measured coded-byte gain is the admission law, not score 0.72.
"""
import hashlib,json,pathlib,struct,subprocess,sys
from g3_nine_exposures import bank_for,sha,emit
W=pathlib.Path("work")
def verify(path):
    lines=path.read_text().splitlines()
    prev="0"*64;out=[]
    for line in lines:
        body,claimed=line.rsplit("|event_hash=",1)
        row,p=body.rsplit("|prev_event_hash=",1)
        assert p==prev and sha(body.encode())==claimed
        prev=claimed
        tag,*parts=row.split("|")
        out.append((tag,dict(v.split("=",1) for v in parts)))
    subprocess.run(["./white-room-ledger"],input=path.read_bytes(),capture_output=True,check=True)
    return out,prev
def append(path,tag,fields,prev):
    row=tag+"|"+"|".join(f"{k}={v}" for k,v in fields.items())+"|json=0"
    body=row+"|prev_event_hash="+prev
    h=sha(body.encode())
    with path.open("a") as f:f.write(body+"|event_hash="+h+"\n")
    return h
def main():
    train=pathlib.Path(sys.argv[1]).read_bytes()
    held=[pathlib.Path(p).read_bytes() for p in sys.argv[2:]]
    assert len(train)==1000000 and len(held)==3 and all(len(b)==len(train) for b in held)
    assert len({sha(b) for b in [train]+held})==4
    original=(W/"IX.bin").read_bytes();assert len(original)==4140 and original[:8]==b"ACERIX01"
    assert struct.unpack_from("<HH",original,40)==(512,512)
    pool=list(struct.iter_unpack("<HH",original[44:2092]))
    assert len(set(pool))==512 and all(max(p)<1024 for p in pool)
    def bank(ids):return bank_for(original[:40],[pool[i] for i in ids])
    empty=bank([]);assert empty==(W/"IX-CONTROL.bin").read_bytes()
    def measure(ids,data):
        b=bank(ids);path=W/"wr-candidate.bin";path.write_bytes(b)
        args=[str(W/"ix"),"encode",str(W/"FROZEN-MERGES.bin"),str(path)]
        e=subprocess.run(args,input=data,capture_output=True,check=True)
        d=subprocess.run([args[0],"decode",*args[2:]],input=e.stdout,capture_output=True,check=True)
        assert d.stdout==data and e.stderr.replace(b"phase=encode",b"phase=decode")==d.stderr
        return len(e.stdout)+len(b),sha(e.stdout)
    base,_=measure([],train);hb=[measure([],d)[0] for d in held]
    report={}
    for arm in ("frequency","g3","feedback"):
        path=W/f"WR-{arm}.hbp";assert not path.exists();path.touch()
        trajectory=[]
        for exposure in range(1,10):
            rows,prev=verify(path)
            ids=[];tried=set();cost=base;history=[]
            for tag,r in rows:
                if tag=="WR_TRIAL":
                    i=int(r["candidate"]);assert int(r["a"])==pool[i][0] and int(r["b"])==pool[i][1]
                    assert r["before"]==sha(bank(ids)) and int(r["gain"])==cost-int(r["cost"])
                    tried.add(i);history.append((i,int(r["gain"])))
                else:
                    if r["winner"]!="none":
                        i=int(r["winner"]);assert i not in ids;ids.append(i)
                    cost=int(r["cost"]);assert r["bank"]==sha(bank(ids))
            assert len(rows)==(exposure-1)*5
            available=[i for i in range(512) if i not in tried]
            vectors=[[i+1,pool[i][0],pool[i][1],0,4,1,0,exposure,0] for i in available]
            data="".join(" ".join(map(str,v))+"\n" for v in vectors)
            out=subprocess.run(["./g3-grid"],input=data,text=True,capture_output=True,check=True).stdout.splitlines()
            assert len(out)==len(available)
            g=dict(zip(available,map(int,out)))
            order=sorted(available,key=lambda i:(-g[i],i))
            if arm=="frequency":chosen=available[:4]
            elif arm=="g3" or not history:chosen=order[:4]
            else:
                totals={};counts={}
                for i,reward in history:
                    for x in set(pool[i]):
                        totals[x]=totals.get(x,0)+reward;counts[x]=counts.get(x,0)+1
                def prior(i):
                    # Signed gain evidence, smoothed toward zero. Ranking is
                    # experimental, not an original neural checkpoint update.
                    return sum(1024*totals.get(x,0)//(counts.get(x,0)+2) for x in set(pool[i]))
                learned=sorted(available,key=lambda i:(-prior(i),-g[i],i))
                chosen=[order[0]]+[i for i in learned if i!=order[0]][:3]
            assert len(set(chosen))==4
            trials=[]
            for i in chosen:
                nc,digest=measure(ids+[i],train);trials.append((nc,i,digest))
            good=[t for t in trials if t[0]<cost]
            win=min(good) if good else None
            for nc,i,digest in trials:
                verdict="KEEP" if win and i==win[1] else "COMPACT" if nc>=cost else "HOLD"
                prev=append(path,"WR_TRIAL",{"exposure":exposure,"candidate":i,"a":pool[i][0],"b":pool[i][1],
                  "before":sha(bank(ids)),"candidate_bank":sha(bank(ids+[i])),"cost":nc,"gain":cost-nc,
                  "archive_sha256":digest,"verdict":verdict},prev)
            if win:cost=win[0];ids.append(win[1])
            prev=append(path,"WR_FREEZE",{"exposure":exposure,"winner":win[1] if win else "none",
              "cost":cost,"bank":sha(bank(ids))},prev)
            verify(path)
            trajectory.append({"exposure":exposure,"train_gain":base-cost,"accepted":len(ids),"ledger_bytes":path.stat().st_size})
        final=bank(ids);(W/f"WR-{arm}.bin").write_bytes(final)
        assert measure(ids,train)[0]==cost
        gains=[a-measure(ids,b)[0] for a,b in zip(hb,held)]
        rows,_=verify(path);assert len(rows)==45
        corrupted=path.read_bytes().replace(b"|gain=",b"|gain=9",1)
        assert subprocess.run(["./white-room-ledger"],input=corrupted,capture_output=True).returncode!=0
        report[arm]={"accepted":ids,"train_gain":base-cost,"heldout_gains":gains,
          "bank_bytes":len(final),"ledger_bytes":path.stat().st_size,"ledger_sha256":sha(path.read_bytes()),
          "keep":sum(r.get("verdict")=="KEEP" for _,r in rows),
          "compact":sum(r.get("verdict")=="COMPACT" for _,r in rows),
          "hold":sum(r.get("verdict")=="HOLD" for _,r in rows),
          "exact_trials":36,"exact_holdouts":3,"trajectory":trajectory}
    result={"scope":"WHITE_ROOM_INSPIRED_PERSISTENT_GAIN_FEEDBACK_NOT_LEGACY_GULP",
      "arms":report,"train_sha256":sha(train),"holdout_sha256":[sha(b) for b in held],
      "decoder_seed_bytes":0,"decoder_ledger_required":0,"neural_retraining":"NOT_RUN",
      "ledger_cost":"RESEARCH_AND_CONTINUED_LEARNING_STATE_CHARGED_SEPARATELY"}
    (W/"WHITE-ROOM-FINAL.json").write_text(json.dumps(result,sort_keys=True)+"\n")
    emit("WHITE_ROOM_FINAL",result)
if __name__=="__main__":main()
