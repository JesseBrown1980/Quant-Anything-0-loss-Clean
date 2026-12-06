#!/usr/bin/env python3
"""Continue accepted warm participant lineages at generations 4, 8 and 16."""
import collections,json,os,pathlib,subprocess,tempfile,shutil,tarfile,sys
import wide_live_learning as wl
import cross_corpus_generations as cg
from transfer_learning import W,sha,require,read_tar,tarwrite
P=pathlib.Path
src=P("participant-input");m=json.loads((src/"INPUT.json").read_text());people=m["participants"]
require(len(people)==4 and len({p["source_sha256"] for p in people})==3 and people[0]["source_sha256"]==people[1]["source_sha256"])
p=P("previous");c=json.loads((p/"CAPSULE.json").read_text());require(c["sha256"]==wl.sr.CAP)
old=read_tar(p/"CAPSULE.tar",c["sha256"],c["members"]);g=old["glyph.bin"];initial=old["cumulative_cold.bank"];require(sha(initial)==wl.sr.PIN)
live=(W/"ix-warm-live").resolve();dec=(W/"ix-warm-play").resolve()
worker=str(P(wl.lr.__file__).resolve())
start,end=map(int,sys.argv[1:3])
require((start,end) in ((2,4),(4,8),(8,16)))
accepted=P("prior-generation");r=json.loads((accepted/"RESULT.json").read_text())
require(r["status"]=="PASS")
require(r["scope"]==("FOUR_PARTICIPANT_WARM_EXCHANGE_FACTORIAL" if start==2 else "FOUR_PARTICIPANT_GENERATIONAL_WARM_EXCHANGE"))
if start!=2:require(r["generation"]==start)
require(sha((src/"INPUT.json").read_bytes())==r["input_manifest_sha256"])
require((accepted/"INPUT.json").read_bytes()==(src/"INPUT.json").read_bytes())
require(sha(g)==r["glyph_sha256"])
out=P("pilot-result");out.mkdir()
def dump(p,v):p.write_text(json.dumps(v,sort_keys=True,indent=2)+"\n")
def sample(p,k):
    b=(src/f"{p['id']:03}-{k}.bin").read_bytes()
    require(len(b)==p["samples"][k]["bytes"] and sha(b)==p["samples"][k]["sha256"])
    return b
def call(*args,raw=None,env=None):
    return subprocess.run([str(x) for x in args],input=raw,capture_output=True,check=True,env=env,timeout=900)
with tempfile.TemporaryDirectory() as td:
    root=P(td);glyph=root/"glyph.bin";glyph.write_bytes(g)
    env=dict(os.environ,LIVE_BANK_COST="delta")
    for k in ("WIDE_PREFIX","WARM_INITIAL_STATE","WARM_FINAL_STATE"):env.pop(k,None)
    def learn(stem,bank,raw,seed=None):
        require(len(raw)==8*wl.FRAME)
        bp=root/(stem+".bank");bp.write_bytes(bank)
        dest=root/stem;state=root/(stem+".state")
        e=dict(env,WARM_FINAL_STATE=str(state))
        if seed is not None:e["WARM_INITIAL_STATE"]=str(seed)
        z=call(live,"live-learn",glyph,bp,dest,worker,"bitmap","hybrid",raw=raw,env=e)
        paths=sorted(dest.glob("bank-*.bin"));blobs=[p.read_bytes() for p in paths]
        require(blobs[0]==bank)
        arc=(dest/"stream.bin").read_bytes()
        final,_=wl.lr.check_live(z.stdout.splitlines(),"hybrid",arc,raw,blobs)
        require(wl.dt.reference(g,blobs)[0]==(dest/"banks.pack").read_bytes())
        verify=root/"verify.state";e["WARM_FINAL_STATE"]=str(verify)
        back=call(dec,"wide-decode",glyph,"staged",*paths,raw=arc,env=e)
        require(back.stdout==raw and wl.rc.fields(back.stderr.splitlines()[-1])["state_sha256"]==final["state_sha256"])
        require(verify.read_bytes()==state.read_bytes());verify.unlink()
        a,b=wl.rc.parse(g,bank),wl.rc.parse(g,blobs[-1]);require(b[:len(a)]==a)
        shutil.rmtree(dest);bp.unlink()
        return blobs[-1],state,final
    def real(mode,bank,raw,state="cold"):
        bp=root/"eval.bank";bp.write_bytes(bank)
        return call(dec,"real-"+mode,glyph,bp,state,raw=raw,env=env)
    def pack_state(bank,state):
        bp=root/"pack.bank";bp.write_bytes(bank)
        packed={"original":call("xz","-3","-c",state).stdout}
        delta=root/"delta.bin";back=root/"back.bin"
        call(dec,"delta-sparse",glyph,bp,state,delta)
        packed["sparse"]=call("xz","-3","-c",delta).stdout
        delta.write_bytes(call("xz","-dc",raw=packed["sparse"]).stdout)
        call(dec,"delta-restore",glyph,bp,delta,back)
        require(back.read_bytes()==state.read_bytes());delta.unlink();back.unlink()
        mode=min(packed,key=lambda k:(len(packed[k]),k!="original"))
        return mode,packed[mode]
    current={};history=[]
    for row in r["rows"]:
        arm=row["arm"]
        if not arm.endswith("-warm"):continue
        i=row["id"];name=f"{i:03}-{arm}"
        pkg=accepted/(name+".tar")
        require(pkg.stat().st_size==row["package_bytes"] and sha(pkg.read_bytes())==row["package_sha256"])
        with tarfile.open(pkg,"r:") as t:
            ms=t.getmembers()
            require(len(ms)==4 and len({v.name for v in ms})==4 and all(v.isfile() and P(v.name).name==v.name for v in ms))
            members={v.name:t.extractfile(v).read() for v in ms}
        man=json.loads(members.pop("MANIFEST.json"))
        require(man==row["manifest"] and set(members)=={"bank.bin","stream.bin","state.xz"})
        require(man["members"]=={k:sha(v) for k,v in members.items()})
        bank=members["bank.bin"];bp=root/"restore.bank";bp.write_bytes(bank)
        raw=call("xz","-dc",raw=members["state.xz"]).stdout
        state=root/(name+".initial.state");packed=root/"restore.bin";packed.write_bytes(raw)
        if man["checkpoint_mode"]=="sparse":call(dec,"delta-restore",glyph,bp,packed,state)
        else:
            require(man["checkpoint_mode"]=="original");state.write_bytes(raw)
        require(sha(state.read_bytes())==man["state_sha256"])
        current[i,arm]=(bank,state)
    require(set(current)=={(i,a) for i in range(4) for a in ("isolated-warm","exchange-warm")})
    base=set(wl.rc.parse(g,initial))
    for generation in range(start+1,end+1):
        votes=collections.Counter();pairs={}
        for (i,arm),(bank,_) in current.items():
            if arm!="exchange-warm":continue
            exp=wl.rc.parse(g,bank);cursor=1024;seen=set()
            for level in cg.parse(g,bank):
                for a,b in level:
                    v=exp[a]+exp[b];require(v==exp[cursor]);cursor+=1
                    if v not in base:
                        require(v not in seen);seen.add(v);votes[v]+=1
                        pairs.setdefault(v,set()).add((exp[a],exp[b]))
        ranked=sorted(votes,key=lambda v:(-votes[v],sha(v)))
        next_states={}
        for p in people:
            i=p["id"]
            for arm in ("isolated-warm","exchange-warm"):
                parent,seed=current[i,arm];bank=parent;start_state=seed;gain=0;donor=None
                levels=cg.parse(g,parent);exp=wl.rc.parse(g,parent);idx={x:j for j,x in enumerate(exp)}
                if arm=="exchange-warm" and len(levels)<16 and len(exp)<2048:
                    for v in ranked:
                        if v in idx:continue
                        options=sorted((idx[a],idx[b]) for a,b in pairs[v] if a in idx and b in idx)
                        if not options:continue
                        proposal=wl.rc.bank(g,levels+[[options[0]]]);valid=sample(p,"validation")
                        gain=len(real("encode",parent,valid).stdout)+len(parent)-len(real("encode",proposal,valid).stdout)-len(proposal)
                        donor=sha(v)
                        if gain>0:
                            bank=proposal
                            pp=root/"parent.bank";cp=root/"child.bank";pp.write_bytes(parent);cp.write_bytes(bank)
                            start_state=root/"migrated.state";call(dec,"catalog-migrate",glyph,pp,cp,seed,start_state)
                        break
                stem=f"g{generation}-{i:03}-{arm}"
                key="g1" if generation%2 else "g2"
                final,state,f=learn(stem,bank,sample(p,key),start_state)
                rec={"generation":generation,"id":i,"arm":arm,"training_sample":key,"training_sha256":p["samples"][key]["sha256"],"parent_sha256":sha(parent),"bank_sha256":sha(final),"state_sha256":sha(state.read_bytes()),"import_accepted":bank!=parent,"donor":donor,"validation_gain":gain,"admissions":int(f["admissions"]),"native_state_sha256":f["state_sha256"],"catalog_ids":len(wl.rc.parse(g,final))}
                history.append(rec);print("GENERATION_STEP|"+json.dumps(rec,sort_keys=True),flush=True)
                next_states[i,arm]=(final,state)
                if start_state!=seed:start_state.unlink()
                seed.unlink()
        current=next_states
    rows=[]
    for p in people:
        i=p["id"];test=sample(p,"test")
        for lineage in ("isolated","exchange"):
            final,state=current[i,lineage+"-warm"]
            for warm in (False,True):
                arm=lineage+("-warm" if warm else "-cold")
                stem=f"{i:03}-{arm}";use=state if warm else "cold"
                enc=real("encode",final,test,use);back=real("decode",final,enc.stdout,use)
                require(back.stdout==test and back.stderr==enc.stderr)
                members={"bank.bin":final,"stream.bin":enc.stdout};mode="cold";ck=0;state_sha=None
                if warm:
                    mode,packed=pack_state(final,state);members["state.xz"]=packed;ck=len(packed);state_sha=sha(state.read_bytes())
                man={"id":i,"arm":arm,"raw_bytes":len(test),"raw_sha256":sha(test),"state_sha256":state_sha,"checkpoint_mode":mode,"state_receipt":enc.stderr.decode().strip(),"members":{k:sha(v) for k,v in members.items()}}
                members["MANIFEST.json"]=(json.dumps(man,sort_keys=True)+"\n").encode()
                pkg=out/(stem+".tar");tarwrite(pkg,members)
                row={"id":i,"arm":arm,"payload_bytes":len(enc.stdout),"checkpoint_bytes":ck,"member_bytes":sum(map(len,members.values())),"package_bytes":pkg.stat().st_size,"package_sha256":sha(pkg.read_bytes()),"manifest":man}
                rows.append(row);print("GENERATION_EVAL|"+json.dumps({"generation":end,**row},sort_keys=True),flush=True)
            state.unlink()
    (out/"ix").write_bytes(dec.read_bytes());(out/"glyph.bin").write_bytes(g)
    dump(out/"RESULT.json",{"status":"PASS","scope":"FOUR_PARTICIPANT_GENERATIONAL_WARM_EXCHANGE","start_generation":start,"generation":end,"history":history,"rows":rows,"decoder_sha256":sha(dec.read_bytes()),"glyph_sha256":sha(g),"input_manifest_sha256":sha((src/"INPUT.json").read_bytes()),"prior_result_sha256":sha((accepted/"RESULT.json").read_bytes()),"selection_uses_cold_validation":True,"repeated_training_regions":True,"cold_evaluation_only":True,"neural_weights_retrained":False,"holdout_related_overlap_not_ruled_out":True})
