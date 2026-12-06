#!/usr/bin/env python3
"""142 independent catalogs, then matched isolated vs selective exchange.
Only training validation determines imports; holdout is used after all banks freeze.
"""
import collections,json,os,pathlib,struct,subprocess,tempfile,sys
import wide_live_learning as wl
import cross_corpus_generations as cg
from transfer_learning import W,sha,require,read_tar,tarwrite
P=pathlib.Path
F=wl.FRAME
src=P("participant-input")
out=P("participant-result");out.mkdir()
m=json.loads((src/"INPUT.json").read_text());people=m["participants"]
require([p["id"] for p in people]==list(range(142)))
p=P("previous");c=json.loads((p/"CAPSULE.json").read_text());require(c["sha256"]==wl.sr.CAP)
old=read_tar(p/"CAPSULE.tar",c["sha256"],c["members"])
g=old["glyph.bin"];initial=old["cumulative_cold.bank"];require(sha(initial)==wl.sr.PIN)
dec=(W/"ix-wide-pack").resolve();exe=(W/"ix-wide-live").resolve()
worker=str(P(wl.lr.__file__).resolve())
def sample(p,n):
    b=(src/f"{p['id']:03}-{n}.bin").read_bytes()
    require(len(b)==p["samples"][n]["bytes"] and sha(b)==p["samples"][n]["sha256"])
    return b
def dump(p,x):p.write_text(json.dumps(x,sort_keys=True,indent=2)+"\n")
with tempfile.TemporaryDirectory() as td:
    root=P(td);glyph=root/"glyph.bin";glyph.write_bytes(g)
    def learn(p,stage,bank,raw):
        require(len(raw)==8*F)
        ini=root/"initial.bank";ini.write_bytes(bank);dest=root/f"{p['id']}-{stage}"
        env=dict(os.environ,LIVE_BANK_COST="delta");env.pop("WIDE_PREFIX",None)
        z=subprocess.run([str(exe),"live-learn",str(glyph),str(ini),str(dest),worker,"bitmap","hybrid"],input=raw,capture_output=True,check=True,env=env,timeout=900)
        paths=sorted(dest.glob("bank-*.bin"));blobs=[v.read_bytes() for v in paths]
        require(blobs and blobs[0]==bank)
        arc=(dest/"stream.bin").read_bytes()
        final,_=wl.lr.check_live(z.stdout.splitlines(),"hybrid",arc,raw,blobs)
        require(wl.dt.reference(g,blobs)[0]==(dest/"banks.pack").read_bytes())
        back,_,r=wl.pc.call(dec,["wide-decode",str(glyph),"staged",*map(str,paths)],arc)
        require(back==raw and r["state_sha256"]==final["state_sha256"])
        parent=wl.rc.parse(g,bank);child=wl.rc.parse(g,blobs[-1]);require(child[:len(parent)]==parent)
        import shutil;shutil.rmtree(dest)
        return blobs[-1],int(final["admissions"])
    def evaluate(bank,raw):
        bp=root/"bank.bin";bp.write_bytes(bank)
        sc=root/"schedule";sc.write_bytes(b"".join(struct.pack("<IBB",len(raw[j:j+F]),0,1) for j in range(0,len(raw),F)))
        arc,epochs,rec=wl.pc.call(dec,["wide-encode",str(glyph),"staged","continuous",str(sc),str(bp)],raw)
        back,de,dr=wl.pc.call(dec,["wide-decode",str(glyph),"staged",str(bp)],arc)
        expect=dict(rec);expect["phase"]="decode";require(back==raw and de==epochs and dr==expect)
        return arc
    banks={};votes=collections.Counter();pairs={};base=set(wl.rc.parse(g,initial));history=[]
    for p in people:
        i=p["id"];bank,n=learn(p,"g1",initial,sample(p,"g1"));banks[i]=bank
        exp=wl.rc.parse(g,bank);levels=cg.parse(g,bank)
        cursor=len(wl.rc.glyphs(g))
        for level in levels:
            for a,b in level:
                body=exp[a]+exp[b];require(body==exp[cursor]);cursor+=1
                if body not in base:
                    votes[body]+=1;pairs.setdefault(body,set()).add((exp[a],exp[b]))
        rec={"id":i,"generation":1,"bank_sha256":sha(bank),"admissions":n};history.append(rec)
        (out/f"{i:03}-g1.bank").write_bytes(bank)
        print("PARTICIPANT_G1|"+json.dumps(rec,sort_keys=True),flush=True)
    ranked=sorted(votes,key=lambda x:(-votes[x],sha(x)))
    final={}
    for p in people:
        i=p["id"];bank=banks[i];levels=cg.parse(g,bank);exp=wl.rc.parse(g,bank);idx={x:j for j,x in enumerate(exp)}
        proposal=None;body=None
        if len(levels)<16 and len(exp)<2048:
            for v in ranked:
                if v in idx:continue
                options=sorted((idx[a],idx[b]) for a,b in pairs[v] if a in idx and b in idx)
                if options:
                    proposal=wl.rc.bank(g,levels+[[options[0]]]);body=v;break
        gain=0;selected=bank
        if proposal:
            valid=sample(p,"validation")
            gain=len(evaluate(bank,valid))+len(bank)-len(evaluate(proposal,valid))-len(proposal)
            if gain>0:selected=proposal
        a,na=learn(p,"isolated",bank,sample(p,"g2"))
        # Identical input and starting state may be reused exactly if no import.
        if selected==bank:b,nb=a,na
        else:b,nb=learn(p,"exchange",selected,sample(p,"g2"))
        final[i]={"isolated":a,"exchange":b}
        rec={"id":i,"generation":2,"parent_sha256":sha(bank),"import_sha256":sha(body) if body is not None else None,"votes":votes[body] if body is not None else 0,"validation_gain":gain,"import_accepted":selected!=bank,"isolated_admissions":na,"exchange_admissions":nb,"isolated_sha256":sha(a),"exchange_sha256":sha(b)}
        history.append(rec);print("PARTICIPANT_G2|"+json.dumps(rec,sort_keys=True),flush=True)
    (out/"ix").write_bytes(dec.read_bytes());(out/"glyph.bin").write_bytes(g)
    rows=[]
    for p in people:
        i=p["id"];raw=sample(p,"test")
        for name,bank in final[i].items():
            arc=evaluate(bank,raw);stem=f"{i:03}-{name}"
            (out/(stem+".bank")).write_bytes(bank);(out/(stem+".arc")).write_bytes(arc)
            rows.append({"id":i,"arm":name,"raw_bytes":len(raw),"raw_sha256":sha(raw),"bank_bytes":len(bank),"bank_sha256":sha(bank),"archive_bytes":len(arc),"archive_sha256":sha(arc),"member_bytes":len(bank)+len(arc)})
    dump(out/"RESULT.json",{"scope":"142_INDEPENDENT_CATALOGS_SELECTIVE_EXCHANGE","status":"PASS","predictor_resets":True,"weights_retrained":False,"history":history,"rows":rows,"donor_pool":[{"sha256":sha(x),"votes":votes[x]} for x in ranked],"decoder_sha256":sha(dec.read_bytes()),"glyph_sha256":sha(g),"holdout_related_overlap_not_ruled_out":True,"input_manifest_sha256":sha((src/"INPUT.json").read_bytes())})
    print("PARTICIPANT_COMPLETE|participants=142|evaluations=284|status=PASS",flush=True)
