#!/usr/bin/env python3
"""Replay accepted G1 catalogs and retain exact native adaptive memory across G2."""
import collections,json,os,pathlib,subprocess,tempfile,shutil
import wide_live_learning as wl
import cross_corpus_generations as cg
from transfer_learning import W,sha,require,read_tar,tarwrite
P=pathlib.Path
src=P("participant-input");m=json.loads((src/"INPUT.json").read_text());people=m["participants"]
require(1<=len(people)<=12 and len({p["id"]//12 for p in people})==1)
accepted=P("accepted-population");prior=json.loads((accepted/"RESULT.json").read_text())
require(prior["status"]=="PASS" and prior["scope"]=="142_INDEPENDENT_CATALOGS_SELECTIVE_EXCHANGE")
proof=json.loads(P("accepted-play/PARTICIPANT-PLAY.json").read_text())
require(proof["status"]=="PASS" and proof["exact"]==284 and proof["participants"]==142)
require(sha((accepted/"INPUT.json").read_bytes())==prior["input_manifest_sha256"])
require(people==[p for p in json.loads((accepted/"INPUT.json").read_text())["participants"] if p["id"]//12==people[0]["id"]//12])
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
    # Reconstruct original population donor pool from independently accepted
    # generation-one banks. Replay only this shard's own training samples.
    base=set(wl.rc.parse(g,initial));votes=collections.Counter();pairs={}
    g1={x["id"]:x for x in prior["history"] if x["generation"]==1}
    g2={x["id"]:x for x in prior["history"] if x["generation"]==2}
    require(set(g1)==set(g2)==set(range(142)))
    for i in range(142):
        bank=(accepted/f"{i:03}-g1.bank").read_bytes()
        require(sha(bank)==g1[i]["bank_sha256"])
        exp=wl.rc.parse(g,bank);cursor=1024
        for level in cg.parse(g,bank):
            for a,b in level:
                v=exp[a]+exp[b];require(v==exp[cursor]);cursor+=1
                if v not in base:
                    votes[v]+=1;pairs.setdefault(v,set()).add((exp[a],exp[b]))
    ranked=sorted(votes,key=lambda v:(-votes[v],sha(v)))
    require([{"sha256":sha(v),"votes":votes[v]} for v in ranked]==prior["donor_pool"])
    history=[];rows=[]
    for p in people:
        i=p["id"];parent,seed,f=learn(f"g1-{i}",initial,sample(p,"g1"))
        require(sha(parent)==g1[i]["bank_sha256"] and int(f["admissions"])==g1[i]["admissions"])
        levels=cg.parse(g,parent);exp=wl.rc.parse(g,parent);idx={x:j for j,x in enumerate(exp)}
        selected=parent;donor=None
        if len(levels)<16 and len(exp)<2048:
            for v in ranked:
                if v in idx:continue
                opts=sorted((idx[a],idx[b]) for a,b in pairs[v] if a in idx and b in idx)
                if not opts:continue
                donor=sha(v);proposal=wl.rc.bank(g,levels+[[opts[0]]])
                if g2[i]["import_accepted"]:selected=proposal
                break
        require(donor==g2[i]["import_sha256"] and (selected!=parent)==g2[i]["import_accepted"])
        rec={"id":i,"g1_bank_sha256":sha(parent),"g1_state_sha256":sha(seed.read_bytes()),"g1_admissions":int(f["admissions"]),"accepted_original_import":selected!=parent,"donor":donor,"original_validation_gain":g2[i]["validation_gain"]}
        history.append(rec);print("POPULATION_G1|"+json.dumps(rec,sort_keys=True),flush=True)
        for exchange in (False,True):
            bank=selected if exchange else parent
            start=seed
            if bank!=parent:
                pp=root/"parent.bank";cp=root/"child.bank";pp.write_bytes(parent);cp.write_bytes(bank)
                start=root/"migrated.state";call(dec,"catalog-migrate",glyph,pp,cp,seed,start)
            lineage="exchange" if exchange else "isolated"
            final,state,f=learn(f"{i:03}-{lineage}",bank,sample(p,"g2"),start)
            test=sample(p,"test")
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
                row={"id":i,"arm":arm,"import_accepted":exchange and bank!=parent,"admissions":int(f["admissions"]),"payload_bytes":len(enc.stdout),"checkpoint_bytes":ck,"member_bytes":sum(map(len,members.values())),"package_bytes":pkg.stat().st_size,"package_sha256":sha(pkg.read_bytes()),"manifest":man}
                rows.append(row);print("POPULATION_EVAL|"+json.dumps(row,sort_keys=True),flush=True)
            state.unlink()
            if bank!=parent:start.unlink()
        seed.unlink()
    (out/"ix").write_bytes(dec.read_bytes());(out/"glyph.bin").write_bytes(g)
    dump(out/"RESULT.json",{"status":"PASS","scope":"142_POPULATION_WARM_SHARD","shard":people[0]["id"]//12,"history":history,"rows":rows,"decoder_sha256":sha(dec.read_bytes()),"glyph_sha256":sha(g),"input_manifest_sha256":sha((src/"INPUT.json").read_bytes()),"original_population_result_sha256":sha((accepted/"RESULT.json").read_bytes()),"original_acceptance_sha256":sha(P("accepted-play/PARTICIPANT-PLAY.json").read_bytes()),"cold_evaluation_only":True,"neural_weights_retrained":False,"holdout_related_overlap_not_ruled_out":True})
