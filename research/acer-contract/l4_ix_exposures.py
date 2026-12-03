#!/usr/bin/env python3
"""Original Q16 L4 v1/v2 inference for IX candidate selection.
Frozen checkpoint inference only; no claim of original compression training.
Digest features are derived from actual frozen glyph expansions.
"""
import hashlib
import json
import pathlib
import struct
import subprocess
import sys
from g3_nine_exposures import bank_for,sha,emit
from four_plane_ix_exposures import fingerprint

W=pathlib.Path("work")
SAMPLE=1_000_000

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
    glyph=(W/"FROZEN-MERGES.bin").read_bytes()
    assert glyph[:8]==b"ACERGM01" and len(glyph)==3080
    exp=[bytes([i]) for i in range(256)]
    for a,b in struct.iter_unpack("<HH",glyph[8:]):
        assert max(a,b)<len(exp)
        exp.append(exp[a]+exp[b])
    assert len(exp)==1024
    empty=bank_for(header,[])
    assert empty==(W/"IX-CONTROL.bin").read_bytes()
    # Match the original two-node digest feature layout, with glyph expansion
    # digests rather than a source-window digest or a fabricated model score.
    data="".join(sha(exp[a])+" "+sha(exp[b])+"\n" for a,b in pool)
    cmd=["./l4-ix-rank",str(W/"weights/gslgnn_w9_3_seq47.pt.q16"),str(W/"weights/gslgnn_w9_3_seq47_v2.pt.q16")]
    scores=subprocess.run(cmd,input=data,text=True,capture_output=True,check=True).stdout.splitlines()
    assert scores==subprocess.run(cmd,input=data,text=True,capture_output=True,check=True).stdout.splitlines()
    neural=[tuple(map(int,row.split())) for row in scores]
    assert len(neural)==512 and all(len(r)==2 for r in neural)

    def measure(bank,data):
        p=W/"l4-candidate.bin"
        p.write_bytes(bank)
        cmd=[str(W/"ix"),"encode",str(W/"FROZEN-MERGES.bin"),str(p)]
        e=subprocess.run(cmd,input=data,capture_output=True,check=True)
        d=subprocess.run([cmd[0],"decode",*cmd[2:]],input=e.stdout,capture_output=True,check=True)
        assert d.stdout==data
        assert e.stderr.replace(b"phase=encode",b"phase=decode")==d.stderr
        return len(e.stdout)+len(bank)

    def ordered(ids,values):
        return sorted(ids,key=lambda i:(-values[i],i))

    base=measure(empty,train)
    hold_base=[measure(empty,b) for b in held]
    seed=fingerprint([1]*8)
    report={}
    for arm in ("frequency","sha_control","g3","four_rank","l4_v1","l4_v2","hybrid"):
        accepted=[]
        tried=set()
        trajectory=[]
        cost=base
        for exposure in range(1,10):
            ids=[i for i in range(512) if i not in tried]
            vectors=[[i+1,pool[i][0],pool[i][1],0,4,1,0,exposure] for i in ids]
            request="".join(" ".join(map(str,v))+" "+fingerprint(v)+" "+seed+"\n" for v in vectors)
            raw=subprocess.run(["./four-plane-grid"],input=request,text=True,capture_output=True,check=True).stdout.splitlines()
            assert len(raw)==len(ids)
            sig={i:tuple(map(int,line.split()[:3])) for i,line in zip(ids,raw)}
            g3={i:sig[i][2] for i in ids}
            four={i:sum(sig[i][:2])+min(10000,sig[i][2]) for i in ids}
            v1={i:neural[i][0] for i in ids}
            v2={i:neural[i][1] for i in ids}
            if arm=="frequency": rank=ids
            elif arm=="sha_control": rank=sorted(ids,key=lambda i:(sha(b"IX-control-v1"+struct.pack("<HH",*pool[i])),i))
            elif arm=="g3": rank=ordered(ids,g3)
            elif arm=="four_rank": rank=ordered(ids,four)
            elif arm=="l4_v1": rank=ordered(ids,v1)
            elif arm=="l4_v2": rank=ordered(ids,v2)
            else:
                rank_sum={i:0 for i in ids}
                for vals in (four,v1,v2):
                    for pos,i in enumerate(ordered(ids,vals)):rank_sum[i]+=pos
                rank=sorted(ids,key=lambda i:(rank_sum[i],i))
            profitable=[]
            for i in rank[:4]:
                tried.add(i)
                candidate=bank_for(header,[pool[j] for j in accepted+[i]])
                new=measure(candidate,train)
                gain=cost-new
                if gain>0:profitable.append((new,i))
                emit("L4_IX_TRIAL",{"arm":arm,"exposure":exposure,"candidate":i,"gain":gain,
                     "l4_v1_q":v1[i],"l4_v2_q":v2[i],"g3_q":g3[i],"exact":True})
            if profitable:
                cost,i=min(profitable)
                accepted.append(i)
            trajectory.append({"exposure":exposure,"train_cost":cost,"accepted":len(accepted)})
        frozen=bank_for(header,[pool[j] for j in accepted])
        (W/("L4-IX-"+arm+".bin")).write_bytes(frozen)
        assert measure(frozen,train)==cost
        hold_cost=[measure(frozen,b) for b in held]
        report[arm]={"accepted":accepted,"trials":len(tried),"bank_bytes":len(frozen),
          "bank_sha256":sha(frozen),"train_gain":base-cost,"holdout_gains":[a-b for a,b in zip(hold_base,hold_cost)],
          "holdout_exact":3,"trajectory":trajectory}
    result={"scope":"ORIGINAL_FROZEN_L4_Q16_EXPERIMENTAL_IX_MAPPING","arms":report,
      "training_sha256":sha(train),"heldout_sha256":[sha(b) for b in held],
      "training_bytes":SAMPLE,"heldout_bytes":3*SAMPLE,"exposures":9,"candidate_budget":4,
      "l4_score_unique":[len({r[j] for r in neural}) for j in range(2)],
      "model_training":"NOT_RUN","original_pytorch_parity":"NOT_RUN",
      "decoder_model_required":0,"decoder_seed_bytes":0,"score_bank_encoder_only":True}
    (W/"L4-IX-EXPOSURE.json").write_text(json.dumps(result,sort_keys=True)+"\n")
    emit("L4_IX_FINAL",result)

if __name__=="__main__":main()
