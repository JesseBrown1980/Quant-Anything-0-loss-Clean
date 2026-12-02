#!/usr/bin/env python3
"""Nine repeated exposures: isolated G3 ordering vs frequency ordering.

Uses the source-derived integer G3 projection, not a learned GNN, and an
explicit experimental envelope mapping, not the original quant-bus. Both
arms measure actual encoded cost with exact replay and identical budgets.
Training is the same 1 MB prefix on every exposure; a disjoint partition
sample is evaluated only after freezing. No private mask configuration.
"""
import hashlib
import json
import pathlib
import struct
import subprocess
import sys

P=pathlib.Path
W=P("work")
SAMPLE=1_000_000
ROUNDS=9
BUDGET=4

def sha(b): return hashlib.sha256(b).hexdigest()

def bank_for(header,pairs):
    return header+struct.pack("<HH",len(pairs),0)+b"".join(struct.pack("<HH",*p) for p in pairs)

def emit(tag,row):
    print(tag+"|"+json.dumps(row,sort_keys=True),flush=True)

def main():
    train=P(sys.argv[1]).read_bytes()
    held=P(sys.argv[2]).read_bytes()
    assert len(train)==len(held)==SAMPLE and sha(train)!=sha(held)
    original=(W/"IX.bin").read_bytes()
    assert original[:8]==b"ACERIX01" and len(original)==4140
    assert struct.unpack_from("<HH",original,40)==(512,512)
    header=original[:40]
    pool=list(struct.iter_unpack("<HH",original[44:44+2048]))
    assert len(set(pool))==512 and all(max(p)<1024 for p in pool)
    empty=bank_for(header,[])
    assert empty==(W/"IX-CONTROL.bin").read_bytes()

    def measure(bank,data):
        catalog=W/"candidate-g3.bin"
        catalog.write_bytes(bank)
        cmd=[str(W/"ix"),"encode",str(W/"FROZEN-MERGES.bin"),str(catalog)]
        e=subprocess.run(cmd,input=data,capture_output=True,check=True)
        d=subprocess.run([cmd[0],"decode",*cmd[2:]],input=e.stdout,capture_output=True,check=True)
        assert d.stdout==data
        assert e.stderr.replace(b"phase=encode",b"phase=decode")==d.stderr
        return len(e.stdout)+len(bank),len(e.stdout),sha(e.stdout)

    def rank_g3(indices,exposure):
        # Experimental mapping: room_id=stable candidate ordinal+1,
        # outer/inner ports=pair glyph IDs, stdout_len=two glyph IDs (4 bytes),
        # ok=1, elapsed/ts=0, job_seq=exposure. No measured byte gain input.
        rows=[[i+1,pool[i][0],pool[i][1],0,4,1,0,exposure,0] for i in indices]
        inp="".join(" ".join(map(str,row))+"\n" for row in rows)
        out=subprocess.run(["./g3-grid"],input=inp,text=True,capture_output=True,check=True).stdout.splitlines()
        assert len(out)==len(indices)
        scored=dict(zip(indices,map(int,out)))
        return sorted(indices,key=lambda i:(-scored[i],i)),scored

    base=measure(empty,train)
    arms={}
    for arm in ("frequency","g3"):
        accepted=[]
        tried=set()
        cost=base[0]
        trajectory=[]
        for exposure in range(1,ROUNDS+1):
            available=[i for i in range(len(pool)) if i not in tried]
            ranked,scores=rank_g3(available,exposure) if arm=="g3" else (available,{})
            selected=ranked[:BUDGET]
            assert len(selected)==BUDGET
            tested=[]
            for i in selected:
                b=bank_for(header,[pool[j] for j in accepted+[i]])
                measured=measure(b,train)
                tried.add(i)
                row={"arm":arm,"exposure":exposure,"candidate":i,"pair":pool[i],
                     "g3_q":scores.get(i),"cost_before":cost,"candidate_cost":measured[0],
                     "net_gain":cost-measured[0],"exact":True}
                emit("G3_EXPOSURE_TRIAL",row)
                tested.append((measured[0],i))
            best,i=min(tested)
            if best<cost:
                accepted.append(i)
                cost=best
            trajectory.append({"exposure":exposure,"cost":cost,"accepted":len(accepted)})
            emit("G3_EXPOSURE",{"arm":arm,**trajectory[-1]})
        frozen=bank_for(header,[pool[j] for j in accepted])
        (W/("G3-"+arm+".bin")).write_bytes(frozen)
        assert measure(frozen,train)[0]==cost
        arms[arm]={"accepted":accepted,"bank_bytes":len(frozen),"bank_sha256":sha(frozen),
                   "train_cost":cost,"trials":len(tried),"trajectory":trajectory}
    # Holdout never used to select or update either frozen bank.
    hold_base=measure(empty,held)
    for arm,row in arms.items():
        b=(W/("G3-"+arm+".bin")).read_bytes()
        result=measure(b,held)
        row.update({"holdout_cost":result[0],"holdout_gain":hold_base[0]-result[0],
                    "holdout_archive_sha256":result[2],"holdout_exact":True})
    report={"scope":"ISOLATED_G3_ORDERING_EXPERIMENTAL_ENVELOPE_MAPPING",
            "training_sha256":sha(train),"holdout_sha256":sha(held),
            "train_bytes":len(train),"holdout_bytes":len(held),"exposures":ROUNDS,
            "budget_per_exposure":BUDGET,"train_baseline":base[0],"holdout_baseline":hold_base[0],
            "arms":arms,"original_g1_g2_glsm_fnn":"NOT_RUN","original_runtime_parity":"NOT_RUN"}
    (W/"G3-EXPOSURE.json").write_text(json.dumps(report,sort_keys=True)+"\n")
    emit("G3_EXPOSURE_FINAL",report)

if __name__=="__main__": main()
