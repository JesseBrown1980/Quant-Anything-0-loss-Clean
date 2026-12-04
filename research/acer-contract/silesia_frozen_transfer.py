#!/usr/bin/env python3
"""Independent-corpus transfer: freeze all banks before reading Silesia.
Two predetermined nonoverlapping 1 MB slices of every corpus file.
No fitting, no oracle route selection, no new definitions.
"""
import hashlib,json,pathlib,subprocess,zipfile,tempfile,tarfile
from transfer_learning import sha,require,open_state,split_bank,make_bank,read_tar,tarwrite
N=1000000
CORPUS={
 "dickens":(10192446,"88334708559f6db57d79096bc0aca07e"),
 "mozilla":(51220480,"c7789a2097f1ff944b0c737430a339b3"),
 "mr":(9970564,"38e623e3093b7bf2003ca4b1bbc19927"),
 "nci":(33553445,"31f85bc8706f3c921104e7c169e2e2e1"),
 "ooffice":(6152192,"573c4ae915e36631d8f2dcffb9b9b66d"),
 "osdb":(10085684,"e734b0c48e6a982adfb5802da3032ecd"),
 "reymont":(6627202,"d8f54d78105079775f32d76dc55fc671"),
 "samba":(21606400,"154eaea7ea70e89f6339ff0abf4112ca"),
 "sao":(7251944,"79e95a22e18cd82b7e42bf91b380d30b"),
 "webster":(41458703,"474931ad907ac27bf962c75ded46c069"),
 "x-ray":(8474240,"9baec32ad14ec3eff487d254382cb91c"),
 "xml":(5345280,"9b09c0c80104adb8aae910b7d7db003e")}
PINS={"wiki":"ce127d4dde444e869a55d9996f0cbd122e41322736b4a7fa2bce981b80ff1b18",
 "code":"0519025f183171d9bec522b598f1dfdbf71ef4fa021d46cdb1f920b5ff837a69",
 "table":"0250ada4a80c3b954a58eed7f74c43db4a51c709352a424cda909854a7e6ca2e"}
ARMS=("base","inherited","wiki","code","table")
def dump(p,r):p.write_text(json.dumps(r,sort_keys=True)+"\n")
def freeze():
    root=pathlib.Path("previous");c=json.loads((root/"CAPSULE.json").read_text())
    require(c["generation"]==3 and c["sha256"]=="7ff91359b477ffd31ba8c532784f1b0508c8f524c31d3734d08ecb9676252765")
    items=read_tar(root/"CAPSULE.tar",c["sha256"],c["members"])
    g=items["glyph.bin"];banks={"base":make_bank(g,[],[])}
    inherited=pathlib.Path("inherited/ROUTER-inherited.bin").read_bytes()
    require(sha(inherited)=="d004c2d065a4861d684cbc676601ca46c7be0bcc47cfe7ac2c36ff5f6ddb6816")
    banks["inherited"]=inherited
    for d,pin in PINS.items():
        s=pathlib.Path(f"ranked/{d}-quant_anchor.state").read_bytes();require(sha(s)==pin)
        banks[d]=open_state(s,g)["bank"]
    require(set(banks)==set(ARMS))
    for b in banks.values():split_bank(b,g)
    out=pathlib.Path("frozen");out.mkdir()
    members={"ix":items["ix-compose"],"glyph.bin":g,**{f"{a}.bank":b for a,b in banks.items()}}
    tarwrite(out/"BANKS.tar",members)
    dump(out/"BANKS.json",{"sha256":sha((out/"BANKS.tar").read_bytes()),"members":{k:sha(v) for k,v in members.items()},
       "capsule_sha256":c["sha256"],"state_pins":PINS,"bank_bytes":{a:len(b) for a,b in banks.items()}})
def samples():
    out=pathlib.Path("samples");out.mkdir()
    rows=[];data={}
    archives={}
    for name,(size,md5) in CORPUS.items():
        path=pathlib.Path("corpus")/(name+".zip")
        archives[name]=sha(path.read_bytes())
        with zipfile.ZipFile(path) as z:
            files=[x for x in z.infolist() if not x.is_dir()]
            matches=[x for x in files if pathlib.PurePosixPath(x.filename).name==name]
            require(len(matches)==1 and matches[0].file_size==size)
            b=z.read(matches[0])
        require(len(b)==size and hashlib.md5(b).hexdigest()==md5)
        for j,offset in enumerate((0,size//2)):
            k=f"{name}-{j}.bin";v=b[offset:offset+N];require(len(v)==N)
            data[k]=v;rows.append({"name":k,"file":name,"offset":offset,"source_bytes":size,
              "source_md5":md5,"source_sha256":sha(b),"sample_sha256":sha(v)})
    require(len(data)==24 and len({sha(b) for b in data.values()})==24)
    tarwrite(out/"SAMPLES.tar",data)
    dump(out/"SAMPLES.json",{"sha256":sha((out/"SAMPLES.tar").read_bytes()),"members":{k:sha(v) for k,v in data.items()},
       "rows":rows,"source":"https://github.com/MiloszKrajewski/SilesiaCorpus","source_archive_sha256":archives,"published_digest_reference":"https://mattmahoney.net/dc/silesia.html"})
def encode():
    f=pathlib.Path("frozen");p=json.loads((f/"BANKS.json").read_text())
    items=read_tar(f/"BANKS.tar",p["sha256"],p["members"])
    s=pathlib.Path("samples");q=json.loads((s/"SAMPLES.json").read_text())
    data=read_tar(s/"SAMPLES.tar",q["sha256"],q["members"])
    out=pathlib.Path("packages");out.mkdir()
    report={}
    with tempfile.TemporaryDirectory() as tmp:
        root=pathlib.Path(tmp);exe=root/"ix";exe.write_bytes(items["ix"]);exe.chmod(0o700)
        glyph=root/"glyph.bin";glyph.write_bytes(items["glyph.bin"])
        for arm in ARMS:
            bank=root/"bank.bin";bank.write_bytes(items[f"{arm}.bank"])
            members={"ix":items["ix"],"glyph.bin":items["glyph.bin"],"bank.bin":bank.read_bytes()}
            rows=[]
            for r in q["rows"]:
                name=r["name"];raw=data[name];require(sha(raw)==r["sample_sha256"])
                e=subprocess.run([str(exe),"encode",str(glyph),str(bank)],input=raw,capture_output=True,check=True,timeout=60)
                receipt=e.stderr.decode().strip().replace("phase=encode","phase=decode")
                members[name+".ix"]=e.stdout
                rows.append({**r,"archive_sha256":sha(e.stdout),"archive_bytes":len(e.stdout),"decode_receipt":receipt})
            manifest={"arm":arm,"members":{k:sha(v) for k,v in members.items()},"rows":rows,
                "raw_bytes":24*N,"bank_bytes":len(bank.read_bytes()),"decoder_bytes":len(items["ix"]),"glyph_bytes":len(items["glyph.bin"])}
            members["MANIFEST.json"]=(json.dumps(manifest,sort_keys=True)+"\n").encode()
            path=out/f"{arm}.tar";tarwrite(path,members)
            report[arm]={"package_bytes":path.stat().st_size,"package_sha256":sha(path.read_bytes()),
              "archive_bytes":sum(r["archive_bytes"] for r in rows),"bank_bytes":manifest["bank_bytes"],
              "manifest_bytes":len(members["MANIFEST.json"])}
    dump(out/"BUILD.json",{"arms":report,"bank_capsule_sha256":p["sha256"],"sample_capsule_sha256":q["sha256"],
      "samples":q["rows"],"source_archive_sha256":q["source_archive_sha256"],"source":"Silesia","raw_bytes_per_arm":24*N,
      "source_files":12,"no_learning":True,"sample_policy":"prefix and midpoint, 1MB each"})
def play():
    p=pathlib.Path("packages");build=json.loads((p/"BUILD.json").read_text())
    results={};count=0
    with tempfile.TemporaryDirectory() as tmp:
        root=pathlib.Path(tmp)
        for arm in ARMS:
            path=p/f"{arm}.tar";r=build["arms"][arm]
            require(path.stat().st_size==r["package_bytes"] and sha(path.read_bytes())==r["package_sha256"])
            with tarfile.open(path,"r:") as t:
                ms=t.getmembers();require(len(ms)==28 and all(m.isfile() and 0<m.size<=16*N for m in ms))
                require(len({m.name for m in ms})==len(ms))
                items={m.name:t.extractfile(m).read() for m in ms}
            manifest=json.loads(items.pop("MANIFEST.json"));require(manifest["arm"]==arm and manifest["raw_bytes"]==24*N)
            require(set(items)==set(manifest["members"]) and all(sha(b)==manifest["members"][k] for k,b in items.items()))
            exe=root/"ix";exe.write_bytes(items["ix"]);exe.chmod(0o700)
            glyph=root/"glyph.bin";glyph.write_bytes(items["glyph.bin"])
            bank=root/"bank.bin";bank.write_bytes(items["bank.bin"])
            rows=[]
            for m,expected in zip(manifest["rows"],build["samples"]):
                require(all(m[k]==v for k,v in expected.items()))
                arc=items[m["name"]+".ix"];require(sha(arc)==m["archive_sha256"] and len(arc)==m["archive_bytes"])
                d=subprocess.run([str(exe),"decode",str(glyph),str(bank)],input=arc,capture_output=True,check=True,timeout=60)
                require(len(d.stdout)==N and sha(d.stdout)==m["sample_sha256"] and d.stderr.decode().strip()==m["decode_receipt"])
                count+=1;rows.append({"name":m["name"],"archive_bytes":len(arc),"raw_sha256":sha(d.stdout)})
            require(len(rows)==24);results[arm]={**r,"rows":rows}
    require(count==120)
    out={"status":"PASS","scope":"SILESIA_FROZEN_LIBRARY_TRANSFER_24MB_SAMPLE_NOT_FULL_CORPUS",
       "exact_sample_replays":count,"source_files":12,"raw_bytes_per_arm":24*N,"arms":results,
       "net_package_gain_vs_base":{a:results["base"]["package_bytes"]-r["package_bytes"] for a,r in results.items()},
       "net_package_gain_vs_inherited":{a:results["inherited"]["package_bytes"]-r["package_bytes"] for a,r in results.items()},
       "decoder_training_seed_bytes":0,"decoder_model_bytes":0,"learning":"NONE","promotion":"NONE_AUTOMATIC"}
    dump(pathlib.Path("SILESIA-ACCEPT.json"),out)
    print("SILESIA_ACCEPT|"+json.dumps(out,sort_keys=True),flush=True)
if __name__=="__main__":
    import sys
    {"freeze":freeze,"samples":samples,"encode":encode,"play":play}[sys.argv[1]]()
