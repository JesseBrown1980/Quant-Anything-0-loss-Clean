#!/usr/bin/env python3
"""Third ordered composition layer, preserving all inherited glyph IDs.
Build a separate experimental native binary from pinned original IX sources.
All arms use the same new format and predictor; original codec is unchanged.
"""
import json,os,pathlib,struct,subprocess,sys,tempfile
from transfer_learning import (W,N,DOMAINS,sha,digest,require,open_state,split_bank,
    make_bank,measure,read_tar,tarwrite)
from generational_learning import generated
HERE=pathlib.Path(__file__).resolve().parent
PINS={"wiki":"08eb10dd674f865553ac7d2069c3a03ffd4034f7b3f9aef8a759fd2ac57931eb",
"code":"fba95b7bfd2ee49001867d70c663d21036d87f95ab8ddecb255ec84fb76ca3a2",
"table":"a3b52562260e4be4415775eea05696f2d3462477963a189cbc04cc1861600da7"}
ARMS=("frozen","second","third")
def dump(p,r):p.write_text(json.dumps(r,sort_keys=True)+"\n")
def build():
    source=(W/"ix.rs").read_text()
    marker="// Experimental IX-060 vocabulary/catalog/chain adapter, not live office code."
    require(source.count(marker)==1)
    prefix,s=source.split(marker,1)
    s=marker+s
    def change(a,b):
        nonlocal s
        require(s.count(a)==1);s=s.replace(a,b,1)
    change('const IX_ARC:&[u8;8]=b"ASIXPL01";','const IX_ARC:&[u8;8]=b"ASIXPL03";')
    change('levels:[HashMap<(u16,u16),u16>;2]','levels:[HashMap<(u16,u16),u16>;3]')
    change('if b.len()<44||&b[..8]!=IX_MAGIC||b[8..40]!=dict.hash{return Err(bad());}', 'if b.len()<46||&b[..8]!=b"ACERIX03"||b[8..40]!=dict.hash{return Err(bad());}')
    change('if n1>IX_LEVEL||n2>IX_LEVEL||b.len()!=44+4*(n1+n2){return Err(bad());}', '''let n3=u16::from_le_bytes(b[44..46].try_into().unwrap()) as usize;
  if n1>IX_LEVEL||n2>IX_LEVEL||n3>IX_LEVEL||b.len()!=46+4*(n1+n2+n3)||1024+n1+n2+n3>IX_CAP{return Err(bad());}''')
    change('let mut levels=[HashMap::new(),HashMap::new()];','let mut levels=[HashMap::new(),HashMap::new(),HashMap::new()];')
    change('let mut pos=44;','let mut pos=46;')
    change('for (level,n) in [n1,n2].into_iter().enumerate(){','for (level,n) in [n1,n2,n3].into_iter().enumerate(){')
    change('if v.len()>160{return Err(bad());}','if v.len()>160||exp.contains(&v){return Err(bad());}')
    change('let a=dict.tokenize(b);let x=Self::replace(&a,&self.levels[0]);Self::replace(&x,&self.levels[1])',
           'let a=dict.tokenize(b);let x=Self::replace(&a,&self.levels[0]);let y=Self::replace(&x,&self.levels[1]);Self::replace(&y,&self.levels[2])')
    extra=(HERE/"ix_discover_pairs.rs").read_text().replace("fn ix_discover(dict:&mut GlyphDict,path:&str)","fn ix_discover_level(dict:&mut GlyphDict,path:&str,bank:&IxBank)").replace("dict.tokenize(frame)","bank.tokenize(dict,frame)").replace("dict.exp[","bank.exp[")
    marker="fn ix_run(enc:bool,"
    change(marker,extra+"\n"+marker)
    change('  "train" if a.len()==6=>ix_train(&mut dict,&std::fs::read(&a[3])?,&a[4],&a[5]),',
           '  "discover-level" if a.len()==5=>{let bank=IxBank::load(&dict,&a[4])?;ix_discover_level(&mut dict,&a[3],&bank)},')
    (W/"ix-third.rs").write_text(prefix+s)
def bank3(g,first,second,third):
    require(all(len(x)<=512 for x in (first,second,third)) and 1024+len(first)+len(second)+len(third)<=2048)
    return b"ACERIX03"+digest(g)+struct.pack("<HHH",len(first),len(second),len(third))+b"".join(struct.pack("<HH",*p) for p in first+second+third)
def prepare():
    data={}
    for j,p in enumerate((12,13,17)):
        raw=(W/f"stream-{p:02}.bin").read_bytes();require(len(raw)==21*N)
        data[f"wiki-{j}.bin"]=raw[20*N:]
        for d in ("code","table"):data[f"{d}-{j}.bin"]=generated(d,271,j)
    require(len(data)==9 and len({sha(b) for b in data.values()})==9)
    dest=pathlib.Path("new-input");dest.mkdir()
    tarwrite(dest/"INPUT.tar",data)
    dump(dest/"INPUT.json",{"sha256":sha((dest/"INPUT.tar").read_bytes()),"members":{k:sha(v) for k,v in data.items()}})
def discover(root,g,bank,raw):
    p=root/"discover-bank.bin";p.write_bytes(bank)
    f=root/"discover-input.bin";f.write_bytes(raw)
    args=[str(root/"ix"),"discover-level",str(root/"glyph.bin"),str(f),str(p)]
    out=subprocess.run(args,text=True,capture_output=True,check=True,timeout=60).stdout
    require(out==subprocess.run(args,text=True,capture_output=True,check=True,timeout=60).stdout)
    head,*lines=out.splitlines();fields=dict(x.split("=",1) for x in head.split("|")[1:])
    require(fields["source_sha256"]==sha(raw) and fields["dict_sha256"]==sha(g) and fields["inverse"]=="EXACT")
    rows=[tuple(map(int,l.split())) for l in lines]
    require(len(rows)==int(fields["pairs"]) and len({(a,b) for a,b,n in rows})==len(rows) and rows==sorted(rows,key=lambda x:(-x[2],x[:2])))
    return rows,sha(out.encode())
def candidates(rows,exp,minimum,excluded):
    seen=set(exp);out=[]
    for a,b,n in rows:
        require(0<=a<len(exp) and 0<=b<len(exp) and n>0)
        if n>=8 and max(a,b)>=minimum and (a,b) not in excluded and exp[a]+exp[b] not in seen and len(exp[a])+len(exp[b])<=160:
            out.append(((a,b),n))
    return out
def run():
    p=pathlib.Path("previous");c=json.loads((p/"CAPSULE.json").read_text())
    require(c["generation"]==3 and c["sha256"]=="7ff91359b477ffd31ba8c532784f1b0508c8f524c31d3734d08ecb9676252765")
    items=read_tar(p/"CAPSULE.tar",c["sha256"],c["members"]);g=items["glyph.bin"]
    q=pathlib.Path("new-input");i=json.loads((q/"INPUT.json").read_text())
    data=read_tar(q/"INPUT.tar",i["sha256"],i["members"])
    require(set(data)=={f"{d}-{j}.bin" for d in DOMAINS for j in range(3)})
    out=pathlib.Path("result");out.mkdir();r={};exact=0;trials=0;rejects=[]
    with tempfile.TemporaryDirectory() as t:
        root=pathlib.Path(t);(root/"glyph.bin").write_bytes(g)
        exe=root/"ix";exe.write_bytes((W/"ix-third").read_bytes());exe.chmod(0o700)
        for d in DOMAINS:
            s=pathlib.Path(f"ranked/{d}-quant_anchor.state").read_bytes();require(sha(s)==PINS[d])
            seed=open_state(s,g);first,second,exp=split_bank(seed["bank"],g)
            _,_,exp1=split_bank(make_bank(g,first,[]),g)
            cal,learn,hold=[data[f"{d}-{j}.bin"] for j in range(3)]
            baseline=bank3(g,first,second,[])
            rows2,h2=discover(root,g,bank3(g,first,[],[]),cal)
            rows3,h3=discover(root,g,baseline,cal)
            eligible2=candidates(rows2,exp1,1024,seed["tried"]|set(second))
            # Also reject aliases of already accepted second-level expansions.
            eligible2=[(p,n) for p,n in eligible2 if exp1[p[0]]+exp1[p[1]] not in set(exp)]
            eligible3=candidates(rows3,exp,1024+len(first),set())
            learnbase,_=measure(root,baseline,learn);exact+=1
            banks={"frozen":baseline};records={}
            for arm,eligible in (("second",eligible2),("third",eligible3)):
                results=[]
                for pair,n in eligible[:4]:
                    b=bank3(g,first,second+[pair] if arm=="second" else second,[pair] if arm=="third" else [])
                    cost,h=measure(root,b,learn);exact+=1;trials+=1
                    results.append({"pair":pair,"count":n,"cost":cost,"gain":learnbase-cost,"archive_sha256":h})
                winner=min((x for x in results if x["gain"]>0),key=lambda x:(x["cost"],x["pair"]),default=None)
                pair=[winner["pair"]] if winner else []
                banks[arm]=bank3(g,first,second+pair if arm=="second" else second,pair if arm=="third" else [])
                records[arm]={"eligible":len(eligible),"trial_count":len(results),"trials":results,"winner":winner}
            fixed,h=measure(root,baseline,hold);exact+=1
            final={"frozen":{"cost":fixed,"archive_sha256":h,"bank_sha256":sha(baseline),"bank_bytes":len(baseline),"gain":0}}
            for arm in ("second","third"):
                b=banks[arm];require(b[46:46+4*(len(first)+len(second))]==baseline[46:])
                cost,h=measure(root,b,hold);exact+=1
                final[arm]={"cost":cost,"gain":fixed-cost,"archive_sha256":h,"bank_sha256":sha(b),"bank_bytes":len(b),"levels":list(struct.unpack_from("<HHH",b,40))}
            for arm,b in banks.items():(out/f"{d}-{arm}.bank").write_bytes(b)
            # Invalid third-layer references and malformed length must be rejected.
            malformed=[("forward_ref",bank3(g,first,second,[(len(exp),0)])),("alias",bank3(g,first,second,[second[0]])),("truncated",baseline[:-1])]
            for label,b in malformed:
                f=root/"bad.bank";f.write_bytes(b)
                z=subprocess.run([str(exe),"encode",str(root/"glyph.bin"),str(f)],input=learn[:64],capture_output=True,timeout=60)
                require(z.returncode!=0 and not z.stdout);rejects.append(d+":"+label)
            r[d]={"calibration_sha256":sha(cal),"learn_sha256":sha(learn),"holdout_sha256":sha(hold),
               "discovery_receipts":[h2,h3],"inherited_levels":[len(first),len(second)],
               "trial_budget_cap":4,"records":records,"final":final}
    require(exact==12+trials and len(rejects)==9)
    report={"scope":"THIRD_LAYER_COMPOSITION_VS_SECOND_LAYER_EXPANSION","domains":r,
      "exact_codec_replays":exact,"candidate_trials":trials,"discovery_determinism_checks":6,
      "negative_controls":rejects,"inherited_ids_preserved":True,"no_holdout_selection":True,
      "equal_maximum_budget_not_forced_equal_trials":True,"native_runtime_bytes":(W/"ix-third").stat().st_size,
      "original_codec_unchanged":True,"synthetic_code_table":True,"wiki_not_independent_corpus":True,"promotion":"NONE_AUTOMATIC"}
    dump(out/"THIRD.json",report)
    print("THIRD_COMPOSITION|"+json.dumps(report,sort_keys=True),flush=True)
if __name__=="__main__":
    {"build":build,"prepare":prepare,"run":run}[sys.argv[1]]()
