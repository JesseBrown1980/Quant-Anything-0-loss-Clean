#!/usr/bin/env python3
"""Matched full-bank vs exact incremental transport-cost learning.
Reuses PR87 input, charges full physical package and accepted PR88 decoder.
Both policies have identical starting state and trial budgets.
"""
import json,os,pathlib,subprocess,sys,tempfile
import live_recursive_admission as lr
import delta_bank_transport as dt
import persistent_addresses as pa
import recursive_continuous as rc
import shared_recursive_ranking as sr
from transfer_learning import W,sha,require,read_tar,tarwrite
FRAME=lr.FRAME
def dump(p,v):p.write_text(json.dumps(v,sort_keys=True)+"\n")
def build():
    lr.build()
    s=(W/"ix-live.rs").read_text()
    def change(a,b):
        nonlocal s
        require(s.count(a)==1);s=s.replace(a,b,1)
    change(" fn load_inner(dict:&GlyphDict,path:&str,mut cache:Option<&mut IxLoadCache>)->io::Result<Self>{\n  let b=std::fs::read(path)?;",
           " fn load_inner(dict:&GlyphDict,path:&str,cache:Option<&mut IxLoadCache>)->io::Result<Self>{Self::load_cached_bytes(dict,&std::fs::read(path)?,cache)}\n fn load_bytes(dict:&GlyphDict,b:&[u8])->io::Result<Self>{Self::load_cached_bytes(dict,b,None)}\n fn load_cached_bytes(dict:&GlyphDict,b:&[u8],mut cache:Option<&mut IxLoadCache>)->io::Result<Self>{")
    marker="fn ix_run(enc:bool,"
    change(marker,pathlib.Path(__file__).with_name("ix_bank_pack.rs").read_text()+"\n"+marker)
    change(' let mut old=std::fs::read(initial)?;std::fs::write(root.join("bank-00.bin"),&old)?;',
           ''' let mut old=std::fs::read(initial)?;std::fs::write(root.join("bank-00.bin"),&old)?;
 let policy=std::env::var("LIVE_BANK_COST").map_err(|_|bad())?;
 if !matches!(policy.as_str(),"full"|"delta"){return Err(bad());}
 let mut catalogs=vec![old.clone()];''')
    change('   let cost=payload.iter().map(Vec::len).sum::<usize>()+if pair.is_some(){old.len()+6}else{0};',
           '''   let (full,delta)=if let Some(p)=pair{
    let next=live_extend(&old,p)?;
    let before=pack_encode(&dict,&catalogs)?.len();catalogs.push(next);
    let after=pack_encode(&dict,&catalogs)?.len();let full=catalogs.pop().ok_or_else(bad)?.len();
    let delta=after.checked_sub(before).ok_or_else(bad)?;
    if delta!=9||full!=old.len()+6{return Err(bad());}(full,delta)
   }else{(0,0)};
   let charge=if policy=="delta"{delta}else{full};
   let cost=payload.iter().map(Vec::len).sum::<usize>()+charge;''')
    change('|cost={cost}|payloads={}",pair.map_or','|cost={cost}|full_bank_charge={full}|delta_bank_charge={delta}|bank_charge={charge}|payloads={}",pair.map_or')
    change('old=live_extend(&old,p)?;','old=live_extend(&old,p)?;catalogs.push(old.clone());')
    change(' std::fs::write(root.join("schedule.bin"),schedule)?;',
           ''' let packed=pack_encode(&dict,&catalogs)?;if pack_decode(&dict,&packed)?!=catalogs{return Err(bad());}
 std::fs::write(root.join("banks.pack"),packed)?;
 std::fs::write(root.join("schedule.bin"),schedule)?;''')
    (W/"ix-live-delta.rs").write_text(s)
def load_decoder():
    root=pathlib.Path("transport");r=json.loads((root/"BUILD.json").read_text());m=r["arms"]["packed"]
    p=root/"packed.tar";require(sha(p.read_bytes())==m["package_sha256"] and p.stat().st_size==m["package_bytes"])
    items=dt.unpack_tar(p);man=json.loads(items.pop("MANIFEST.json"))
    require(set(items)==set(man["members"]) and all(sha(v)==man["members"][k] for k,v in items.items()))
    require(sha(items["ix"])==r["decoder_sha256"]=="e156288cf91ce5c380a7a816e5f6da0428d9e156013b3c138c95c6f019125ade")
    return items["ix"],items["glyph.bin"]
def run(mode):
    require(mode in ("copy","bitmap"))
    p=pathlib.Path("previous");c=json.loads((p/"CAPSULE.json").read_text());require(c["sha256"]==sr.CAP)
    items=read_tar(p/"CAPSULE.tar",c["sha256"],c["members"]);g=items["glyph.bin"];initial=items["cumulative_cold.bank"];require(sha(initial)==sr.PIN)
    q=json.loads(pathlib.Path("new-input/INPUT.json").read_text());require(q["sha256"]==lr.INPUT_PIN)
    data=read_tar(pathlib.Path("new-input/INPUT.tar"),q["sha256"],q["members"])
    decoder,g2=load_decoder();require(g==g2)
    previous=json.loads(pathlib.Path("reference/RANKING.json").read_text());require(previous["source_input_sha256"]==lr.INPUT_PIN)
    out=pathlib.Path("result");out.mkdir();records={};work={}
    with tempfile.TemporaryDirectory() as t:
        root=pathlib.Path(t);glyph=root/"glyph.bin";glyph.write_bytes(g)
        initial_path=root/"initial.bank";initial_path.write_bytes(initial)
        exe=root/"live";exe.write_bytes((W/"ix-live-delta").read_bytes());exe.chmod(0o700)
        dec=root/"ix";dec.write_bytes(decoder);dec.chmod(0o700)
        worker=str(pathlib.Path(lr.__file__).resolve())
        for d in sr.FILES:
            raw=data[f"{d}-0.bin"][:FRAME]+data[f"{d}-1.bin"][:3*FRAME]+data[f"{d}-2.bin"][:3*FRAME]+data[f"{d}-3.bin"][:FRAME]
            require(len(raw)==8*FRAME)
            for arm in ("frequency","hybrid"):
                for policy in ("full","delta"):
                    name=f"{d}-{arm}-{policy}";dest=root/name
                    env=dict(os.environ,LIVE_BANK_COST=policy)
                    z=subprocess.run([str(exe),"live-learn",str(glyph),str(initial_path),str(dest),worker,mode,arm],
                        input=raw,capture_output=True,check=True,timeout=600,env=env)
                    ws=z.stderr.splitlines();require(ws and ws[-1].startswith(b"LIVE_WORK|"))
                    w={k:int(v) for k,v in rc.fields(ws[-1]).items()}
                    paths=sorted(dest.glob("bank-*.bin"));blobs=[v.read_bytes() for v in paths]
                    require(1<=len(paths)<=3 and blobs[0]==initial)
                    arc=(dest/"stream.bin").read_bytes();packed=(dest/"banks.pack").read_bytes()
                    final,rounds=lr.check_live(z.stdout.splitlines(),arm,arc,raw,blobs)
                    require(w["full_clones"]==(int(final["trials"]) if mode=="copy" else 0) and w["rollbacks"]==(int(final["trials"]) if mode=="bitmap" else 0))
                    for row in rounds:
                        for i,x in enumerate(row["trials"]):
                            require(int(x["delta_bank_charge"])==(9 if i else 0))
                            require(x["bank_charge"]==x[policy+"_bank_charge"])
                    if policy=="full":
                        ref=previous["runs"][f"{d}-{arm}"]
                        require(final==ref["final"])
                        for x,y in zip(rounds,ref["rounds"]):
                            require(x["receipt"]==y["receipt"])
                            for a,b in zip(x["trials"],y["trials"]):require(all(a[k]==v for k,v in b.items()))
                    refpack,packrows=dt.reference(g,blobs);require(refpack==packed)
                    unpacked=dt.native_unpack(root,dec,glyph,packed,name+"-unpacked");require(unpacked==blobs)
                    refs,_=pa.reference(g,blobs)
                    eager,epochs,rec=lr.append_call(dec,["append-encode",str(glyph),"eager","continuous",str(dest/"schedule.bin"),*map(str,paths)],raw)
                    require(eager==arc and rec["state_sha256"]==final["state_sha256"] and rec["initializations"]=="1")
                    decoded,de,dr=lr.append_call(dec,["append-decode",str(glyph),"staged",*map(str,paths)],arc)
                    expected=dict(rec);expected["phase"]="decode";require(decoded==raw and de==epochs and dr==expected)
                    common={"ix":decoder,"glyph.bin":g,"stream.bin":arc};sizes={}
                    for transport,extra in (("full",{v.name:v.read_bytes() for v in paths}),("packed",{"banks.pack":packed})):
                        members={**common,**extra};man={"name":name,"transport":transport,"members":{k:sha(v) for k,v in members.items()},"receipt":rec,"epochs":epochs}
                        members["MANIFEST.json"]=(json.dumps(man,sort_keys=True)+"\n").encode()
                        path=(out if transport=="packed" else root)/f"{name}.tar";tarwrite(path,members)
                        sizes[transport]={"package_bytes":path.stat().st_size,"package_sha256":sha(path.read_bytes()),"manifest_sha256":sha(members["MANIFEST.json"]),"catalog_bytes":sum(map(len,extra.values()))}
                    records[name]={"final":final,"rounds":rounds,"receipt":rec,"epochs":epochs,"sizes":sizes,"prefix_maps":refs,
                        "pack_rows":packrows,"bank_hashes":[sha(b) for b in blobs],"archive_bytes":len(arc),"decoder_bytes":len(decoder),
                        "payload_plus_packed_catalog":len(arc)+len(packed)}
                    work[name]=w
    pairs={}
    for d in sr.FILES:
        for a in ("frequency","hybrid"):
            k=f"{d}-{a}";f=records[k+"-full"];z=records[k+"-delta"]
            pairs[k]={"admissions_full":int(f["final"]["admissions"]),"admissions_delta":int(z["final"]["admissions"]),
                "archive_gain":f["archive_bytes"]-z["archive_bytes"],
                "payload_plus_packed_catalog_gain":f["payload_plus_packed_catalog"]-z["payload_plus_packed_catalog"],
                "matched_packed_package_gain":f["sizes"]["packed"]["package_bytes"]-z["sizes"]["packed"]["package_bytes"],
                "net_vs_original_pr87":previous["runs"][k]["package_bytes"]-z["sizes"]["packed"]["package_bytes"]}
    dump(out/"RANKING.json",{"scope":"LIVE_DELTA_ADMISSION_COST","runs":records,"pairs":pairs,
       "source_reused":True,"full_policy_pr87_match":True,"decoder_sha256":sha(decoder),"raw_bytes_per_run":8*FRAME,
       "logical_trials":sum(int(v["final"]["trials"]) for v in records.values()),"candidate_payload_digests":sum(int(v["final"]["payload_digests"]) for v in records.values()),
       "holdout_used_for_selection":False,"decoder_model_bytes":0,"decoder_trial_state_bytes":0,"production_promotion":"NONE_AUTOMATIC"})
    dump(out/"COUNTS.json",{"mode":mode,"runs":work})
def play():
    p=pathlib.Path("result");r=json.loads((p/"RANKING.json").read_text());count=0
    with tempfile.TemporaryDirectory() as t:
        root=pathlib.Path(t)
        for name,m in r["runs"].items():
            a=m["sizes"]["packed"];f=p/f"{name}.tar";require(f.stat().st_size==a["package_bytes"] and sha(f.read_bytes())==a["package_sha256"])
            items=dt.unpack_tar(f);mb=items.pop("MANIFEST.json");man=json.loads(mb)
            require(sha(mb)==a["manifest_sha256"] and man["name"]==name and man["transport"]=="packed")
            require(set(items)==set(man["members"])=={"ix","glyph.bin","stream.bin","banks.pack"} and all(sha(v)==man["members"][k] for k,v in items.items()))
            require(sha(items["ix"])==r["decoder_sha256"] and man["receipt"]==m["receipt"] and man["epochs"]==m["epochs"])
            exe=root/"ix";exe.write_bytes(items["ix"]);exe.chmod(0o700);glyph=root/"glyph.bin";glyph.write_bytes(items["glyph.bin"])
            blobs=dt.native_unpack(root,exe,glyph,items["banks.pack"],name)
            require([sha(v) for v in blobs]==m["bank_hashes"] and pa.reference(items["glyph.bin"],blobs)[0]==m["prefix_maps"])
            require(dt.reference(items["glyph.bin"],blobs)[0]==items["banks.pack"])
            paths=sorted((root/name).glob("bank-*.bin"))
            raw,epochs,rec=lr.append_call(exe,["append-decode",str(glyph),"staged",*map(str,paths)],items["stream.bin"])
            expected=dict(m["receipt"]);expected["phase"]="decode"
            require(len(raw)==r["raw_bytes_per_run"] and sha(raw)==m["final"]["raw_sha256"] and rec==expected and epochs==m["epochs"])
            count+=1
    require(count==12);r.update(status="PASS",isolated_package_decodes=count,exact_segments=count*8,independent_receipt_match=True)
    dump(pathlib.Path("DELTA-LIVE-ACCEPT.json"),r);print("DELTA_LIVE_ACCEPT|"+json.dumps(r,sort_keys=True),flush=True)
if __name__=="__main__":
    if sys.argv[1]=="build":build()
    elif sys.argv[1]=="run":run(sys.argv[2])
    elif sys.argv[1]=="play":play()
    else:raise SystemExit("unknown operation")
