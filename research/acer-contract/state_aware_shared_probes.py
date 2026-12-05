#!/usr/bin/env python3
"""Controlled rerun of PR80 inputs: causal first-frame trials from the actual
predictor state, with exact sharing of base tokenization and identical paths.
Trial predictors are private clones; the committed state is never mutated by
selection. Existing IXCONT16 format and native decoder remain compatible.
"""
import json,os,pathlib,struct,subprocess,sys,tarfile,tempfile,time
import selective_shared_activation as sa
import recursive_continuous as rc
from transfer_learning import W,N,sha,require,read_tar,tarwrite
ARMS=("base","reset_probe","state_direct","state_shared")
BLOCK=250000
FRAME=65520
def dump(p,x):p.write_text(json.dumps(x,sort_keys=True)+"\n")
def build():
    sa.build()
    s=(W/"ix-selective.rs").read_text()
    def change(a,b):
        nonlocal s
        require(s.count(a)==1);s=s.replace(a,b,1)
    for name in ("Prior","Learner","IxLearner"):
        change("struct "+name+"{","#[derive(Clone)]\nstruct "+name+"{")
    probe=r'''
// Each score is an exact range payload for the first physical frame.
// All trials begin at the same snapshot. Full vectors are keys, not hashes.
fn ix_probe(state:&IxLearner,dict:&mut GlyphDict,lib:&SwitchLibrary,b:&[u8],
            shared:bool,segment:usize)->io::Result<(usize,usize)>{
 let base=if shared{Some(dict.tokenize(b))}else{None};
 let mut cache:HashMap<Vec<usize>,usize>=HashMap::new();
 let mut scores=Vec::new();let mut hits=0usize;let mut calls=0usize;
 for k in 0..lib.banks.len(){
  let local=if let Some(tokens)=&base{
   let mut v=tokens.clone();
   for level in &lib.banks[k].levels{v=IxBank::replace(&v,level);}
   v
  }else{lib.banks[k].tokenize(dict,b)};
  let ids=local.iter().map(|&x|lib.maps[k][usize::from(x)]).collect::<Vec<_>>();
  let mut back=Vec::new();
  for &x in &ids{back.extend_from_slice(&lib.exp[x]);}
  if back!=b{return Err(bad());}
  let size=if shared&&cache.contains_key(&ids){hits+=1;cache[&ids]}else{
   let mut trial=state.clone();
   let mut e=OnlineEnc::new();
   for &x in &ids{trial.put(x,&mut e);}
   let n=e.finish().len();calls+=1;
   if shared{cache.insert(ids,n);}
   n
  };
  scores.push(size);
 }
 let best=(0..scores.len()).min_by_key(|&k|(scores[k],k)).ok_or_else(bad)?;
 eprintln!("IX_PROBE|segment={segment}|route={best}|cost={}|scores={}|tokenizations={}|trial_encodes={calls}|path_hits={hits}",
  scores[best],scores.iter().map(|x|x.to_string()).collect::<Vec<_>>().join(","),if shared{1}else{lib.banks.len()});
 Ok((best,scores[best]))
}
'''
    change("fn switch_run(enc:bool,",probe+"\nfn switch_run(enc:bool,")
    change(" let mut state=switch_new()?;let mut inits=",''' let selector=if enc{std::env::var("IX_PROBE_MODE").unwrap_or_else(|_|"base".to_string())}else{"base".to_string()};
 if !matches!(selector.as_str(),"base"|"reset"|"state-direct"|"state-shared"){return Err(bad());}
 if selector!="base"&&reset{return Err(bad());}
 let mut state=switch_new()?;let mut inits=''')
    change("  let (n,k)=if enc{plan[j]}else{","  let (n,mut k)=if enc{plan[j]}else{")
    change("  if previous.is_some_and(|v|v!=k){switches+=1;}previous=Some(k);",'''  let mut expected_cost=None;
  if enc&&selector!="base"{
   let len=n.min(W);
   let b=input.get(pos..pos.checked_add(len).ok_or_else(bad)?).ok_or_else(bad)?;
   let cold;
   let snapshot=if selector=="reset"{cold=switch_new()?;&cold}else{&state};
   let (route,cost)=ix_probe(snapshot,&mut dict,&lib,b,selector!="state-direct",j)?;
   k=route;
   if selector!="reset"{expected_cost=Some(cost);}
  }
  if previous.is_some_and(|v|v!=k){switches+=1;}previous=Some(k);''')
    change("    let payload=e.finish();symbols+=local.len();","    let payload=e.finish();if let Some(cost)=expected_cost.take(){if payload.len()!=cost{return Err(bad());}}symbols+=local.len();")
    (W/"ix-state-probes.rs").write_text(s)
def freeze():
    # Reuse the original seven accepted banks, not any new learning.
    (W/"ix-selective").write_bytes((W/"ix-state-probes").read_bytes())
    sa.freeze()
def invoke(args,raw,mode):
    env=dict(os.environ);env["IX_SHARED_LOAD"]="1";env["IX_PROBE_MODE"]=mode
    start=time.monotonic_ns()
    p=subprocess.run(args,input=raw,capture_output=True,check=True,timeout=600,env=env)
    elapsed=time.monotonic_ns()-start
    lines=p.stderr.splitlines()
    require(len(lines)>=2 and lines[0].startswith(b"IX_LOAD|") and lines[-1].startswith(b"IX_CONT|"))
    probes=[rc.fields(x) for x in lines[1:-1]]
    require(all(x.startswith(b"IX_PROBE|") for x in lines[1:-1]))
    return p.stdout,rc.fields(lines[0]),rc.fields(lines[-1]),probes,elapsed
def validate(probes,shared):
    require(len(probes)==24)
    for j,r in enumerate(probes):
        scores=list(map(int,r["scores"].split(",")))
        require(len(scores)==7 and int(r["segment"])==j)
        k=min(range(7),key=lambda k:(scores[k],k))
        require(int(r["route"])==k and int(r["cost"])==scores[k])
        require(int(r["tokenizations"])==(1 if shared else 7))
        require(int(r["trial_encodes"])+int(r["path_hits"])==7)
        if not shared:require(int(r["trial_encodes"])==7)
def encode():
    f=pathlib.Path("frozen");p=json.loads((f/"BANKS.json").read_text())
    items=read_tar(f/"BANKS.tar",p["sha256"],p["members"])
    s=pathlib.Path("samples");q=json.loads((s/"SAMPLES.json").read_text())
    data=read_tar(s/"SAMPLES.tar",q["sha256"],q["members"])
    require(set(data)=={f"{d}-{j}.bin" for d in sa.FILES for j in range(2)})
    pieces=[data[f"{d}-{j}.bin"][off:off+BLOCK] for j in range(2) for off in range(0,N,BLOCK) for d in sa.FILES]
    raw=b"".join(pieces);require(len(raw)==6*N and len(pieces)==24)
    out=pathlib.Path("packages");out.mkdir();report={};timing={}
    with tempfile.TemporaryDirectory() as t:
        root=pathlib.Path(t);exe=root/"ix";exe.write_bytes(items["ix"]);exe.chmod(0o700)
        glyph=root/"glyph.bin";glyph.write_bytes(items["glyph.bin"]);paths=[]
        for j in range(7):
            name=f"bank-{j:02}.bin";path=root/name;path.write_bytes(items[name]);paths.append(str(path))
        schedule=root/"schedule";schedule.write_bytes(struct.pack("<IB",BLOCK,0)*24)
        args=[str(exe),"stream-encode",str(glyph),"continuous",str(schedule),*paths]
        direct=None
        for arm,mode in zip(ARMS,("base","reset","state-direct","state-shared")):
            arc,load,r,probes,ns=invoke(args,raw,mode)
            require(r["raw_sha256"]==sha(raw) and r["initializations"]=="1" and r["segments"]=="24")
            if arm=="base":require(not probes)
            else:validate(probes,arm!="state_direct")
            if arm=="state_direct":direct=(arc,r,probes)
            if arm=="state_shared":
                require(direct is not None and arc==direct[0] and r==direct[1])
                for a,b in zip(probes,direct[2]):
                    require(all(a[k]==b[k] for k in ("segment","route","cost","scores")))
            # Check actual recorded routes directly in the unchanged stream.
            pos=81;route=[]
            for piece in pieces:
                n,k=struct.unpack_from("<IB",arc,pos);pos+=5
                require(n==len(piece));route.append(k)
                remaining=n
                while remaining:
                    count,size=struct.unpack_from("<II",arc,pos)
                    require(count>0 and size>=4);pos+=40+size;remaining-=min(remaining,FRAME)
            require(pos==len(arc) and route==([0]*24 if not probes else [int(x["route"]) for x in probes]))
            members={**items,"stream.bin":arc}
            manifest={"arm":arm,"members":{k:sha(v) for k,v in members.items()},"receipt":r,"route":route}
            members["MANIFEST.json"]=(json.dumps(manifest,sort_keys=True)+"\n").encode()
            path=out/f"{arm}.tar";tarwrite(path,members)
            report[arm]={"archive_bytes":len(arc),"archive_sha256":sha(arc),"package_bytes":path.stat().st_size,
                "package_sha256":sha(path.read_bytes()),"manifest_sha256":sha(members["MANIFEST.json"]),
                "receipt":r,"route":route,"probes":probes,"load":load}
            timing[arm]=ns
    dump(out/"BUILD.json",{"arms":report,"raw_sha256":sha(raw),"raw_bytes":len(raw),"decoder_sha256":sha(items["ix"]),
        "input_sha256":q["sha256"],"bank_sha256":p["sha256"],"previously_evaluated_inputs":True})
    dump(out/"TIMING.json",timing)
def play():
    p=pathlib.Path("packages");build=json.loads((p/"BUILD.json").read_text());require(set(build["arms"])==set(ARMS))
    # Accepted PR77 engine is a second, unchanged decoder, independently authenticated.
    a=pathlib.Path("accepted");c=json.loads((a/"BANKS.json").read_text())
    old=read_tar(a/"BANKS.tar",c["sha256"],c["members"]);require(len(old["ix"])==461288)
    results={};timings={};rejected=[]
    with tempfile.TemporaryDirectory() as t:
        root=pathlib.Path(t);old_exe=root/"old-ix";old_exe.write_bytes(old["ix"]);old_exe.chmod(0o700)
        for arm in ARMS:
            r=build["arms"][arm];path=p/f"{arm}.tar"
            require(sha(path.read_bytes())==r["package_sha256"] and path.stat().st_size==r["package_bytes"])
            with tarfile.open(path,"r:") as z:
                ms=z.getmembers();require(len(ms)==11 and len({m.name for m in ms})==11 and all(m.isfile() and 0<m.size<=16*N for m in ms))
                items={m.name:z.extractfile(m).read() for m in ms}
            mb=items.pop("MANIFEST.json");require(sha(mb)==r["manifest_sha256"]);m=json.loads(mb)
            require(m["arm"]==arm and m["route"]==r["route"] and m["receipt"]==r["receipt"])
            require(set(items)==set(m["members"]) and all(sha(v)==m["members"][k] for k,v in items.items()))
            require(sha(items["ix"])==build["decoder_sha256"])
            exe=root/"ix";exe.write_bytes(items["ix"]);exe.chmod(0o700)
            glyph=root/"glyph.bin";glyph.write_bytes(items["glyph.bin"]);require(items["glyph.bin"]==old["glyph.bin"])
            paths=[]
            for j in range(7):
                k=f"bank-{j:02}.bin";v=items[k];require(v==old[k]);f=root/k;f.write_bytes(v);paths.append(str(f))
            arc=items["stream.bin"];require(sha(arc)==r["archive_sha256"])
            args=[str(exe),"stream-decode",str(glyph),*paths]
            b,load,receipt,probes,ns=invoke(args,arc,"base")
            expected=dict(r["receipt"]);expected["phase"]="decode"
            require(not probes and receipt==expected and len(b)==build["raw_bytes"] and sha(b)==build["raw_sha256"])
            legacy=subprocess.run([str(old_exe),*args[1:]],input=arc,capture_output=True,check=True,timeout=600)
            require(legacy.stdout==b and rc.fields(legacy.stderr)==expected)
            if arm!="base":validate(r["probes"],arm!="state_direct")
            if arm=="state_shared":
                direct=build["arms"]["state_direct"]
                require(r["archive_sha256"]==direct["archive_sha256"] and r["route"]==direct["route"])
                for x,y in zip(r["probes"],direct["probes"]):require(all(x[k]==y[k] for k in ("segment","route","cost","scores")))
                for label,bad in (("magic",b"X"+arc[1:]),("truncated",arc[:-1]),("trailing",arc+b"X")):
                    z=subprocess.run(args,input=bad,capture_output=True,timeout=600)
                    require(z.returncode!=0 and not z.stdout);rejected.append(label)
            results[arm]=r;timings[arm]=ns
    out={"status":"PASS","scope":"STATE_AWARE_SHARED_FIRST_FRAME_PROBE_CONTROLLED_RERUN",
      "arms":results,"exact_stream_decodes":8,"exact_segment_decodes":192,
      "direct_shared_candidate_score_matches":168,"direct_shared_archive_match":True,
      "direct_shared_routes_match":24,"negative_controls":rejected,"previously_evaluated_inputs":True,
      "same_wire_format":True,"decoder_trial_state_bytes":0,"no_learning":True,
      "state_vs_reset_archive_gain":results["reset_probe"]["archive_bytes"]-results["state_shared"]["archive_bytes"],
      "state_vs_base_archive_gain":results["base"]["archive_bytes"]-results["state_shared"]["archive_bytes"],
      "direct_tokenization_calls":sum(int(x["tokenizations"]) for x in results["state_direct"]["probes"]),
      "shared_tokenization_calls":sum(int(x["tokenizations"]) for x in results["state_shared"]["probes"]),
      "direct_trial_encodes":sum(int(x["trial_encodes"]) for x in results["state_direct"]["probes"]),
      "shared_trial_encodes":sum(int(x["trial_encodes"]) for x in results["state_shared"]["probes"]),
      "promotion":"NONE_AUTOMATIC"}
    dump(pathlib.Path("STATE-PROBE-ACCEPT.json"),out);dump(pathlib.Path("PLAY-TIMING.json"),timings)
    print("STATE_PROBE_ACCEPT|"+json.dumps(out,sort_keys=True),flush=True)
if __name__=="__main__":
    {"build":build,"freeze":freeze,"encode":encode,"play":play}[sys.argv[1]]()
