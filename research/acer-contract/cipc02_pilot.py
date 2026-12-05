#!/usr/bin/env python3
"""CIPC-02 phase 2: native live GNN/FNN/Quant8 candidate discovery pilot.
Equal eight-frame exposure, distinct held-out source blocks, frozen final bank
only. Existing ranking weights and initial bank shared; no weight retraining.
"""
import json,os,pathlib,struct,subprocess,tempfile
import wide_live_learning as wl
import shared_recursive_ranking as sr
import paged_address_capacity as pc
from transfer_learning import W,sha,require,read_tar,tarwrite
FRAME=wl.FRAME
P=pathlib.Path
def dump(p,x):p.write_text(json.dumps(x,sort_keys=True)+"\n")
def joint(a,b):
    require(len(a)==len(b)==8*FRAME)
    return b"".join(x[i*FRAME:(i+1)*FRAME] for i in range(4) for x in (a,b))
def main():
    p=P("previous");c=json.loads((p/"CAPSULE.json").read_text());require(c["sha256"]==sr.CAP)
    old=read_tar(p/"CAPSULE.tar",c["sha256"],c["members"])
    g=old["glyph.bin"];initial=old["cumulative_cold.bank"];require(sha(initial)==sr.PIN)
    src=P("core");samples={name:(src/(name+"-sample.bin")).read_bytes() for name in ("w-train","a-train","w-test","a-test")}
    require(all(len(v)>0 for v in samples.values()))
    def exposure(x):return (x*((8*FRAME+len(x)-1)//len(x)))[:8*FRAME]
    w,a=exposure(samples["w-train"]),exposure(samples["a-train"])
    train={"W":w,"A":a,"WA":joint(w,a)}
    test={"W":samples["w-test"],"A":samples["a-test"],"WA":samples["w-test"]+samples["a-test"]}
    require(all(sha(x)!=sha(y) for x in train.values() for y in test.values()))
    out=P("pilot-result");out.mkdir()
    decoder=(W/"ix-wide-pack").resolve();exe=(W/"ix-wide-live").resolve()
    worker=str(P(wl.lr.__file__).resolve())
    rows=[];banks={"control":initial};learn={}
    with tempfile.TemporaryDirectory() as t:
        root=P(t);glyph=root/"glyph.bin";glyph.write_bytes(g)
        ini=root/"initial.bank";ini.write_bytes(initial)
        for name,raw in train.items():
            dest=root/name
            env=dict(os.environ,LIVE_BANK_COST="delta");env.pop("WIDE_PREFIX",None)
            z=subprocess.run([str(exe),"live-learn",str(glyph),str(ini),str(dest),worker,"bitmap","hybrid"],input=raw,capture_output=True,check=True,env=env)
            paths=sorted(dest.glob("bank-*.bin"));blobs=[p.read_bytes() for p in paths]
            require(blobs and blobs[0]==initial)
            arc=(dest/"stream.bin").read_bytes()
            final,rounds=wl.lr.check_live(z.stdout.splitlines(),"hybrid",arc,raw,blobs)
            packed=(dest/"banks.pack").read_bytes()
            require(wl.dt.reference(g,blobs)[0]==packed)
            decoded,_,rec=pc.call(decoder,["wide-decode",str(glyph),"staged",*map(str,paths)],arc)
            require(decoded==raw and rec["state_sha256"]==final["state_sha256"])
            banks[name]=blobs[-1]
            learn[name]={"final":final,"bank_sha256":sha(banks[name]),"train_sha256":sha(raw),"train_bytes":len(raw)}
        for name,bank in banks.items():
            b=root/(name+".bank");b.write_bytes(bank)
            (out/(name+".bank")).write_bytes(bank)
            for domain,raw in test.items():
                sc=root/"schedule.bin"
                sc.write_bytes(b"".join(struct.pack("<IBB",len(raw[i:i+FRAME]),0,1) for i in range(0,len(raw),FRAME)))
                arc,epochs,rec=pc.call(decoder,["wide-encode",str(glyph),"staged","continuous",str(sc),str(b)],raw)
                decoded,de,dr=pc.call(decoder,["wide-decode",str(glyph),"staged",str(b)],arc)
                expected=dict(rec);expected["phase"]="decode"
                require(decoded==raw and de==epochs and dr==expected)
                members={"ix":decoder.read_bytes(),"glyph.bin":g,"bank.bin":bank,"stream.bin":arc}
                meta={"name":name,"domain":domain,"raw_sha256":sha(raw),"raw_bytes":len(raw),"members":{k:sha(v) for k,v in members.items()}}
                members["MANIFEST.json"]=(json.dumps(meta,sort_keys=True)+"\n").encode()
                pkg=out/(name+"-"+domain+".tar");tarwrite(pkg,members)
                row={"stack":name,"domain":domain,"raw_bytes":len(raw),"raw_sha256":sha(raw),"archive_bytes":len(arc),"bank_bytes":len(bank),"package_bytes":pkg.stat().st_size,"package_sha256":sha(pkg.read_bytes()),"exact":True}
                rows.append(row);print("CIPC_PILOT|"+json.dumps(row,sort_keys=True),flush=True)
    gains={}
    for domain in test:
        d={r["stack"]:r["package_bytes"] for r in rows if r["domain"]==domain}
        gains[domain]=min(d["W"],d["A"])-d["WA"]
    dump(out/"CIPC-PILOT.json",{"scope":"BOUNDED_NATIVE_LIVE_LEARNING","train_bytes_per_arm":8*FRAME,"unique_source_sample_bytes":{k:len(v) for k,v in samples.items()},"short_training_sample_repeated":len(samples["a-train"])<8*FRAME,"shared_pretrained_prior":True,"weights_retrained":False,"learning":learn,"rows":rows,"joint_gain_bytes":gains,"status":"PASS"})
if __name__=="__main__":main()
