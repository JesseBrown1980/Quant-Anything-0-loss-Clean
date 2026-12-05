#!/usr/bin/env python3
"""Controlled replay of PR84 data using warmed-state recursive learning.
Each arm/round freezes its whole candidate library before warming. No
predictor state is carried across a change of global address map.
"""
import os,json,pathlib,struct,subprocess,sys,tempfile
import bitmap_probes as bp
import shared_recursive_ranking as sr
import recursive_continuous as rc
from cross_corpus_generations import parse,pool
from transfer_learning import W,sha,require,read_tar
from variable_external_learning import expand,bank
FRAME=65520
INPUT_PIN="093bc99624f23f94e1b18d2aa8d92a00da022026a0b5f4e4453f39b346b3c7ae"
def dump(p,x):p.write_text(json.dumps(x,sort_keys=True)+"\n")
def build():
    bp.build()
    s=(W/"ix-bitmap.rs").read_text()
    marker="fn switch_run(enc:bool,"
    require(s.count(marker)==1)
    s=s.replace(marker,pathlib.Path(__file__).with_name("ix_continuous_learning.rs").read_text()+"\n"+marker,1)
    marker='  "stream-encode" if a.len()>=6=>'
    require(s.count(marker)==1)
    s=s.replace(marker,'''  "learn-trials" if a.len()>=5=>{
    let bitmap=match a[3].as_str(){"bitmap"=>true,"copy"=>false,_=>return Err(bad())};
    let lib=SwitchLibrary::load(&dict,&a[4..])?;
    ix_learning_trials(&mut dict,&lib,bitmap)
  },
'''+marker,1)
    (W/"ix-learning.rs").write_text(s)
def command(args,data):
    env=dict(os.environ);env.pop("IX_PROBE_MODE",None);env.pop("IX_SHARED_LOAD",None)
    return subprocess.run(args,input=data,capture_output=True,check=True,timeout=300,env=env)
def library(root,blobs):
    require(1<=len(blobs)<=5)
    paths=[]
    for i,b in enumerate(blobs):
        p=root/f"trial-{i}.bank";p.write_bytes(b);paths.append(str(p))
    return paths
def trials(root,paths,raw,mode):
    p=command([str(root/"learn"),"learn-trials",str(root/"glyph.bin"),mode,*paths],raw)
    lines=p.stdout.splitlines()
    require(len(lines)==len(paths)+1 and all(v.startswith(b"LEARN_TRIAL|") for v in lines[:-1]))
    scores=[rc.fields(v) for v in lines[:-1]]
    require(all(int(v["bank"])==i and int(v["cost"])>=4 for i,v in enumerate(scores)))
    require(lines[-1].startswith(b"LEARN_BOUNDARY|"))
    boundary=rc.fields(lines[-1])
    require(boundary["warm_sha256"]==sha(raw[:2*FRAME]) and boundary["eval_sha256"]==sha(raw[2*FRAME:]))
    stderr=p.stderr.splitlines()
    require(len(stderr)==2 and stderr[0].startswith(b"IX_LOAD|") and stderr[1].startswith(b"LEARN_WORK|"))
    work=rc.fields(stderr[1]);require(int(work["calls"])+int(work["hits"])==len(paths))
    require(int(work["full_clones"])==(len(paths) if mode=="copy" else 0))
    return scores,boundary,{k:int(v) for k,v in work.items()}
def replay(root,paths,raw,k,score):
    schedule=root/"schedule";schedule.write_bytes(struct.pack("<IB",2*FRAME,0)+struct.pack("<IB",FRAME,k))
    exe=str(root/"ix");glyph=str(root/"glyph.bin")
    e=command([exe,"stream-encode",glyph,"continuous",str(schedule),*paths],raw)
    arc=e.stdout;require(arc[:8]==b"IXCONT16")
    pos=81
    for length,route in ((2*FRAME,0),(FRAME,k)):
        require(struct.unpack_from("<IB",arc,pos)==(length,route));pos+=5
        for _ in range(length//FRAME):
            count,size=struct.unpack_from("<II",arc,pos)
            payload=arc[pos+40:pos+40+size];pos+=40+size
            require(len(payload)==size and count>0)
    require(pos==len(arc) and size==int(score["cost"]) and count==int(score["symbols"]) and sha(payload)==score["payload_sha256"])
    d=command([exe,"stream-decode",glyph,*paths],arc)
    require(d.stdout==raw and e.stderr.replace(b"phase=encode",b"phase=decode")==d.stderr)
    return {"archive_sha256":sha(arc),"archive_bytes":len(arc),"raw_sha256":sha(raw),"receipt":rc.fields(e.stderr)}
def run(mode):
    require(mode in ("copy","bitmap"))
    source=pathlib.Path("previous");c=json.loads((source/"CAPSULE.json").read_text())
    require(c["sha256"]==sr.CAP and c["generation"]==3)
    items=read_tar(source/"CAPSULE.tar",c["sha256"],c["members"])
    g=items["glyph.bin"];initial=items["cumulative_cold.bank"];require(sha(initial)==sr.PIN and len(items["ix"])==461288)
    levels0=parse(g,initial)
    ip=pathlib.Path("new-input");q=json.loads((ip/"INPUT.json").read_text());require(q["sha256"]==INPUT_PIN)
    data=read_tar(ip/"INPUT.tar",q["sha256"],q["members"])
    require(set(data)=={f"{d}-{j}.bin" for d in sr.FILES for j in range(4)})
    out=pathlib.Path("result");out.mkdir();ranker=sr.Ranker(mode=="bitmap");domains={}
    total={"calls":0,"hits":0,"full_clones":0,"peak_reserved_bytes":0}
    exact=0;logical=0
    with tempfile.TemporaryDirectory() as t:
        root=pathlib.Path(t);(root/"glyph.bin").write_bytes(g)
        for name,blob in (("ix",items["ix"]),("learn",(W/"ix-learning").read_bytes())):
            p=root/name;p.write_bytes(blob);p.chmod(0o700)
        def probe(blobs,raw):
            nonlocal logical
            paths=library(root,blobs);scores,boundary,work=trials(root,paths,raw,mode)
            logical+=len(blobs)
            for k in ("calls","hits","full_clones"):total[k]+=work[k]
            total["peak_reserved_bytes"]=max(total["peak_reserved_bytes"],work["reserved_bytes"])
            return paths,scores,boundary
        for d in sr.FILES:
            states={a:list(levels0) for a in sr.ARMS};tried={a:set() for a in sr.ARMS};rounds=[]
            for j in (1,2):
                cal,learn=data[f"{d}-{j-1}.bin"],data[f"{d}-{j}.bin"]
                pools={a:pool(root,g,states[a],cal,tried[a]) for a in sr.ARMS}
                budget=min(4,*(len(v[0]) for v in pools.values()));require(budget>0)
                row={"round":j,"budget":budget,"arms":{}}
                raw=cal[:2*FRAME]+learn[:FRAME]
                for a in sr.ARMS:
                    levels=states[a];old=bank(g,levels);eligible,h=pools[a]
                    chosen,rank=ranker.select(a,eligible,expand(g,levels),budget)
                    require(len(chosen)==budget and len({p for p,n in chosen})==budget)
                    blobs=[old]+[bank(g,levels+[[p]]) for p,n in chosen]
                    paths,scores,boundary=probe(blobs,raw)
                    costs=[int(v["cost"])+len(b) for v,b in zip(scores,blobs)]
                    winner=min(range(len(costs)),key=lambda k:(costs[k],k))
                    require(winner==0 or costs[winner]<costs[0])
                    # Verify baseline and selected path with the unchanged native decoder.
                    ref=replay(root,paths,raw,0,scores[0]);exact+=1
                    win=ref if winner==0 else replay(root,paths,raw,winner,scores[winner])
                    if winner:exact+=1;states[a]=levels+[[chosen[winner-1][0]]]
                    for p,n in chosen:tried[a].add(p)
                    require(states[a][:len(levels)]==levels and bank(g,states[a])==blobs[winner])
                    row["arms"][a]={"ranking":rank,"discovery_sha256":h,"chosen":chosen,"scores":scores,"costs":costs,
                       "warm_boundary":boundary,"winner":winner,"gain":costs[0]-costs[winner],"baseline":ref,"committed":win,
                       "bank_sha256":sha(blobs[winner])}
                rounds.append(row)
            # All canonical decisions are fixed before holdout scoring.
            blobs=[initial]+[bank(g,states[a]) for a in sr.ARMS]
            raw=data[f"{d}-2.bin"][:2*FRAME]+data[f"{d}-3.bin"][:FRAME]
            paths,scores,boundary=probe(blobs,raw)
            costs=[int(v["cost"])+len(b) for v,b in zip(scores,blobs)]
            final={}
            for i,a in enumerate(("baseline",*sr.ARMS)):
                replayed=replay(root,paths,raw,i,scores[i]);exact+=1
                if i:(out/f"{d}-{a}.bank").write_bytes(blobs[i])
                final[a]={"bank_sha256":sha(blobs[i]),"cost":costs[i],"gain":costs[0]-costs[i],
                   "score":scores[i],"replay":replayed}
            domains[d]={"rounds":rounds,"holdout_boundary":boundary,"final":final}
    require(logical==total["calls"]+total["hits"])
    if mode=="copy":require(total["calls"]==total["full_clones"]==logical)
    else:require(total["full_clones"]==0)
    receipt={"scope":"WARMED_CONTINUOUS_RECURSIVE_NEURAL_QUANT_LEARNING","domains":domains,
       "input_sha256":INPUT_PIN,"parent_capsule_sha256":sr.CAP,"exact_stream_roundtrips":exact,
       "logical_trial_paths":logical,"warm_bytes":2*FRAME,"evaluation_bytes":FRAME,
       "holdout_gains":{a:sum(v["final"][a]["gain"] for v in domains.values()) for a in sr.ARMS},
       "reused_pr84_inputs":True,"global_library_frozen_per_round":True,"state_carried_across_library_changes":False,
       "cost_scope":"RANGE_PAYLOAD_PLUS_SELECTED_BANK_NOT_WHOLE_LIBRARY_PACKAGE",
       "decoder_model_bytes":0,"trial_state_bytes":0,"original_weights_updated":False,"promotion":"NONE_AUTOMATIC"}
    dump(out/"RANKING.json",receipt)
    dump(out/"COUNTS.json",{"mode":mode,**total,**ranker.stats})
    print("CONTINUOUS_LEARNING|"+json.dumps(receipt,sort_keys=True),flush=True)
if __name__=="__main__":
    if sys.argv[1]=="build":build()
    elif sys.argv[1]=="run":run(sys.argv[2])
    else:raise SystemExit("unknown operation")
