#!/usr/bin/env python3
"""Controlled live-learning comparison: fixed, full-bank charge and actual
incremental pack charge. All arms use the same physical packed decoder."""
import json,os,pathlib,subprocess,sys,tempfile
import live_recursive_admission as lr
import delta_bank_transport as db
import shared_recursive_ranking as sr
import persistent_addresses as pa
import recursive_continuous as rc
from transfer_learning import W,sha,require,read_tar,tarwrite
FRAME=lr.FRAME
DECODER_PIN="e156288cf91ce5c380a7a816e5f6da0428d9e156013b3c138c95c6f019125ade"
PACK_PIN="38f5c890d0f4cb2a4e9111b9e81b74b5e51c54a71dd4bc896a622ce107c0baa1"
ARMS=(("fixed","frequency"),("full","frequency"),("full","hybrid"),("delta","frequency"),("delta","hybrid"))
def dump(p,r):p.write_text(json.dumps(r,sort_keys=True)+"\n")
def build():
    lr.build()
    s=(W/"ix-live.rs").read_text()
    def change(a,b):
        nonlocal s
        require(s.count(a)==1);s=s.replace(a,b,1)
    change(' if !matches!(mode,"copy"|"bitmap")||!matches!(arm,"frequency"|"hybrid"|"forced"){return Err(bad());}',
           ''' if !matches!(mode,"copy"|"bitmap")||!matches!(arm,"frequency"|"hybrid"|"forced"){return Err(bad());}
 let policy=std::env::var("IX_LIVE_COST").map_err(|_|bad())?;
 if !matches!(policy.as_str(),"fixed"|"full"|"delta"){return Err(bad());}''')
    change('let chosen=if incumbent.levels.len()<16&&lib.exp.len()<IX_CAP',
           'let chosen=if policy!="fixed"&&incumbent.levels.len()<16&&lib.exp.len()<IX_CAP')
    change('if pair.is_some(){old.len()+6}else{0}',
           'if pair.is_some(){if policy=="delta"{if incumbent.levels.is_empty(){return Err(bad());}9}else{old.len()+6}}else{0}')
    (W/"ix-delta-live.rs").write_text(s)
def run(mode):
    require(mode in ("copy","bitmap"))
    c=json.loads(pathlib.Path("previous/CAPSULE.json").read_text());require(c["sha256"]==sr.CAP and c["generation"]==3)
    items=read_tar(pathlib.Path("previous/CAPSULE.tar"),c["sha256"],c["members"])
    g=items["glyph.bin"];initial=items["cumulative_cold.bank"];require(sha(initial)==sr.PIN)
    q=json.loads(pathlib.Path("new-input/INPUT.json").read_text());require(q["sha256"]==lr.INPUT_PIN)
    data=read_tar(pathlib.Path("new-input/INPUT.tar"),q["sha256"],q["members"])
    a=pathlib.Path("accepted");p=json.loads((a/"BUILD.json").read_text());m=p["arms"]["packed"]
    path=a/"packed.tar";require(sha(path.read_bytes())==m["package_sha256"])
    accepted=db.unpack_tar(path);require(sha(accepted["ix"])==DECODER_PIN and sha(accepted["banks.pack"])==PACK_PIN and accepted["glyph.bin"]==g)
    out=pathlib.Path("result");out.mkdir();records={};work={}
    with tempfile.TemporaryDirectory() as t:
        root=pathlib.Path(t);glyph=root/"glyph.bin";glyph.write_bytes(g);ini=root/"initial.bank";ini.write_bytes(initial)
        exe=root/"live";exe.write_bytes((W/"ix-delta-live").read_bytes());exe.chmod(0o700)
        decoder=root/"ix";decoder.write_bytes(accepted["ix"]);decoder.chmod(0o700)
        worker=str(pathlib.Path(lr.__file__).resolve())
        for d in sr.FILES:
            raw=data[f"{d}-0.bin"][:FRAME]+data[f"{d}-1.bin"][:3*FRAME]+data[f"{d}-2.bin"][:3*FRAME]+data[f"{d}-3.bin"][:FRAME]
            require(len(raw)==8*FRAME)
            for policy,arm in ARMS:
                name=f"{d}-{policy}-{arm}";dest=root/name;env=dict(os.environ,IX_LIVE_COST=policy)
                z=subprocess.run([str(exe),"live-learn",str(glyph),str(ini),str(dest),worker,mode,arm],
                    input=raw,capture_output=True,check=True,timeout=600,env=env)
                ws=z.stderr.splitlines();require(ws and ws[-1].startswith(b"LIVE_WORK|"))
                w={k:int(v) for k,v in rc.fields(ws[-1]).items()}
                paths=sorted(dest.glob("bank-*.bin"));blobs=[v.read_bytes() for v in paths];require(blobs[0]==initial)
                arc=(dest/"stream.bin").read_bytes();final,rounds=lr.check_live(z.stdout.splitlines(),arm,arc,raw,blobs)
                require(w["full_clones"]==(int(final["trials"]) if mode=="copy" else 0))
                require(w["rollbacks"]==(int(final["trials"]) if mode=="bitmap" else 0))
                if policy=="fixed":require(len(blobs)==1 and all(int(r["receipt"]["tested"])==0 for r in rounds))
                else:require(all(int(r["receipt"]["tested"])==4 for r in rounds))
                pack,rec=db.reference(g,blobs)
                require(db.native_pack(root,decoder,glyph,blobs)==pack)
                require(db.native_unpack(root,decoder,glyph,pack,name+"-unpacked")==blobs)
                require(all(x["record_bytes"]==9 for x in rec[1:]))
                # Directly certify actual packed-byte increments, independent of learning scoring.
                for j in range(1,len(blobs)):
                    require(len(db.reference(g,blobs[:j+1])[0])-len(db.reference(g,blobs[:j])[0])==9)
                refs,_=pa.reference(g,blobs);require(refs[-1]["global_ids"]==int(final["global_ids"]))
                eager,epochs,receipt=lr.append_call(decoder,["append-encode",str(glyph),"eager","continuous",str(dest/"schedule.bin"),*map(str,paths)],raw)
                require(eager==arc and receipt["state_sha256"]==final["state_sha256"] and receipt["initializations"]=="1")
                decoded,de,dr=lr.append_call(decoder,["append-decode",str(glyph),"staged",*map(str,paths)],arc)
                expected=dict(receipt);expected["phase"]="decode";require(decoded==raw and de==epochs and dr==expected)
                members={"ix":accepted["ix"],"glyph.bin":g,"stream.bin":arc,"banks.pack":pack}
                manifest={"name":name,"members":{k:sha(v) for k,v in members.items()},"receipt":receipt,"epochs":epochs}
                members["MANIFEST.json"]=(json.dumps(manifest,sort_keys=True)+"\n").encode()
                package=out/f"{name}.tar";tarwrite(package,members)
                # Actual final frame payload, not used to choose learning paths.
                pos=81;last=0
                for _ in range(8):
                    n,k,v=__import__("struct").unpack_from("<IBB",arc,pos);require(n==FRAME);pos+=6
                    cnt,last=__import__("struct").unpack_from("<II",arc,pos);require(cnt>0 and last>=4);pos+=40+last
                require(pos==len(arc))
                records[name]={"final":final,"rounds":rounds,"receipt":receipt,"epochs":epochs,"prefix_maps":refs,
                    "bank_hashes":[sha(b) for b in blobs],"pack_sha256":sha(pack),"pack_bytes":len(pack),
                    "archive_bytes":len(arc),"archive_plus_pack_bytes":len(arc)+len(pack),
                    "decoder_bytes":len(accepted["ix"]),"package_bytes":package.stat().st_size,"package_sha256":sha(package.read_bytes()),
                    "manifest_sha256":sha(members["MANIFEST.json"]),"holdout_frame_payload_bytes":last}
                work[name]=w
    comparisons={}
    for d in sr.FILES:
        fixed=records[f"{d}-fixed-frequency"]
        for arm in ("frequency","hybrid"):
            full=records[f"{d}-full-{arm}"];delta=records[f"{d}-delta-{arm}"]
            comparisons[f"{d}-{arm}"]={
                "full_admissions":int(full["final"]["admissions"]),"delta_admissions":int(delta["final"]["admissions"]),
                "delta_vs_full_archive_pack_gain":full["archive_plus_pack_bytes"]-delta["archive_plus_pack_bytes"],
                "delta_vs_fixed_archive_pack_gain":fixed["archive_plus_pack_bytes"]-delta["archive_plus_pack_bytes"],
                "delta_vs_full_physical_gain":full["package_bytes"]-delta["package_bytes"],
                "delta_vs_full_holdout_payload_gain":full["holdout_frame_payload_bytes"]-delta["holdout_frame_payload_bytes"]}
    r={"scope":"LIVE_DELTA_COST_POLICY_MATCHED_PACKED_TRANSPORT","runs":records,"comparisons":comparisons,
        "raw_bytes_per_run":8*FRAME,"decoder_sha256":DECODER_PIN,"source_input_sha256":lr.INPUT_PIN,
        "logical_trials":sum(int(v["final"]["trials"]) for v in records.values()),
        "candidate_payload_digests":sum(int(v["final"]["payload_digests"]) for v in records.values()),
        "source_reused":True,"holdout_used_for_selection":False,"incremental_record_bytes":9,
        "all_arms_same_packed_decoder":True,"decoder_model_bytes":0,"decoder_trial_state_bytes":0,
        "cost_scope":"THREE_FRAME_PAYLOADS_PLUS_9_BYTE_EXTENSION_OR_FULL_BANK_CONTROL",
        "full_package_bytes_charged":True,"promotion":"NONE_AUTOMATIC"}
    require(len(records)==15)
    dump(out/"RANKING.json",r);dump(out/"COUNTS.json",{"mode":mode,"runs":work})
def play():
    p=pathlib.Path("result");r=json.loads((p/"RANKING.json").read_text());count=0
    with tempfile.TemporaryDirectory() as t:
        root=pathlib.Path(t)
        for name,m in r["runs"].items():
            f=p/f"{name}.tar";require(sha(f.read_bytes())==m["package_sha256"] and f.stat().st_size==m["package_bytes"])
            items=db.unpack_tar(f);mb=items.pop("MANIFEST.json");man=json.loads(mb)
            require(sha(mb)==m["manifest_sha256"] and man["name"]==name and set(items)==set(man["members"])=={"ix","glyph.bin","stream.bin","banks.pack"})
            require(all(sha(v)==man["members"][k] for k,v in items.items()) and sha(items["ix"])==DECODER_PIN)
            require(man["receipt"]==m["receipt"] and man["epochs"]==m["epochs"])
            exe=root/"ix";exe.write_bytes(items["ix"]);exe.chmod(0o700)
            glyph=root/"glyph.bin";glyph.write_bytes(items["glyph.bin"])
            require(sha(items["banks.pack"])==m["pack_sha256"])
            banks=db.native_unpack(root,exe,glyph,items["banks.pack"],name)
            require([sha(v) for v in banks]==m["bank_hashes"] and pa.reference(items["glyph.bin"],banks)[0]==m["prefix_maps"])
            require(db.reference(items["glyph.bin"],banks)[0]==items["banks.pack"])
            paths=[str(v) for v in sorted((root/name).glob("bank-*.bin"))]
            raw,epochs,receipt=lr.append_call(exe,["append-decode",str(glyph),"staged",*paths],items["stream.bin"])
            expected=dict(m["receipt"]);expected["phase"]="decode"
            require(len(raw)==r["raw_bytes_per_run"] and sha(raw)==m["final"]["raw_sha256"] and epochs==m["epochs"] and receipt==expected)
            count+=1
    require(count==15)
    r.update(status="PASS",isolated_package_decodes=count,exact_segment_decodes=count*8,independent_receipt_match=True)
    dump(pathlib.Path("DELTA-LIVE-ACCEPT.json"),r);print("DELTA_LIVE_ACCEPT|"+json.dumps(r,sort_keys=True),flush=True)
if __name__=="__main__":
    if sys.argv[1]=="build":build()
    elif sys.argv[1]=="run":run(sys.argv[2])
    elif sys.argv[1]=="play":play()
    else:raise SystemExit("unknown mode")
