#!/usr/bin/env python3
"""Integrate accepted incremental-cost live discovery with the two-page
transaction candidate. Prefix banks are authenticated synthetic capacity
fixtures, never derived from evaluation input. No change to IXPG4096."""
import json,os,pathlib,subprocess,sys,tempfile
import live_delta_admission as ld
import live_recursive_admission as lr
import paged_address_capacity as pc
import delta_bank_transport as dt
import paged_transactions as pt
import recursive_continuous as rc
import shared_recursive_ranking as sr
from transfer_learning import W,sha,require,read_tar,tarwrite
FRAME=lr.FRAME
CAP_PIN=pt.PINS["capacity_wide"]
DEC=pt.DEC
def dump(p,x):p.write_text(json.dumps(x,sort_keys=True)+"\n")
def build():
    # Wide encoder is the accepted single-page live source with the pending
    # PR94 atomic transaction primitives substituted only at the live boundary.
    ld.build();s=(W/"ix-live-delta.rs").read_text()
    def change(a,b):
        nonlocal s
        require(s.count(a)==1);s=s.replace(a,b,1)
    extra=pathlib.Path(__file__).with_name("ix_paged_predictor.rs").read_text()
    append=pathlib.Path(__file__).with_name("ix_append_address.rs").read_text()
    append=append.replace("APP_MAGIC","WIDE_MAGIC").replace("IXAPP001","IXPG4096").replace("AppendLibrary","WideLibrary").replace("append_run","wide_run").replace("IX_CAP","WIDE_CAP").replace("switch_new()?","WidePredictor::new()?")
    journal=pathlib.Path(__file__).with_name("ix_paged_transaction.rs").read_text().split("fn wide_trial_selftest(",1)[0]
    # Define the wide types before the CLI; no duplicate legacy definitions.
    extra=extra.replace("struct WidePredictor{","#[derive(Clone)]\nstruct WidePredictor{",1)
    change("fn ix_run(enc:bool,",extra+"\n"+append+"\n"+journal+"\nfn ix_run(enc:bool,")
    change("fn live_commit(state:&mut IxLearner,lib:&AppendLibrary,","fn live_commit(state:&mut WidePredictor,lib:&WideLibrary,")
    change("let payload=live_frames(state,&[ids])","let payload=wide_payloads(state,&[ids])")
    change(" let mut lib=AppendLibrary::new(&dict)?;lib.admit(&dict,initial)?;\n let mut old=std::fs::read(initial)?;std::fs::write(root.join(\"bank-00.bin\"),&old)?;",
           ''' let mut lib=WideLibrary::new(&dict)?;
 let mut prefix_catalogs=Vec::new();
 if let Some(value)=std::env::var_os("WIDE_PREFIX"){
  for path in std::env::split_paths(&value){
   let b=std::fs::read(&path)?;let n=lib.banks.len();
   let dest=root.join(format!("bank-{n:02}.bin"));std::fs::write(&dest,&b)?;
   lib.admit(&dict,dest.to_str().ok_or_else(bad)?)?;prefix_catalogs.push(b);
  }
 }
 lib.admit(&dict,initial)?;
 let mut old=std::fs::read(initial)?;
 std::fs::write(root.join(format!("bank-{:02}.bin",lib.banks.len()-1)),&old)?;
''')
    change("let mut catalogs=vec![old.clone()];","let mut catalogs=prefix_catalogs;catalogs.push(old.clone());")
    change("let mut state=switch_new()?;let mut journal=IxBitmapJournal::new(&state);","let mut state=WidePredictor::new()?;let mut journal=WideJournal::new(&state);")
    change("let mut out=APP_MAGIC.to_vec();","let mut out=WIDE_MAGIC.to_vec();")
    change("let incumbent=&lib.banks[k];let rows=live_candidates(&mut dict,incumbent,&raw[start-W..start]);",
           '''let incumbent=&lib.banks[k];let mut rows=live_candidates(&mut dict,incumbent,&raw[start-W..start]);
  rows.retain(|&((a,b),_)|{let mut v=incumbent.exp[usize::from(a)].clone();v.extend_from_slice(&incumbent.exp[usize::from(b)]);!lib.ids.contains_key(&v)});''')
    change("incumbent.levels.len()<16&&lib.exp.len()<IX_CAP","incumbent.levels.len()<16&&incumbent.exp.len()<IX_CAP&&lib.exp.len()<WIDE_CAP")
    change("let mut scores=Vec::new();let mut payloads=Vec::new();","let mut scores=Vec::new();let mut payloads=Vec::new();let mut after_states=Vec::new();")
    change('let payload=if mode=="bitmap"{live_undo(&mut state,&frames,&mut journal)?}else{live_frames(&mut state.clone(),&frames)};',
           '''let (payload,after)=if mode=="bitmap"{let (p,_,h)=wide_trial(&mut state,&frames,&mut journal)?;(p,h)}else{
    let mut copy=state.clone();let p=wide_payloads(&mut copy,&frames);(p,copy.hash())
   };after_states.push(after);''')
    change("  println!(\"LIVE_ROUND|","  if state.hash()!=after_states[winner]{return Err(bad());}\n  println!(\"LIVE_ROUND|")
    change("journal.reserved_bytes());","journal.reserved());")
    change("global_ids={}|initializations=1\",","global_ids={}|initializations=1|high_symbols={}\",")
    change("out.len(),lib.exp.len());","out.len(),lib.exp.len(),state.high);")
    (W/"ix-wide-live.rs").write_text(s)
    # Separate deployable decoder: no ranking, transaction, or learning CLI.
    pc.build();s=(W/"ix-wide.rs").read_text()
    change(" fn load(dict:&GlyphDict,path:&str)->io::Result<Self>{\n  let b=std::fs::read(path)?;",
           " fn load(dict:&GlyphDict,path:&str)->io::Result<Self>{Self::load_bytes(dict,&std::fs::read(path)?)}\n fn load_bytes(dict:&GlyphDict,b:&[u8])->io::Result<Self>{")
    change("fn ix_run(enc:bool,",pathlib.Path(__file__).with_name("ix_bank_pack.rs").read_text()+"\nfn ix_run(enc:bool,")
    change('  "wide-selftest" if a.len()==3=>wide_selftest(),','''  "pack-banks" if a.len()>=4=>pack_cli(&dict,&a[3..]),
  "unpack-banks" if a.len()==5=>unpack_cli(&dict,&a[3],&a[4]),
  "wide-selftest" if a.len()==3=>wide_selftest(),''')
    (W/"ix-wide-pack.rs").write_text(s)
def run(mode):
    require(mode in ("copy","bitmap"))
    p=pathlib.Path("previous");c=json.loads((p/"CAPSULE.json").read_text());require(c["sha256"]==sr.CAP)
    old=read_tar(p/"CAPSULE.tar",c["sha256"],c["members"]);g=old["glyph.bin"];initial=old["cumulative_cold.bank"];require(sha(initial)==sr.PIN)
    q=json.loads(pathlib.Path("new-input/INPUT.json").read_text());require(q["sha256"]==lr.INPUT_PIN)
    data=read_tar(pathlib.Path("new-input/INPUT.tar"),q["sha256"],q["members"])
    p=pathlib.Path("accepted/capacity_wide.tar");require(sha(p.read_bytes())==CAP_PIN)
    prior=dt.unpack_tar(p);m=json.loads(prior.pop("MANIFEST.json"))
    require(set(prior)==set(m["members"]) and all(sha(v)==m["members"][k] for k,v in prior.items()) and prior["glyph.bin"]==g and sha(prior["ix"])==DEC)
    prefix=[prior[k] for k in ("bank-00.bin","bank-01.bin","bank-02.bin")]
    require(pc.reference(g,prefix)[-1]["global_ids"]==2048)
    decoder=(W/"ix-wide-pack").read_bytes();out=pathlib.Path("result");out.mkdir();records={};work={}
    with tempfile.TemporaryDirectory() as t:
        root=pathlib.Path(t);glyph=root/"glyph.bin";glyph.write_bytes(g);ini=root/"initial.bank";ini.write_bytes(initial)
        exe=root/"live";exe.write_bytes((W/"ix-wide-live").read_bytes());exe.chmod(0o700)
        dec=root/"ix";dec.write_bytes(decoder);dec.chmod(0o700)
        ref=root/"reference";ref.write_bytes(prior["ix"]);ref.chmod(0o700)
        pp=[]
        for i,b in enumerate(prefix):
            f=root/f"prefix-{i}.bank";f.write_bytes(b);pp.append(str(f))
        worker=str(pathlib.Path(lr.__file__).resolve())
        cases=[(d,"low","hybrid") for d in ("mr","sao")]+[(d,"high","hybrid") for d in ("mr","sao")]+[("mr","high","forced")]
        for d,floor,arm in cases:
            name=f"{d}-{floor}-{arm}";dest=root/name
            raw=data[f"{d}-0.bin"][:FRAME]+data[f"{d}-1.bin"][:3*FRAME]+data[f"{d}-2.bin"][:3*FRAME]+data[f"{d}-3.bin"][:FRAME]
            require(len(raw)==8*FRAME)
            env=dict(os.environ,LIVE_BANK_COST="delta");env.pop("WIDE_PREFIX",None)
            start=prefix+[initial] if floor=="high" else [initial]
            if floor=="high":env["WIDE_PREFIX"]=os.pathsep.join(pp)
            z=subprocess.run([str(exe),"live-learn",str(glyph),str(ini),str(dest),worker,mode,arm],input=raw,capture_output=True,check=True,timeout=900,env=env)
            ws=z.stderr.splitlines();require(ws and ws[-1].startswith(b"LIVE_WORK|"));w={k:int(v) for k,v in rc.fields(ws[-1]).items()}
            paths=sorted(dest.glob("bank-*.bin"));blobs=[v.read_bytes() for v in paths];require(blobs[:len(start)]==start)
            arc=(dest/"stream.bin").read_bytes();pack=(dest/"banks.pack").read_bytes()
            # Original checker counts only newly admitted extensions, not prefix fixtures.
            final,rounds=lr.check_live(z.stdout.splitlines(),arm,arc,raw,blobs[len(start)-1:])
            require(w["full_clones"]==(int(final["trials"]) if mode=="copy" else 0) and w["rollbacks"]==(int(final["trials"]) if mode=="bitmap" else 0))
            for row in rounds:
                require(all(int(x["delta_bank_charge"])==(9 if i else 0) and x["bank_charge"]==x["delta_bank_charge"] for i,x in enumerate(row["trials"])))
            refs=pc.reference(g,blobs);require(refs[-1]["global_ids"]==int(final["global_ids"]))
            start_ids=refs[len(start)-1]["global_ids"]
            if floor=="high":require(start_ids>=2048)
            else:require(int(final["high_symbols"])==0)
            if arm=="forced":require(len(blobs)>len(start) and refs[len(start)]["global_ids"]==start_ids+1 and int(final["high_symbols"])>0)
            require(dt.reference(g,blobs)[0]==pack and dt.native_unpack(root,dec,glyph,pack,name+"-unpacked")==blobs)
            # The packer charges exact nine-byte extensions; prefix cost is charged in package.
            for j in range(len(start),len(blobs)):
                require(len(dt.reference(g,blobs[:j+1])[0])-len(dt.reference(g,blobs[:j])[0])==9)
            eager,epochs,rec=pc.call(ref,["wide-encode",str(glyph),"eager","continuous",str(dest/"schedule.bin"),*map(str,paths)],raw)
            require(eager==arc and rec["state_sha256"]==final["state_sha256"] and rec["high_symbols"]==final["high_symbols"])
            decoded,de,dr=pc.call(ref,["wide-decode",str(glyph),"staged",*map(str,paths)],arc)
            expected=dict(rec);expected["phase"]="decode";require(decoded==raw and de==epochs and dr==expected)
            members={"ix":decoder,"glyph.bin":g,"stream.bin":arc,"banks.pack":pack}
            man={"name":name,"members":{k:sha(v) for k,v in members.items()},"receipt":rec,"epochs":epochs}
            members["MANIFEST.json"]=(json.dumps(man,sort_keys=True)+"\n").encode()
            f=out/f"{name}.tar";tarwrite(f,members)
            records[name]={"final":final,"rounds":rounds,"receipt":rec,"epochs":epochs,"prefix_maps":refs,
             "bank_hashes":[sha(b) for b in blobs],"pack_sha256":sha(pack),"pack_bytes":len(pack),
             "start_global_ids":start_ids,"fixture_banks":len(start)-1,"archive_bytes":len(arc),"package_bytes":f.stat().st_size,
             "package_sha256":sha(f.read_bytes()),"manifest_sha256":sha(members["MANIFEST.json"])}
            work[name]=w
    dump(out/"RANKING.json",{"scope":"WIDE_LIVE_DELTA_LEARNING","runs":records,"decoder_sha256":sha(decoder),
     "logical_trials":sum(int(v["final"]["trials"]) for v in records.values()),"source_reused":True,
     "high_prefix_synthetic":True,"forced_control_excluded_from_natural":True,"old_decoder_eager_matches":len(records),
     "decoder_model_bytes":0,"decoder_trial_state_bytes":0,"raw_bytes_per_run":8*FRAME,"promotion":"NONE_AUTOMATIC"})
    dump(out/"COUNTS.json",{"mode":mode,"runs":work})
def play():
    p=pathlib.Path("result");r=json.loads((p/"RANKING.json").read_text());count=0
    with tempfile.TemporaryDirectory() as t:
        root=pathlib.Path(t)
        for name,m in r["runs"].items():
            f=p/f"{name}.tar";require(sha(f.read_bytes())==m["package_sha256"] and f.stat().st_size==m["package_bytes"])
            items=dt.unpack_tar(f);mb=items.pop("MANIFEST.json");man=json.loads(mb)
            require(sha(mb)==m["manifest_sha256"] and man["name"]==name and set(items)==set(man["members"])=={"ix","glyph.bin","stream.bin","banks.pack"})
            require(all(sha(v)==man["members"][k] for k,v in items.items()) and sha(items["ix"])==r["decoder_sha256"])
            require(man["receipt"]==m["receipt"] and man["epochs"]==m["epochs"])
            exe=root/"ix";exe.write_bytes(items["ix"]);exe.chmod(0o700);glyph=root/"glyph.bin";glyph.write_bytes(items["glyph.bin"])
            require(sha(items["banks.pack"])==m["pack_sha256"])
            banks=dt.native_unpack(root,exe,glyph,items["banks.pack"],name)
            require([sha(v) for v in banks]==m["bank_hashes"] and pc.reference(items["glyph.bin"],banks)==m["prefix_maps"])
            paths=sorted((root/name).glob("bank-*.bin"))
            raw,epochs,rec=pc.call(exe,["wide-decode",str(glyph),"staged",*map(str,paths)],items["stream.bin"])
            expected=dict(m["receipt"]);expected["phase"]="decode"
            require(len(raw)==r["raw_bytes_per_run"] and sha(raw)==m["final"]["raw_sha256"] and rec==expected and epochs==m["epochs"])
            count+=1
    require(count==5);r.update(status="PASS",isolated_package_decodes=count,exact_segments=count*8,independent_receipt_match=True)
    dump(pathlib.Path("WIDE-LIVE-ACCEPT.json"),r);print("WIDE_LIVE_ACCEPT|"+json.dumps(r,sort_keys=True),flush=True)
if __name__=="__main__":
    if sys.argv[1]=="build":build()
    elif sys.argv[1]=="run":run(sys.argv[2])
    elif sys.argv[1]=="play":play()
    else:raise SystemExit("unknown mode")
