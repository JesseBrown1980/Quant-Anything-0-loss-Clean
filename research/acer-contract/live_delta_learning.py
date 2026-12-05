#!/usr/bin/env python3
"""Matched live admission with exact incremental packed-bank price.
Retain full-bank price and no-admission controls; charge physical packages."""
import json,pathlib,struct,subprocess,sys,tempfile,tarfile
import live_recursive_admission as live
import delta_bank_transport as dp
import persistent_addresses as pa
import shared_recursive_ranking as sr
import recursive_continuous as rc
from transfer_learning import W,sha,require,read_tar,tarwrite
FRAME=live.FRAME
ARMS=("base","full-frequency","full-hybrid","frequency","hybrid")
DECODER_PIN="e156288cf91ce5c380a7a816e5f6da0428d9e156013b3c138c95c6f019125ade"
def dump(p,x):p.write_text(json.dumps(x,sort_keys=True)+"\n")
def build():
    live.build()
    s=(W/"ix-live.rs").read_text()
    def change(a,b):
        nonlocal s
        require(s.count(a)==1);s=s.replace(a,b,1)
    change('!matches!(arm,"frequency"|"hybrid"|"forced")','!matches!(arm,"frequency"|"hybrid"|"full-frequency"|"full-hybrid"|"base")')
    change('let chosen=if incumbent.levels.len()<16&&lib.exp.len()<IX_CAP{live_rank(&rows,incumbent,worker,arm)?}else{Vec::new()};',
           'let chosen=if arm!="base"&&incumbent.levels.len()<16&&lib.exp.len()<IX_CAP{live_rank(&rows,incumbent,worker,arm.strip_prefix("full-").unwrap_or(arm))?}else{Vec::new()};')
    change('let cost=payload.iter().map(Vec::len).sum::<usize>()+if pair.is_some(){old.len()+6}else{0};',
           '''let admission=if pair.is_none(){0}else if arm.starts_with("full-"){old.len()+6}else{9};
   let cost=payload.iter().map(Vec::len).sum::<usize>()+admission;''')
    change('|cost={cost}|payloads={}', '|cost={cost}|admission_bytes={admission}|payloads={}')
    # Forced-control arm removed, all choices must be strict gains.
    change('let mut winner=(0..scores.len()).min_by_key(|&i|(scores[i],i)).ok_or_else(bad)?;\n  if arm=="forced"&&round==0{if chosen.is_empty(){return Err(bad());}winner=1;}',
           'let winner=(0..scores.len()).min_by_key(|&i|(scores[i],i)).ok_or_else(bad)?;')
    (W/"ix-live-delta.rs").write_text(s)
def frame_sizes(arc):
    require(arc[:8]==b"IXAPP001" and struct.unpack_from("<I",arc,9)[0]==8)
    pos=81;sizes=[]
    for _ in range(8):
        n,k,v=struct.unpack_from("<IBB",arc,pos);require(n==FRAME and k<v)
        count,size=struct.unpack_from("<II",arc,pos+6);require(0<count<=n and size>=4)
        pos+=46+size;sizes.append(size)
    require(pos==len(arc));return sizes
def run(mode):
    require(mode in ("copy","bitmap"))
    c=json.loads(pathlib.Path("previous/CAPSULE.json").read_text())
    require(c["sha256"]==sr.CAP and c["generation"]==3)
    items=read_tar(pathlib.Path("previous/CAPSULE.tar"),c["sha256"],c["members"])
    g=items["glyph.bin"];initial=items["cumulative_cold.bank"];require(sha(initial)==sr.PIN)
    q=json.loads(pathlib.Path("new-input/INPUT.json").read_text());require(q["sha256"]==live.INPUT_PIN)
    data=read_tar(pathlib.Path("new-input/INPUT.tar"),q["sha256"],q["members"])
    require(set(data)=={f"{d}-{j}.bin" for d in sr.FILES for j in range(4)})
    a=pathlib.Path("accepted");f=json.loads((a/"BUILD.json").read_text());m=f["arms"]["packed"]
    require(sha((a/"packed.tar").read_bytes())==m["package_sha256"])
    old=dp.unpack_tar(a/"packed.tar");mb=old.pop("MANIFEST.json");man=json.loads(mb)
    require(sha(mb)==m["manifest_sha256"] and set(old)==set(man["members"]))
    require(all(sha(v)==man["members"][k] for k,v in old.items()) and old["glyph.bin"]==g)
    require(sha(old["ix"])==DECODER_PIN and f["decoder_sha256"]==DECODER_PIN)
    # Pin full-price decisions to PR87 independently accepted reference.
    pr=pathlib.Path("prior-live");prev=json.loads((pr/"LIVE-ACCEPT.json").read_text())
    require(prev["status"]=="PASS" and prev["source_input_sha256"]==live.INPUT_PIN and prev["logical_trials"]==70)
    out=pathlib.Path("result");out.mkdir();records={};counts={}
    with tempfile.TemporaryDirectory() as t:
        root=pathlib.Path(t);glyph=root/"glyph.bin";glyph.write_bytes(g)
        start=root/"initial.bank";start.write_bytes(initial)
        exe=root/"live";exe.write_bytes((W/"ix-live-delta").read_bytes());exe.chmod(0o700)
        decoder=root/"ix";decoder.write_bytes(old["ix"]);decoder.chmod(0o700)
        worker=str(pathlib.Path(live.__file__).resolve())
        for d in sr.FILES:
            raw=data[f"{d}-0.bin"][:FRAME]+data[f"{d}-1.bin"][:3*FRAME]+data[f"{d}-2.bin"][:3*FRAME]+data[f"{d}-3.bin"][:FRAME]
            for arm in ARMS:
                name=f"{d}-{arm}";dest=root/name
                z=subprocess.run([str(exe),"live-learn",str(glyph),str(start),str(dest),worker,mode,arm],
                    input=raw,capture_output=True,check=True,timeout=600)
                ws=z.stderr.splitlines();require(ws and ws[-1].startswith(b"LIVE_WORK|"))
                w={k:int(v) for k,v in rc.fields(ws[-1]).items()}
                paths=sorted(dest.glob("bank-*.bin"));blobs=[p.read_bytes() for p in paths]
                require(1<=len(blobs)<=3 and blobs[0]==initial)
                arc=(dest/"stream.bin").read_bytes()
                final,rounds=live.check_live(z.stdout.splitlines(),arm,arc,raw,blobs)
                n=int(final["trials"]);require(w["full_clones"]==(n if mode=="copy" else 0) and w["rollbacks"]==(n if mode=="bitmap" else 0))
                if arm=="base":require(len(blobs)==1 and n==2)
                if arm.startswith("full-"):
                    prior=prev["runs"][d+"-"+arm[5:]]
                    require(final==prior["final"])
                    for x,y in zip(rounds,prior["rounds"]):
                        require(x["receipt"]==y["receipt"])
                        require([{k:v for k,v in u.items() if k!="admission_bytes"} for u in x["trials"]]==y["trials"])
                used=0
                for rnd in rounds:
                    for i,tr in enumerate(rnd["trials"]):
                        expected=0 if i==0 else len(blobs[used])+6 if arm.startswith("full-") else 9
                        require(int(tr["admission_bytes"])==expected)
                    used+=int(int(rnd["receipt"]["winner"])>0)
                require(used==len(blobs)-1)
                pack,rows=dp.reference(g,blobs)
                require(dp.native_pack(root,decoder,glyph,blobs)==pack)
                require(all(r["record_bytes"]==9 for r in rows[1:]))
                require(dp.native_unpack(root,decoder,glyph,pack,"unpacked-"+name)==blobs)
                refs,_=pa.reference(g,blobs)
                eager,epochs,rec=live.append_call(decoder,["append-encode",str(glyph),"eager","continuous",str(dest/"schedule.bin"),*map(str,paths)],raw)
                require(eager==arc and rec["state_sha256"]==final["state_sha256"] and rec["initializations"]=="1")
                members={"ix":old["ix"],"glyph.bin":g,"stream.bin":arc,"banks.pack":pack}
                manifest={"name":name,"members":{k:sha(v) for k,v in members.items()},"receipt":rec,"epochs":epochs}
                members["MANIFEST.json"]=(json.dumps(manifest,sort_keys=True)+"\n").encode()
                p=out/f"{name}.tar";tarwrite(p,members)
                records[name]={"final":final,"rounds":rounds,"receipt":rec,"epochs":epochs,"prefix_maps":refs,"bank_hashes":[sha(v) for v in blobs],
                  "pack_records":rows,"catalog_bytes":len(pack),"full_catalog_bytes":sum(map(len,blobs)),
                  "archive_bytes":len(arc),"archive_plus_catalog":len(arc)+len(pack),"frame_payload_bytes":frame_sizes(arc),
                  "package_bytes":p.stat().st_size,"package_sha256":sha(p.read_bytes()),"manifest_sha256":sha(members["MANIFEST.json"])}
                counts[name]=w
    r={"scope":"LIVE_DELTA_PRICED_RECURSIVE_LEARNING","runs":records,"source_sha256":live.INPUT_PIN,"decoder_sha256":DECODER_PIN,
       "logical_trials":sum(int(v["final"]["trials"]) for v in records.values()),"exact_full_price_reference_matches":6,
       "delta_admission_bytes":9,"same_decoder_all_arms":True,"source_reused":True,"holdout_used_for_selection":False,
       "decoder_trial_state_bytes":0,"decoder_model_bytes":0,"production_promotion":"NONE_AUTOMATIC"}
    dump(out/"RANKING.json",r);dump(out/"COUNTS.json",{"mode":mode,"runs":counts})
def play():
    source=pathlib.Path("result");r=json.loads((source/"RANKING.json").read_text());count=0;comparison={}
    with tempfile.TemporaryDirectory() as t:
        root=pathlib.Path(t)
        for name,m in r["runs"].items():
            p=source/f"{name}.tar";require(sha(p.read_bytes())==m["package_sha256"] and p.stat().st_size==m["package_bytes"])
            items=dp.unpack_tar(p);mb=items.pop("MANIFEST.json");man=json.loads(mb)
            require(sha(mb)==m["manifest_sha256"] and man["name"]==name and set(items)==set(man["members"])=={"ix","glyph.bin","stream.bin","banks.pack"})
            require(all(sha(v)==man["members"][k] for k,v in items.items()) and sha(items["ix"])==DECODER_PIN)
            require(man["receipt"]==m["receipt"] and man["epochs"]==m["epochs"])
            exe=root/"ix";exe.write_bytes(items["ix"]);exe.chmod(0o700)
            glyph=root/"glyph.bin";glyph.write_bytes(items["glyph.bin"])
            banks=dp.native_unpack(root,exe,glyph,items["banks.pack"],name)
            require([sha(v) for v in banks]==m["bank_hashes"] and pa.reference(items["glyph.bin"],banks)[0]==m["prefix_maps"])
            require(dp.reference(items["glyph.bin"],banks)[0]==items["banks.pack"])
            paths=[str(v) for v in sorted((root/name).glob("bank-*.bin"))]
            raw,epochs,receipt=live.append_call(exe,["append-decode",str(glyph),"staged",*paths],items["stream.bin"])
            expected=dict(m["receipt"]);expected["phase"]="decode"
            require(len(raw)==8*FRAME and sha(raw)==m["final"]["raw_sha256"] and receipt==expected and epochs==m["epochs"])
            require(frame_sizes(items["stream.bin"])==m["frame_payload_bytes"])
            count+=1
    for d in sr.FILES:
        v={a:r["runs"][d+"-"+a] for a in ARMS};base=v["base"]
        comparison[d]={a:{"admissions":int(m["final"]["admissions"]),
           "archive_plus_catalog_gain_vs_base":base["archive_plus_catalog"]-m["archive_plus_catalog"],
           "package_gain_vs_base":base["package_bytes"]-m["package_bytes"],
           "holdout_payload_gain_vs_base":base["frame_payload_bytes"][-1]-m["frame_payload_bytes"][-1]} for a,m in v.items()}
        for a in ("frequency","hybrid"):
            comparison[d][a]["archive_plus_catalog_gain_vs_full_price"]=v["full-"+a]["archive_plus_catalog"]-v[a]["archive_plus_catalog"]
            comparison[d][a]["package_gain_vs_full_price"]=v["full-"+a]["package_bytes"]-v[a]["package_bytes"]
    require(count==15)
    r.update(status="PASS",isolated_package_decodes=count,exact_segment_decodes=count*8,independent_receipt_match=True,comparison=comparison)
    dump(pathlib.Path("DELTA-LEARN-ACCEPT.json"),r);print("DELTA_LEARN_ACCEPT|"+json.dumps(r,sort_keys=True),flush=True)
if __name__=="__main__":
    if sys.argv[1]=="build":build()
    elif sys.argv[1]=="run":run(sys.argv[2])
    elif sys.argv[1]=="play":play()
    else:raise SystemExit("unknown mode")
