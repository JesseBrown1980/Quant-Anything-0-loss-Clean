#!/usr/bin/env python3
"""Matched nine-exposure ablation of source-derived four-plane primitives.

Experimental mapping only: synthetic IX envelope, SHA64 of six integer JL
coordinates, zero asserted authority, singleton forward paths, measured
nonpositive gain as mask flag. No legacy bus or trained FNN inference.
"""
import hashlib
import json
import math
import pathlib
import struct
import subprocess
import sys
from g3_nine_exposures import bank_for, sha, emit

W=pathlib.Path("work")
SAMPLE=1_000_000
MATRIX=[[{0:1,1:-1}.get(int(hashlib.sha256(f'revolver-10k|{r}|{c}'.encode()).hexdigest()[:12],16)%6,0) for c in range(8)] for r in range(6)]

def fingerprint(v):
    n=sum(x*x for x in v)
    p=[sum(a*b for a,b in zip(row,v)) for row in MATRIX]
    q=[(-1 if x<0 else 1)*math.isqrt(x*x*100000000//(2*n)) if n else 0 for x in p]
    return hashlib.sha256(struct.pack("<6i",*q)).hexdigest()[:16]

def main():
    train=pathlib.Path(sys.argv[1]).read_bytes()
    held=[pathlib.Path(p).read_bytes() for p in sys.argv[2:]]
    assert len(train)==SAMPLE and len(held)==3 and all(len(b)==SAMPLE for b in held)
    assert len({sha(b) for b in [train]+held})==4
    original=(W/"IX.bin").read_bytes()
    assert len(original)==4140 and struct.unpack_from("<HH",original,40)==(512,512)
    header=original[:40]
    pool=list(struct.iter_unpack("<HH",original[44:2092]))
    assert len(set(pool))==512 and all(max(p)<1024 for p in pool)
    empty=bank_for(header,[])
    assert empty==(W/"IX-CONTROL.bin").read_bytes()

    def measure(bank,data):
        p=W/"four-candidate.bin"
        p.write_bytes(bank)
        cmd=[str(W/"ix"),"encode",str(W/"FROZEN-MERGES.bin"),str(p)]
        e=subprocess.run(cmd,input=data,capture_output=True,check=True)
        d=subprocess.run([cmd[0],"decode",*cmd[2:]],input=e.stdout,capture_output=True,check=True)
        assert d.stdout==data
        assert e.stderr.replace(b"phase=encode",b"phase=decode")==d.stderr
        return len(e.stdout)+len(bank)

    seed=fingerprint([1]*8)
    base=measure(empty,train)
    held_base=[measure(empty,b) for b in held]
    report={}
    for arm in ("frequency","g3","four_rank","four_gate"):
        accepted=[]
        tried=set()
        trajectory=[]
        cost=base
        total_converged=total_mistakes=total_blocked=0
        for exposure in range(1,10):
            available=[i for i in range(512) if i not in tried]
            vectors=[[i+1,pool[i][0],pool[i][1],0,4,1,0,exposure] for i in available]
            data="".join(" ".join(map(str,v))+" "+fingerprint(v)+" "+seed+"\n" for v in vectors)
            raw=subprocess.run(["./four-plane-grid"],input=data,text=True,capture_output=True,check=True).stdout.splitlines()
            assert len(raw)==len(available)
            signals={}
            for i,line in zip(available,raw):
                e,p,g,pos,neg=line.split()
                signals[i]=(int(e),int(p),int(g),pos,neg)
            if arm=="frequency": ranked=available
            elif arm=="g3": ranked=sorted(available,key=lambda i:(-signals[i][2],i))
            else: ranked=sorted(available,key=lambda i:(-sum(signals[i][:2])-min(10000,signals[i][2]),i))
            profitable=[]
            for i in ranked[:4]:
                tried.add(i)
                candidate=bank_for(header,[pool[j] for j in accepted+[i]])
                new=measure(candidate,train)
                gain=cost-new
                e,p,g,pos,neg=signals[i]
                state=pos if gain>0 else neg
                total_converged+=state=="CONVERGED"
                total_mistakes+=state=="MISTAKE_FLAGGED"
                total_blocked+=gain>0 and state!="CONVERGED"
                allowed=gain>0 and (arm!="four_gate" or state=="CONVERGED")
                if allowed: profitable.append((new,i))
                emit("FOUR_TRIAL",{"arm":arm,"exposure":exposure,"candidate":i,"gain":gain,"g1_q":e,"g2_q":p,"g3_q":g if gain>0 else -g,"glsm":state,"allowed":allowed,"exact":True})
            if profitable:
                cost,i=min(profitable)
                accepted.append(i)
            trajectory.append({"exposure":exposure,"train_cost":cost,"accepted":len(accepted)})
        frozen=bank_for(header,[pool[j] for j in accepted])
        (W/("FOUR-"+arm+".bin")).write_bytes(frozen)
        assert measure(frozen,train)==cost
        # All selection is completed before held-out playback for this arm.
        hcost=[measure(frozen,b) for b in held]
        report[arm]={"accepted":accepted,"trials":len(tried),"bank_bytes":len(frozen),"bank_sha256":sha(frozen),"train_gain":base-cost,
                     "holdout_gains":[a-b for a,b in zip(held_base,hcost)],"holdout_exact":3,
                     "converged":total_converged,"mistake_flagged":total_mistakes,"profitable_not_converged":total_blocked,"trajectory":trajectory}
    result={"scope":"EXPERIMENTAL_FOUR_PLANE_ADAPTER_NOT_LEGACY_RUNTIME","training_sha256":sha(train),"heldout_sha256":[sha(b) for b in held],
            "training_bytes":SAMPLE,"heldout_bytes":3*SAMPLE,"exposures":9,"candidate_budget":4,"arms":report,
            "authority":"ZERO","fingerprint":"SHA64_SIGNED_JL_GRID","mask":"MEASURED_NONPOSITIVE_GAIN_PROXY","trained_fnn_inference":"NOT_RUN","decoder_seed_bytes":0}
    (W/"FOUR-EXPOSURE.json").write_text(json.dumps(result,sort_keys=True)+"\n")
    emit("FOUR_FINAL",result)

if __name__=="__main__":main()
