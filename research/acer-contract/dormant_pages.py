#!/usr/bin/env python3
"""Compare eager and first-use page allocation with identical IXPG4096
archives, canonical state receipts and same-binary resource measurements."""
import json,os,pathlib,struct,subprocess,sys,tempfile
import paged_address_capacity as pc
import delta_bank_transport as dt
import recursive_continuous as rc
from transfer_learning import W,sha,require,tarwrite
PINS={"capacity_wide":"ab1f7f22d121524831822949b0865b0c191366908cf6b2738fc957ccda373800",
      "real_wide":"c271a746036bfa198d07bde96026a665293cf2144fa7b7dbe3fd7086e5c07f60"}
DEC="546fd63e4dcfc25b6f531c9990446f1786909fd06f83893d6a64394297867e93"
def dump(p,x):p.write_text(json.dumps(x,sort_keys=True)+"\n")
def build():
    pc.build();s=(W/"ix-wide.rs").read_text()
    here=pathlib.Path(__file__).resolve().parent
    old=(here/"ix_paged_predictor.rs").read_text()
    new=(here/"ix_dormant_predictor.rs").read_text()
    require(s.count(old)==1);s=s.replace(old,new,1)
    marker="sha256(&lib.binding).hex(),state.high);"
    require(s.count(marker)==1)
    s=s.replace(marker,marker+'''
 eprintln!("WIDE_ALLOC|pages={}|page_vector_bytes={}",state.allocated(),state.page_bytes());''',1)
    (W/"ix-dormant.rs").write_text(s)
def schedule(arc):
    require(arc[:8]==b"IXPG4096" and arc[8]==0)
    pos=81;plan=[]
    for _ in range(struct.unpack_from("<I",arc,9)[0]):
        n,k,v=struct.unpack_from("<IBB",arc,pos);pos+=6;plan.append((n,k,v))
        for _ in range((n+65519)//65520):
            count,size=struct.unpack_from("<II",arc,pos);require(count>0 and size>=4);pos+=40+size
    require(pos==len(arc));return plan
def invoke(root,exe,args,raw,mode):
    f=root/"time.txt";env=dict(os.environ,IX_PAGE_ALLOC=mode)
    z=subprocess.run(["/usr/bin/time","-f","%M %U %S %e","-o",str(f),str(exe),*args],
        input=raw,capture_output=True,check=True,timeout=600,env=env)
    lines=z.stderr.splitlines();require(lines[-1].startswith(b"WIDE_ALLOC|") and lines[-2].startswith(b"APP_ACCEPT|"))
    require(all(x.startswith(b"APP_EPOCH|") for x in lines[:-2]))
    allocation={k:int(v) for k,v in rc.fields(lines[-1]).items()}
    rss,user,system,wall=f.read_text().strip().split()
    # GNU time outputs decimal seconds. Parse hundredths as integers.
    def cs(t):
        a,sep,b=t.partition(".");require(a.isdigit() and (not sep or b.isdigit()))
        return int(a)*100+int((b+"00")[:2])
    metrics={"peak_rss_kib":int(rss),"user_centiseconds":cs(user),"system_centiseconds":cs(system),"wall_centiseconds":cs(wall),**allocation}
    return z.stdout,[rc.fields(x) for x in lines[:-2]],rc.fields(lines[-2]),metrics
def expect_metrics(m,mode,r):
    require(m["pages"]==(2 if mode=="eager" or int(r["high_symbols"])>0 else 1))
    require(m["page_vector_bytes"]>0 and m["peak_rss_kib"]>0)
def prepare():
    p=pathlib.Path("accepted");r=json.loads((p/"BUILD.json").read_text());out=pathlib.Path("packages");out.mkdir()
    decoder=(W/"ix-dormant").read_bytes();records={};measurements={}
    with tempfile.TemporaryDirectory() as t:
        root=pathlib.Path(t);exe=root/"ix";exe.write_bytes(decoder);exe.chmod(0o700)
        for domain,pin in PINS.items():
            f=p/f"{domain}.tar";require(sha(f.read_bytes())==pin==r["arms"][domain]["package_sha256"])
            items=dt.unpack_tar(f);man=json.loads(items.pop("MANIFEST.json"))
            require(set(items)==set(man["members"]) and all(sha(v)==man["members"][k] for k,v in items.items()) and sha(items["ix"])==DEC)
            old=root/"old";old.write_bytes(items["ix"]);old.chmod(0o700)
            glyph=root/"glyph.bin";glyph.write_bytes(items["glyph.bin"])
            names=sorted(k for k in items if k.startswith("bank-"));paths=[]
            for k in names:
                v=root/k;v.write_bytes(items[k]);paths.append(str(v))
            original=items["stream.bin"];plan=schedule(original)
            raw,epochs,receipt=pc.call(old,["wide-decode",str(glyph),"staged",*paths],original)
            expected=dict(man["receipt"]);expected["phase"]="decode";require(receipt==expected and epochs==man["epochs"] and sha(raw)==expected["raw_sha256"])
            cases=[(domain,plan)]
            if domain=="capacity_wide":cases.append(("capacity_unused",[(n,0,v) for n,k,v in plan]))
            for name,chosen in cases:
                sc=root/"schedule";sc.write_bytes(b"".join(struct.pack("<IBB",*x) for x in chosen))
                arc,ep,rec=pc.call(old,["wide-encode",str(glyph),"staged","continuous",str(sc),*paths],raw)
                if name==domain:require(arc==original and ep==man["epochs"] and rec==man["receipt"])
                if name=="capacity_unused":require(rec["global_ids"]=="4096" and rec["high_symbols"]=="0")
                if name=="capacity_wide":require(int(rec["high_symbols"])>0)
                expected=dict(rec);expected["phase"]="decode";m={}
                # Reverse allocation order for decode to reduce order bias.
                for mode in ("eager","lazy"):
                    z,e,q,metrics=invoke(root,exe,["wide-encode",str(glyph),"staged","continuous",str(sc),*paths],raw,mode)
                    require((z,e,q)==(arc,ep,rec));expect_metrics(metrics,mode,q);m[mode]={"encode":metrics}
                for mode in ("lazy","eager"):
                    z,e,q,metrics=invoke(root,exe,["wide-decode",str(glyph),"staged",*paths],arc,mode)
                    require((z,e,q)==(raw,ep,expected));expect_metrics(metrics,mode,q);m[mode]["decode"]=metrics
                for phase in ("encode","decode"):
                    eager=m["eager"][phase];lazy=m["lazy"][phase]
                    require(eager["page_vector_bytes"]==lazy["page_vector_bytes"]*(2 if lazy["pages"]==1 else 1))
                measurements[name]=m
                members={**items,"ix":decoder,"stream.bin":arc}
                manifest={"name":name,"members":{k:sha(v) for k,v in members.items()},"receipt":rec,"epochs":ep}
                members["MANIFEST.json"]=(json.dumps(manifest,sort_keys=True)+"\n").encode()
                f=out/f"{name}.tar";tarwrite(f,members)
                records[name]={"package_sha256":sha(f.read_bytes()),"package_bytes":f.stat().st_size,
                   "manifest_sha256":sha(members["MANIFEST.json"]),"receipt":rec,"epochs":ep,
                   "archive_bytes":len(arc),"archive_sha256":sha(arc),"bank_hashes":[sha(items[k]) for k in names],
                   "prefix_maps":pc.reference(items["glyph.bin"],[items[k] for k in names]),"decoder_bytes":len(decoder),
                   "old_decoder_bytes":len(items["ix"]),"old_package_bytes":r["arms"][domain]["package_bytes"] if name==domain else None}
        # Original boundary selftest must still produce exactly PR93 receipt.
        for mode in ("lazy","eager"):
            z=subprocess.run([str(exe),"wide-selftest",str(glyph)],capture_output=True,check=True,timeout=600,env=dict(os.environ,IX_PAGE_ALLOC=mode))
            require(not z.stderr and rc.fields(z.stdout)=={"symbols":"8192","high":"4087","state_sha256":"4b0ac7a42494b9c8b098d61d20924a39768b3efe97f8b8dc13fc2fda9fb4931e","payload_sha256":"93235e8ca3514525141f02e8e0c55d423101f21084c313aa2c5ed6e70fbd01d5","status":"PASS"})
    require(len(records)==3)
    dump(out/"BUILD.json",{"scope":"DORMANT_PAGE_ALLOCATION_PARITY","arms":records,"measurements":measurements,
      "decoder_sha256":sha(decoder),"old_decoder_sha256":DEC,"old_selftest_matches":2,
      "encode_reference_matches":6,"direct_decode_matches":6,"wire_format_unchanged":True,
      "source_reused":True,"continuous_only":True,"memory_scope":"PAGE_VECTOR_CAPACITY_EXCLUDES_ALLOCATOR_OVERHEAD",
      "rss_scope":"GNU_TIME_PEAK_RSS_SINGLE_PROCESS_SINGLE_OBSERVATION_PER_ARM","promotion":"NONE_AUTOMATIC"})
def play():
    p=pathlib.Path("packages");r=json.loads((p/"BUILD.json").read_text());count=0;segments=0;measurements={}
    with tempfile.TemporaryDirectory() as t:
        root=pathlib.Path(t)
        for name,m in r["arms"].items():
            f=p/f"{name}.tar";require(sha(f.read_bytes())==m["package_sha256"] and f.stat().st_size==m["package_bytes"])
            items=dt.unpack_tar(f);mb=items.pop("MANIFEST.json");man=json.loads(mb)
            require(sha(mb)==m["manifest_sha256"] and man["name"]==name and set(items)==set(man["members"]))
            require(all(sha(v)==man["members"][k] for k,v in items.items()) and sha(items["ix"])==r["decoder_sha256"])
            require(man["receipt"]==m["receipt"] and man["epochs"]==m["epochs"])
            exe=root/"ix";exe.write_bytes(items["ix"]);exe.chmod(0o700);glyph=root/"glyph.bin";glyph.write_bytes(items["glyph.bin"])
            names=sorted(k for k in items if k.startswith("bank-"));require([sha(items[k]) for k in names]==m["bank_hashes"])
            require(pc.reference(items["glyph.bin"],[items[k] for k in names])==m["prefix_maps"])
            paths=[]
            for k in names:
                v=root/k;v.write_bytes(items[k]);paths.append(str(v))
            expected=dict(m["receipt"]);expected["phase"]="decode";measurements[name]={}
            for mode in ("lazy","eager"):
                raw,epochs,rec,metrics=invoke(root,exe,["wide-decode",str(glyph),"staged",*paths],items["stream.bin"],mode)
                require(sha(raw)==expected["raw_sha256"] and len(raw)==int(expected["raw_bytes"]) and rec==expected and epochs==m["epochs"])
                expect_metrics(metrics,mode,rec);require(metrics["page_vector_bytes"]==r["measurements"][name][mode]["decode"]["page_vector_bytes"])
                measurements[name][mode]=metrics;count+=1;segments+=int(rec["segments"])
    require(count==6 and segments==84)
    r.update(status="PASS",isolated_package_decodes=count,exact_segments=segments,independent_receipt_match=True,
       independent_measurements=measurements)
    dump(pathlib.Path("DORMANT-ACCEPT.json"),r);print("DORMANT_PAGE_ACCEPT|"+json.dumps(r,sort_keys=True),flush=True)
if __name__=="__main__":
    {"build":build,"prepare":prepare,"play":play}[sys.argv[1]]()
