#!/usr/bin/env python3
"""Append new domain proposals without invalidating the inherited function library.
Candidate identities are ordered pairs of immutable base glyph IDs, not pool offsets.
Discovery uses a prior batch only; every policy has four actual codec trials per
learning batch, then a frozen final evaluation. No new decoder or neural weights.
"""
import hashlib,json,pathlib,struct,subprocess
from white_room_resume import W,POOL_SHA,play,sha
from white_room_relationship_ablation import PIN
from ix_shared_playback import fields
N=1000000
POLICIES=("legacy_only","novel_only","mixed")

def build():
    path=W/"ix.rs";s=path.read_text()
    marker="fn ix_run(enc:bool,"
    assert s.count(marker)==1
    prefix,tail=s.split(marker,1)
    needle='  "train" if a.len()==6=>'
    assert tail.count(needle)==1
    tail=tail.replace(needle,'  "discover" if a.len()==4=>ix_discover(&mut dict,&a[3]),\n'+needle,1)
    extra=pathlib.Path(__file__).with_name("ix_discover_pairs.rs").read_text()
    (W/"ix-discover.rs").write_text(prefix+extra+"\n"+marker+tail)

def synthetic(domain,b):
    out=bytearray();i=0
    while len(out)<N:
        if domain=="code":
            line=f"impl Register{i%73} {{ pub fn shift_{i}(&self, n: u32) -> u32 {{ (n ^ {i%251}) + {b+i%17} }} }}\n"
        else:
            line=f"zone={i%31};seq={i};phase={b};reading={(i*71+b*37)%100003};valid={i%2};channel={i%19}\n"
        out.extend(line.encode());i+=1
    return bytes(out[:N])

def datasets():
    wiki=[]
    for p in (12,13,17,18):
        raw=(W/f"stream-{p:02}.bin").read_bytes();assert len(raw)==3*N
        wiki.append((f"{p}-third-MB",raw[2*N:]))
    return {"wiki":wiki,"code":[(f"registry-code-{i}",synthetic("code",i)) for i in range(4)],
      "table":[(f"registry-table-{i}",synthetic("table",i)) for i in range(4)]}

def discover(payload,dict_sha):
    p=W/"discovery-input.bin";p.write_bytes(payload)
    args=[str(W/"ix-discover"),"discover",str(W/"FROZEN-MERGES.bin"),str(p)]
    a=subprocess.run(args,text=True,capture_output=True,check=True).stdout
    b=subprocess.run(args,text=True,capture_output=True,check=True).stdout
    assert a==b
    p.unlink();head,*rows=a.splitlines();r=fields(head)
    assert r["source_sha256"]==sha(payload) and int(r["source_bytes"])==len(payload)
    assert r["dict_sha256"]==dict_sha and r["inverse"]=="EXACT"
    counts={}
    for line in rows:
        x,y,n=map(int,line.split());assert 0<=x<1024 and 0<=y<1024 and n>0 and (x,y) not in counts
        counts[(x,y)]=n
    assert len(counts)==int(r["pairs"])
    assert list(counts)==sorted(counts,key=lambda p:(-counts[p],p))
    return counts,sha(a.encode())

def catalog(header,pairs):
    assert len(pairs)<=512 and len(set(pairs))==len(pairs)
    return header+struct.pack("<HH",len(pairs),0)+b"".join(struct.pack("<HH",*p) for p in pairs)

def measure(header,pairs,raw):
    b=catalog(header,pairs);p=W/"domain-bank.bin";p.write_bytes(b)
    args=[str(W/"ix"),"encode",str(W/"FROZEN-MERGES.bin"),str(p)]
    e=subprocess.run(args,input=raw,capture_output=True,check=True)
    d=subprocess.run([args[0],"decode",*args[2:]],input=e.stdout,capture_output=True,check=True)
    assert d.stdout==raw and e.stderr.replace(b"phase=encode",b"phase=decode")==d.stderr
    return len(e.stdout)+len(b),sha(e.stdout)

def main():
    blob=(W/"IX.bin").read_bytes();assert sha(blob)==POOL_SHA
    pool=list(struct.iter_unpack("<HH",blob[44:2092]));assert len(pool)==512 and len(set(pool))==512
    poolset=set(pool)
    glyph=(W/"FROZEN-MERGES.bin").read_bytes();assert hashlib.sha256(glyph).digest()==blob[8:40]
    exp=[bytes([i]) for i in range(256)]
    for a,b in struct.iter_unpack("<HH",glyph[8:]):exp.append(exp[a]+exp[b])
    assert len(exp)==1024
    statefile=W/"RESUME-feedback-12.bin";snapshot=statefile.read_bytes();assert sha(snapshot)==PIN["feedback"]
    state=play(snapshot,blob,"feedback")
    inherited=[pool[i] for i in state["ids"]];prior_tried={pool[i] for i in state["tried"]}
    initial=catalog(blob[:40],inherited);assert len(inherited)==8
    data=datasets();assert len({sha(x) for rows in data.values() for _,x in rows})==12
    exact=0;discovery_checks=0;report={}
    for domain,batches in data.items():
        states={p:{"accepted":inherited[:],"tried":set(prior_tried)} for p in POLICIES}
        records=[];prev_label,prev=batches[0]
        for label,raw in batches[1:3]:
            # Prior-batch discovery is completed before reading current outcomes.
            counts,receipt=discover(prev,sha(glyph));discovery_checks+=1
            base,_=measure(blob[:40],inherited,raw);exact+=1
            row={"batch":label,"source_sha256":sha(raw),"proposal_source":prev_label,
                 "proposal_source_sha256":sha(prev),"proposal_receipt_sha256":receipt,
                 "observed_pairs":len(counts),"new_observed_pairs":sum(p not in poolset for p in counts)}
            for policy,s in states.items():
                accepted=s["accepted"];seen=s["tried"]
                expansions=set(exp)|{exp[a]+exp[b] for a,b in accepted}
                def eligible(p):
                    return p not in seen and p not in accepted and exp[p[0]]+exp[p[1]] not in expansions and len(exp[p[0]])+len(exp[p[1]])<=160
                legacy=sorted((p for p in pool if eligible(p)),key=lambda p:(-counts.get(p,0),p))
                novel=[p for p,n in counts.items() if p not in poolset and n>=8 and eligible(p)]
                # If novel supply is insufficient, report exact budget shortfall.
                wanted=legacy[:4] if policy=="legacy_only" else novel[:4] if policy=="novel_only" else legacy[:2]+novel[:2]
                assert len(set(wanted))==len(wanted)
                before,_=measure(blob[:40],accepted,raw);exact+=1
                trials=[]
                for pair in wanted:
                    c,h=measure(blob[:40],accepted+[pair],raw);exact+=1
                    trials.append((c,pair,h));seen.add(pair)
                win=min((t for t in trials if t[0]<before),default=None)
                if win:accepted.append(win[1])
                assert accepted[:len(inherited)]==inherited
                row[policy]={"prior_gain_vs_inherited":base-before,"post_gain_vs_inherited":base-(win[0] if win else before),
                    "trial_receipts":trials,"winner":win[1] if win else None,"trial_budget_used":len(wanted),
                    "new_admitted":sum(p not in poolset for p in accepted)}
            records.append(row);prev_label,prev=label,raw
        label,hold=batches[3];base,_=measure(blob[:40],inherited,hold);exact+=1
        final={}
        for policy,s in states.items():
            accepted=s["accepted"]
            assert accepted[:len(inherited)]==inherited
            b=catalog(blob[:40],accepted)
            p=W/f"DOMAIN-{domain}-{policy}.bin";p.write_bytes(b)
            cost,h=measure(blob[:40],accepted,hold);exact+=1
            final[policy]={"heldout_gain_vs_inherited":base-cost,"archive_sha256":h,"bank_sha256":sha(b),
              "bank_bytes":len(b),"pairs":accepted,"new_admitted":sum(p not in poolset for p in accepted)}
        report[domain]={"learning":records,"final":final,"holdout_source_sha256":sha(hold),
          "calibration_source_sha256":sha(batches[0][1])}
    assert statefile.read_bytes()==snapshot and catalog(blob[:40],inherited)==initial
    budgets=[r[p]["trial_budget_used"] for v in report.values() for r in v["learning"] for p in POLICIES]
    assert exact==36+sum(budgets) and discovery_checks==6
    result={"scope":"IMMUTABLE_INHERITED_LIBRARY_WITH_PRIOR_BATCH_DOMAIN_PROPOSALS",
      "domains":report,"exact_codec_replays":exact,"discovery_determinism_checks":discovery_checks,
      "max_candidate_trials":72,"actual_candidate_trials":sum(budgets),"matched_budget":all(n==4 for n in budgets),
      "inherited_pairs":inherited,"inherited_state_sha256":sha(snapshot),"inherited_state_unchanged":True,
      "original_decoder_unchanged":True,"neural_weights_updated":False,
      "synthetic_transfer_only":True,"full_wiki_corpus_previously_evaluated":True,"promotion":"NONE_AUTOMATIC"}
    (W/"DOMAIN-EXPANSION.json").write_text(json.dumps(result,sort_keys=True)+"\n")
    print("DOMAIN_EXPANSION|"+json.dumps(result,sort_keys=True),flush=True)
if __name__=="__main__":
    import sys
    if sys.argv[1]=="build":build()
    elif sys.argv[1]=="test":main()
    else:raise SystemExit("unknown operation")
