#!/usr/bin/env python3
"""Compare new base pairs and composed pairs of previously frozen functions.
Only calibration data proposes candidates. One learning batch admits at most
one definition per arm; the final batch is scored after both banks freeze.
Original IX decoder and existing first-level IDs remain unchanged.
"""
import hashlib,json,pathlib,struct,subprocess
from white_room_resume import W,POOL_SHA,sha
from white_room_specialist_routing import SPECS
from ix_shared_playback import fields
N=1000000

def build():
    s=(W/"ix.rs").read_text()
    marker="fn ix_run(enc:bool,"
    assert s.count(marker)==1
    prefix,tail=s.split(marker,1)
    extra=pathlib.Path(__file__).with_name("ix_discover_pairs.rs").read_text()
    extra=extra.replace("fn ix_discover(dict:&mut GlyphDict,path:&str)", "fn ix_discover_level(dict:&mut GlyphDict,path:&str,bank:&IxBank)")
    extra=extra.replace("dict.tokenize(frame)", "bank.tokenize(dict,frame)").replace("dict.exp[","bank.exp[")
    assert "bank.tokenize(dict,frame)" in extra and "dict.exp[" not in extra
    needle='  "train" if a.len()==6=>'
    assert tail.count(needle)==1
    tail=tail.replace(needle,'  "discover-level" if a.len()==5=>{let bank=IxBank::load(&dict,&a[4])?;ix_discover_level(&mut dict,&a[3],&bank)},\n'+needle,1)
    (W/"ix-compose.rs").write_text(prefix+extra+"\n"+marker+tail)

def synthetic(domain,b):
    out=bytearray();i=0
    while len(out)<N:
        if domain=="code":
            line=f"impl Cache{i%53} {{ pub fn load_{i}(&self, n: u32) -> u32 {{ (n ^ {i%127}) + {b+i%31} }} }}\n"
        else:
            line=f"zone={i%37};seq={i};phase={b};reading={(i*79+b*41)%100019};valid={(i+b)%2};channel={i%17}\n"
        out.extend(line.encode());i+=1
    return bytes(out[:N])

def data():
    wiki=[]
    for p in (12,13,17):
        raw=(W/f"stream-{p:02}.bin").read_bytes();assert len(raw)==5*N
        wiki.append(raw[4*N:])
    return {"wiki":wiki,"code":[synthetic("code",i) for i in range(3)],
      "table":[synthetic("table",i) for i in range(3)]}

def discover(raw,bank,dictsha):
    p=W/"compose-input.bin";p.write_bytes(raw)
    args=[str(W/"ix-compose"),"discover-level",str(W/"FROZEN-MERGES.bin"),str(p),str(bank)]
    a=subprocess.run(args,text=True,capture_output=True,check=True).stdout
    b=subprocess.run(args,text=True,capture_output=True,check=True).stdout
    assert a==b;p.unlink()
    h,*rows=a.splitlines();f=fields(h)
    assert f["source_sha256"]==sha(raw) and f["dict_sha256"]==dictsha
    assert int(f["source_bytes"])==len(raw) and f["inverse"]=="EXACT"
    out=[tuple(map(int,r.split())) for r in rows]
    assert len(out)==int(f["pairs"]) and len({(x,y) for x,y,n in out})==len(out)
    assert out==sorted(out,key=lambda t:(-t[2],t[:2]))
    return out,sha(a.encode())

def serialize(header,first,second):
    assert len(first)<=512 and len(second)<=512
    assert len(set(first))==len(first) and len(set(second))==len(second)
    assert all(0<=x<1024 for p in first for x in p)
    assert all(0<=x<1024+len(first) for p in second for x in p)
    return header+struct.pack("<HH",len(first),len(second))+b"".join(struct.pack("<HH",*p) for p in first+second)

def measure(bank,raw):
    p=W/"compose-candidate.bin";p.write_bytes(bank)
    args=[str(W/"ix"),"encode",str(W/"FROZEN-MERGES.bin"),str(p)]
    e=subprocess.run(args,input=raw,capture_output=True,check=True)
    d=subprocess.run([args[0],"decode",*args[2:]],input=e.stdout,capture_output=True,check=True)
    assert d.stdout==raw and e.stderr.replace(b"phase=encode",b"phase=decode")==d.stderr
    return len(e.stdout)+len(bank),sha(e.stdout)

def main():
    blob=(W/"IX.bin").read_bytes();assert sha(blob)==POOL_SHA
    glyph=(W/"FROZEN-MERGES.bin").read_bytes();assert hashlib.sha256(glyph).digest()==blob[8:40]
    base=[bytes([i]) for i in range(256)]
    for x,y in struct.iter_unpack("<HH",glyph[8:]):base.append(base[x]+base[y])
    assert len(base)==1024
    datasets=data();assert len({sha(b) for v in datasets.values() for b in v})==9
    result={};exact=0;discovery_checks=0;total_trials=0
    for domain,(calibration,learn,hold) in datasets.items():
        filename,pin=SPECS[domain]
        original=W/filename;bank=original.read_bytes()
        assert sha(bank)==pin and bank[:40]==blob[:40]
        n1,n2=struct.unpack_from("<HH",bank,40);assert n2==0 and len(bank)==44+4*n1
        first=list(struct.iter_unpack("<HH",bank[44:]));assert serialize(blob[:40],first,[])==bank
        exp=base+[base[x]+base[y] for x,y in first]
        seen=set(exp);assert len(seen)==len(exp)
        rows,receipt=discover(calibration,original,sha(glyph));discovery_checks+=1
        assert all(0<=x<len(exp) and 0<=y<len(exp) and n>0 for x,y,n in rows)
        proposals={"first":[],"composed":[]}
        for x,y,n in rows:
            if n<8 or exp[x]+exp[y] in seen or len(exp[x])+len(exp[y])>160:continue
            p=(x,y);group="composed" if max(p)>=1024 else "first"
            if len(proposals[group])<4:proposals[group].append((p,n))
        base_cost,_=measure(bank,learn);exact+=1
        frozen={};training={}
        for arm in ("first","composed"):
            trials=[];chosen_bank=bank
            for pair,n in proposals[arm]:
                f=first+[pair] if arm=="first" else first
                z=[pair] if arm=="composed" else []
                b=serialize(blob[:40],f,z)
                c,h=measure(b,learn);exact+=1;total_trials+=1
                trials.append({"pair":pair,"calibration_count":n,"cost":c,"gain":base_cost-c,"archive_sha256":h})
            best=min((t for t in trials if t["gain"]>0),key=lambda t:(t["cost"],t["pair"]),default=None)
            if best:
                p=best["pair"]
                chosen_bank=serialize(blob[:40],first+[p] if arm=="first" else first,[p] if arm=="composed" else [])
            assert chosen_bank[44:44+4*n1]==bank[44:]
            path=W/f"COMPOSE-{domain}-{arm}.bin";path.write_bytes(chosen_bank)
            frozen[arm]=chosen_bank
            training[arm]={"trials":trials,"winner":best,"trial_budget_used":len(trials),"bank_sha256":sha(chosen_bank)}
        # Neither arm can use holdout results to alter its bank.
        held_base,_=measure(bank,hold);exact+=1
        for arm,b in frozen.items():
            cost,h=measure(b,hold);exact+=1
            training[arm].update({"holdout_gain":held_base-cost,"holdout_archive_sha256":h,
                "bank_bytes":len(b),"levels":list(struct.unpack_from("<HH",b,40))})
        assert original.read_bytes()==bank
        result[domain]={"arms":training,"calibration_sha256":sha(calibration),"learn_sha256":sha(learn),
          "holdout_sha256":sha(hold),"discovery_receipt_sha256":receipt,"observed_pairs":len(rows),
          "observed_compositions":sum(max(x,y)>=1024 for x,y,n in rows),"inherited_first_level":n1}
    assert exact==12+total_trials and discovery_checks==3
    r={"scope":"FROZEN_SPECIALIST_SECOND_LEVEL_COMPOSITION_VS_FIRST_LEVEL_GROWTH",
       "domains":result,"exact_codec_replays":exact,"candidate_trials":total_trials,
       "maximum_candidate_trials":24,"matched_budget":total_trials==24,
       "discovery_determinism_checks":discovery_checks,"original_decoder_unchanged":True,
       "inherited_definitions_preserved":True,"no_holdout_selection":True,
       "synthetic_code_tables":True,"wiki_not_independent_corpus":True,"promotion":"NONE_AUTOMATIC"}
    (W/"HIERARCHICAL-COMPOSITION.json").write_text(json.dumps(r,sort_keys=True)+"\n")
    print("HIERARCHICAL_COMPOSITION|"+json.dumps(r,sort_keys=True),flush=True)

if __name__=="__main__":
    import sys
    if sys.argv[1]=="build":build()
    elif sys.argv[1]=="test":main()
    else:raise SystemExit("unknown operation")
