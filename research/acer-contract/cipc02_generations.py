#!/usr/bin/env python3
"""Native learner across four generations, inherited exact catalog prefixes.
Compare W, A, interleaved WA, blocked WA with identical exposure budgets.
No holdout selection. The accepted native encoder/decoder are unchanged.
"""
import json,os,pathlib,struct,subprocess,tempfile
import wide_live_learning as wl
import shared_recursive_ranking as sr
import paged_address_capacity as pc
from transfer_learning import W,sha,require,read_tar,tarwrite
P=pathlib.Path
F=wl.FRAME
G=4
src=P("gen-core")
m=json.loads((src/"INPUT.json").read_text())
require(m["generations"]==G and m["frame"]==F)
data={n:(src/n).read_bytes() for n in m["samples"]}
require(all(len(b)==8*F and sha(b)==m["samples"][n] for n,b in data.items()))
p=P("previous");c=json.loads((p/"CAPSULE.json").read_text());require(c["sha256"]==sr.CAP)
old=read_tar(p/"CAPSULE.tar",c["sha256"],c["members"])
glyph=old["glyph.bin"];initial=old["cumulative_cold.bank"];require(sha(initial)==sr.PIN)
arms=("W","A","WA-interleaved","WA-blocked")
out=P("gen-result");out.mkdir()
decoder=(W/"ix-wide-pack").resolve();exe=(W/"ix-wide-live").resolve()
worker=str(P(wl.lr.__file__).resolve())
banks={k:initial for k in arms};history={k:[] for k in arms}
test={"W":data["W-test.bin"],"A":data["A-test.bin"],"WA":data["W-test.bin"]+data["A-test.bin"]}
rows=[]
with tempfile.TemporaryDirectory() as t:
    root=P(t);gp=root/"glyph.bin";gp.write_bytes(glyph)
    for g in range(G):
        w,a=data[f"W-{g}.bin"],data[f"A-{g}.bin"]
        inputs={"W":w,"A":a,"WA-interleaved":b"".join(x[i*F:(i+1)*F] for i in range(4) for x in (w,a)),
                "WA-blocked":w[:4*F]+a[:4*F]}
        # Alternate the blocked source order to avoid systematic first/last-source bias.
        if g%2:inputs["WA-blocked"]=a[:4*F]+w[:4*F]
        for name,raw in inputs.items():
            require(len(raw)==8*F and all(sha(raw)!=sha(b) for b in test.values()))
            ini=root/"initial.bank";ini.write_bytes(banks[name])
            dest=root/f"{name}-{g}"
            env=dict(os.environ,LIVE_BANK_COST="delta");env.pop("WIDE_PREFIX",None)
            z=subprocess.run([str(exe),"live-learn",str(gp),str(ini),str(dest),worker,"bitmap","hybrid"],input=raw,capture_output=True,check=True,env=env)
            paths=sorted(dest.glob("bank-*.bin"));blobs=[p.read_bytes() for p in paths];require(blobs and blobs[0]==banks[name])
            arc=(dest/"stream.bin").read_bytes()
            final,rounds=wl.lr.check_live(z.stdout.splitlines(),"hybrid",arc,raw,blobs)
            require(wl.dt.reference(glyph,blobs)[0]==(dest/"banks.pack").read_bytes())
            back,_,receipt=pc.call(decoder,["wide-decode",str(gp),"staged",*map(str,paths)],arc)
            require(back==raw and receipt["state_sha256"]==final["state_sha256"])
            before=wl.rc.parse(glyph,banks[name]);after=wl.rc.parse(glyph,blobs[-1])
            require(after[:len(before)]==before and len(after)-len(before)==int(final["admissions"]))
            oldhash=sha(banks[name]);banks[name]=blobs[-1]
            record={"generation":g+1,"input_sha256":sha(raw),"input_bytes":len(raw),"parent_sha256":oldhash,"bank_sha256":sha(banks[name]),"bank_bytes":len(banks[name]),"admissions":int(final["admissions"]),"trials":int(final["trials"]),"persistent_prefix":True}
            history[name].append(record);(out/f"{name}-g{g+1}.bank").write_bytes(banks[name])
            print("GEN_LEARN|"+json.dumps({"stack":name,**record},sort_keys=True),flush=True)
    for name,bank in {"control":initial,**banks}.items():
        bp=root/"bank.bin";bp.write_bytes(bank)
        for domain,raw in test.items():
            sc=root/"schedule.bin";sc.write_bytes(b"".join(struct.pack("<IBB",len(raw[i:i+F]),0,1) for i in range(0,len(raw),F)))
            arc,epochs,rec=pc.call(decoder,["wide-encode",str(gp),"staged","continuous",str(sc),str(bp)],raw)
            back,de,dr=pc.call(decoder,["wide-decode",str(gp),"staged",str(bp)],arc)
            expect=dict(rec);expect["phase"]="decode";require(back==raw and de==epochs and dr==expect)
            members={"ix":decoder.read_bytes(),"glyph.bin":glyph,"bank.bin":bank,"stream.bin":arc}
            meta={"name":name,"domain":domain,"raw_sha256":sha(raw),"raw_bytes":len(raw),"members":{k:sha(v) for k,v in members.items()}}
            members["MANIFEST.json"]=(json.dumps(meta,sort_keys=True)+"\n").encode()
            pkg=out/f"{name}-{domain}.tar";tarwrite(pkg,members)
            row={"stack":name,"domain":domain,"raw_bytes":len(raw),"raw_sha256":sha(raw),"archive_bytes":len(arc),"bank_bytes":len(bank),"logical_package_bytes":sum(map(len,members.values())),"package_bytes":pkg.stat().st_size,"package_sha256":sha(pkg.read_bytes()),"exact":True}
            rows.append(row);print("GEN_EVAL|"+json.dumps(row,sort_keys=True),flush=True)
(out/"GEN-RESULT.json").write_text(json.dumps({"scope":"FOUR_GENERATION_CATALOG_CONTINUATION","status":"PASS","predictor_reset_between_batches":True,"weights_retrained":False,"training_bytes_per_arm":G*8*F,"history":history,"rows":rows,"input_manifest_sha256":sha((src/"INPUT.json").read_bytes())},sort_keys=True,indent=2)+"\n")
