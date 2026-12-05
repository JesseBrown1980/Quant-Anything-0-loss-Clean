#!/usr/bin/env python3
"""Four participants, including duplicate entries; two generations.
Matched two-by-two memory and exchange controls. Same donor choice for
warm and cold, selected only on validation bytes.
"""
import collections,json,os,pathlib,subprocess,tempfile,shutil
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
    first={};votes=collections.Counter();pairs={};base=set(wl.rc.parse(g,initial));history=[]
    for p in people:
        i=p["id"];bank,state,f=learn(f"g1-{i}",initial,sample(p,"g1"))
        first[i]=(bank,state)
        exp=wl.rc.parse(g,bank);cursor=1024
        for level in cg.parse(g,bank):
            for a,b in level:
                body=exp[a]+exp[b];require(body==exp[cursor]);cursor+=1
                if body not in base:
                    votes[body]+=1;pairs.setdefault(body,set()).add((exp[a],exp[b]))
        mode,packed=pack_state(bank,state)
        (out/f"g1-{i}.bank").write_bytes(bank);(out/f"g1-{i}.xz").write_bytes(packed)
        rec={"id":i,"g1_bank_sha256":sha(bank),"g1_state_sha256":sha(state.read_bytes()),"g1_checkpoint_mode":mode,"g1_checkpoint_bytes":len(packed),"g1_admissions":int(f["admissions"])}
        history.append(rec);print("WARM_G1|"+json.dumps(rec,sort_keys=True),flush=True)
    ranked=sorted(votes,key=lambda x:(-votes[x],sha(x)))
    rows=[]
    for p in people:
        i=p["id"];parent,seed=first[i];levels=cg.parse(g,parent);exp=wl.rc.parse(g,parent);idx={x:j for j,x in enumerate(exp)}
        selected=parent;gain=0;donor=None
        if len(levels)<16 and len(exp)<2048:
            for v in ranked:
                if v in idx:continue
                options=sorted((idx[a],idx[b]) for a,b in pairs[v] if a in idx and b in idx)
                if not options:continue
                proposal=wl.rc.bank(g,levels+[[options[0]]]);valid=sample(p,"validation")
                gain=len(real("encode",parent,valid).stdout)+len(parent)-len(real("encode",proposal,valid).stdout)-len(proposal)
                donor=sha(v)
                if gain>0:selected=proposal
                break
        for exchange in (False,True):
            bank=selected if exchange else parent
            start=seed
            if bank!=parent:
                pp=root/"parent.bank";cp=root/"child.bank";pp.write_bytes(parent);cp.write_bytes(bank)
                start=root/"migrated.state";call(dec,"catalog-migrate",glyph,pp,cp,seed,start)
            for warm in (False,True):
                arm=("exchange" if exchange else "isolated")+"-"+("warm" if warm else "cold")
                stem=f"{i:03}-{arm}"
                final,state,f=learn(stem,bank,sample(p,"g2"),start if warm else None)
                test=sample(p,"test")
                use=state if warm else "cold"
                enc=real("encode",final,test,use);back=real("decode",final,enc.stdout,use)
                require(back.stdout==test and back.stderr==enc.stderr)
                members={"bank.bin":final,"stream.bin":enc.stdout}
                mode="cold";ck=0;state_sha=None
                if warm:
                    mode,packed=pack_state(final,state);members["state.xz"]=packed;ck=len(packed);state_sha=sha(state.read_bytes())
                man={"id":i,"arm":arm,"raw_bytes":len(test),"raw_sha256":sha(test),"state_sha256":state_sha,"checkpoint_mode":mode,"state_receipt":enc.stderr.decode().strip(),"members":{k:sha(v) for k,v in members.items()}}
                members["MANIFEST.json"]=(json.dumps(man,sort_keys=True)+"\n").encode()
                pkg=out/(stem+".tar");tarwrite(pkg,members)
                row={"id":i,"arm":arm,"import_accepted":exchange and bank!=parent,"donor":donor if exchange else None,"validation_gain":gain if exchange else 0,"admissions":int(f["admissions"]),"payload_bytes":len(enc.stdout),"checkpoint_bytes":ck,"member_bytes":sum(map(len,members.values())),"package_bytes":pkg.stat().st_size,"package_sha256":sha(pkg.read_bytes()),"manifest":man}
                rows.append(row);print("WARM_PILOT|"+json.dumps(row,sort_keys=True),flush=True)
                state.unlink()
            if bank!=parent:start.unlink()
        seed.unlink()
    (out/"ix").write_bytes(dec.read_bytes());(out/"glyph.bin").write_bytes(g)
    dump(out/"RESULT.json",{"status":"PASS","scope":"FOUR_PARTICIPANT_WARM_EXCHANGE_FACTORIAL","history":history,"rows":rows,"donor_count":len(votes),"decoder_sha256":sha(dec.read_bytes()),"glyph_sha256":sha(g),"input_manifest_sha256":sha((src/"INPUT.json").read_bytes()),"selection_uses_cold_validation":True,"neural_weights_retrained":False,"holdout_related_overlap_not_ruled_out":True})
