#!/usr/bin/env python3
"""All 142 identities interleaved into one persistent native learner."""
import collections,json,os,pathlib,subprocess,tempfile,shutil
import wide_live_learning as wl
import cross_corpus_generations as cg
from transfer_learning import W,sha,require,read_tar,tarwrite
P=pathlib.Path
src=P("participant-input");m=json.loads((src/"INPUT.json").read_text());people=m["participants"]
require([p["id"] for p in people]==list(range(142)))
accepted=P("accepted-population");prior=json.loads((accepted/"RESULT.json").read_text())
proof=json.loads(P("accepted-play/PARTICIPANT-PLAY.json").read_text())
require(prior["status"]=="PASS" and prior["scope"]=="142_INDEPENDENT_CATALOGS_SELECTIVE_EXCHANGE")
require(proof["status"]=="PASS" and proof["exact"]==284 and proof["participants"]==142)
require((accepted/"INPUT.json").read_bytes()==(src/"INPUT.json").read_bytes())
require(sha((src/"INPUT.json").read_bytes())==prior["input_manifest_sha256"])
p=P("previous");c=json.loads((p/"CAPSULE.json").read_text());require(c["sha256"]==wl.sr.CAP)
old=read_tar(p/"CAPSULE.tar",c["sha256"],c["members"]);g=old["glyph.bin"];initial=old["cumulative_cold.bank"];require(sha(initial)==wl.sr.PIN)
live=(W/"ix-warm-live").resolve();dec=(W/"ix-warm-play").resolve()
worker=str(P(wl.lr.__file__).resolve())
out=P("collective-result");out.mkdir()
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
    # Every round exposes exactly one frame per participant, interleaved
    # deterministically. Every 8 frames use the existing native admission
    # mechanism; there is exactly one shared bank and predictor lineage.
    bank=initial;state=None;history=[]
    for gen in (1,2):
        key=f"g{gen}";frames=[]
        source={p["id"]:sample(p,key) for p in people}
        require(all(len(v)==8*wl.FRAME for v in source.values()))
        for j in range(8):
            order=list(range(142))
            shift=(j*17+(gen-1)*71)%142
            order=order[shift:]+order[:shift]
            for i in order:frames.append((i,j,source[i][j*wl.FRAME:(j+1)*wl.FRAME]))
        require(len(frames)==1136 and len({(i,j) for i,j,b in frames})==1136)
        require(all(len(b)==wl.FRAME for i,j,b in frames))
        for k in range(0,len(frames),8):
            batch=frames[k:k+8];raw=b"".join(b for i,j,b in batch)
            before=sha(bank);old_state=state
            bank,state,f=learn(f"g{gen}-b{k//8:03}",bank,raw,state)
            rec={"generation":gen,"batch":k//8,"exposures":[[i,j] for i,j,b in batch],"raw_sha256":sha(raw),"parent_bank_sha256":before,"bank_sha256":sha(bank),"state_sha256":sha(state.read_bytes()),"native_state_sha256":f["state_sha256"],"admissions":int(f["admissions"]),"catalog_ids":len(wl.rc.parse(g,bank))}
            history.append(rec);print("UNIFIED_BATCH|"+json.dumps(rec,sort_keys=True),flush=True)
            if old_state is not None:old_state.unlink()
        del source,frames
        mode,packed=pack_state(bank,state)
        (out/f"g{gen}.bank").write_bytes(bank);(out/f"g{gen}.xz").write_bytes(packed)
        dump(out/f"g{gen}.json",{"generation":gen,"checkpoint_mode":mode,"checkpoint_bytes":len(packed),"bank_sha256":sha(bank),"state_sha256":sha(state.read_bytes()),"checkpoint_sha256":sha(packed),"training_bytes":142*8*wl.FRAME})
        print("UNIFIED_GENERATION|"+(out/f"g{gen}.json").read_text().strip().replace("\n"," "),flush=True)
    # Keep identical per-participant evaluation boundaries for the accepted
    # independent controls. Also evaluate a joined stream continuously.
    # Shared checkpoint charged ONCE, never 142 times.
    rows=[];targets=[]
    for p in people:
        raw=sample(p,"test");targets.append(raw)
        for arm,seed in (("cold","cold"),("warm",state)):
            z=real("encode",bank,raw,seed);back=real("decode",bank,z.stdout,seed)
            require(back.stdout==raw and z.stderr==back.stderr)
            name=f"{p['id']:03}-{arm}.arc";(out/name).write_bytes(z.stdout)
            rows.append({"id":p["id"],"arm":arm,"raw_bytes":len(raw),"raw_sha256":sha(raw),"archive_bytes":len(z.stdout),"archive_sha256":sha(z.stdout),"state_receipt":z.stderr.decode().strip(),"file":name})
    joined=b"".join(targets);require(len(joined)<=16_000_000)
    for arm,seed in (("cold","cold"),("warm",state)):
        z=real("encode",bank,joined,seed);back=real("decode",bank,z.stdout,seed)
        require(back.stdout==joined and z.stderr==back.stderr)
        name=f"joined-{arm}.arc";(out/name).write_bytes(z.stdout)
        rows.append({"id":"joined","arm":arm,"raw_bytes":len(joined),"raw_sha256":sha(joined),"archive_bytes":len(z.stdout),"archive_sha256":sha(z.stdout),"state_receipt":z.stderr.decode().strip(),"file":name})
    (out/"ix").write_bytes(dec.read_bytes());(out/"glyph.bin").write_bytes(g)
    dump(out/"RESULT.json",{"status":"PASS","scope":"ALL_142_UNIFIED_NATIVE_COLLECTIVE","participants":142,"generations":2,"history":history,"rows":rows,"decoder_sha256":sha(dec.read_bytes()),"glyph_sha256":sha(g),"input_manifest_sha256":sha((src/"INPUT.json").read_bytes()),"original_population_result_sha256":sha((accepted/"RESULT.json").read_bytes()),"original_acceptance_sha256":sha(P("accepted-play/PARTICIPANT-PLAY.json").read_bytes()),"independent_reference_member_cost":proof["member_cost"],"training_bytes":2*142*8*wl.FRAME,"checkpoint_charged_once":True,"source_bodies_fully_authenticated_but_training_sampled":True,"neural_weights_retrained":False,"related_file_overlap_not_ruled_out":True})
