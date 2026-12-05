#!/usr/bin/env python3
"""Compare a single learned joint key against routed specialist keys.
Use only the accepted held-out inputs and exact frozen keys from run 47553340221.
Build complete physical TAR packages and verify on a separate hosted runner.
"""
import hashlib,json,pathlib,shutil,subprocess,tarfile,tempfile,sys
P=pathlib.Path
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def call(*args,**kw):return subprocess.run([str(x) for x in args],check=True,**kw)
def dump(p,obj):p.write_text(json.dumps(obj,sort_keys=True,indent=2)+"\n")
def concat(paths,dest):
    with dest.open("wb") as f:
        for p in paths:
            with p.open("rb") as s:shutil.copyfileobj(s,f,4*1024*1024)
def build():
    core=P("accepted-core");r=json.loads((core/"CIPC-CORE.json").read_text())
    assert r["status"]=="PASS" and r["wiki_source_run"]==46547067299
    assert r["wiki_full_sha256"]=="b7419346497fd83c3eb6db5069b6c5f001fd28f6ff3791bbb08c29cd21c6a729"
    ref={(v["stack"],v["domain"]):v for v in r["rows"]}
    w=P("routing-work");w.mkdir();out=P("routing-result");out.mkdir()
    b=P("rust/target/release/asolaria_codex").resolve()
    assert b.stat().st_size==ref["WA","wa"]["decoder_bytes"]
    # Rebuild and authenticate held-out bodies from original sources.
    from cipc02_gguf_corpus import prepare
    prepare(w,out)
    assert sha(w/"a-test.bin")==ref["A","a"]["raw_sha256"]
    with (w/"prior.key").open("wb") as f:call("xz","-dc","master-key/masterkey.xz",stdout=f)
    call("gh","run","download","46547067299","-n","wiki10-quant-part-19","-D",w/"wiki")
    pin=json.loads(P(__file__).with_name("cipc02_wiki10_manifest.json").read_text())["parts"][19]
    assert sha(w/"wiki/rooms.bin")==pin["rooms_sha256"] and sha(w/"wiki/stubs.bin")==pin["stubs_sha256"]
    call(b,"unpack",w/"prior.key",2,w/"wiki/rooms.bin",w/"w-test.bin")
    assert sha(w/"w-test.bin")==pin["raw_sha256"]==ref["W","w"]["raw_sha256"]
    concat([w/"w-test.bin",w/"a-test.bin"],w/"wa-test.bin")
    target=ref["WA","wa"]
    assert sha(w/"wa-test.bin")==target["raw_sha256"] and (w/"wa-test.bin").stat().st_size==target["raw_bytes"]
    for name in ("W","A","WA"):
        with (w/(name+".key")).open("wb") as f:call("xz","-dc",core/(name+".key.xz"),stdout=f)
        assert (w/(name+".key")).stat().st_size==33554432
    results=[]
    for name,schedule in (("joint",[("WA","wa")]),("routed",[("W","w"),("A","a")]),("joint-split",[("WA","w"),("WA","a")])):
        members={"decoder":b}
        segments=[]
        for j,(key,domain) in enumerate(schedule):
            src=w/(domain+"-test.bin");n=src.stat().st_size
            v=ref[key,domain]
            keyname=key+".key.xz";arcname=f"segment-{j:02}.arc";arc=w/(name+"-"+arcname)
            members[keyname]=core/keyname;members[arcname]=arc
            assert members[keyname].stat().st_size==v["frozen_key_bytes"]
            call(b,"enc",w/(key+".key"),2,src,n,arc)
            assert arc.stat().st_size==v["archive_bytes"] and sha(src)==v["raw_sha256"]
            segments.append({"key":keyname,"archive":arcname,"raw_bytes":n,"raw_sha256":v["raw_sha256"]})
        manifest={"schema":1,"name":name,"order":2,"segments":segments,"raw_bytes":target["raw_bytes"],"raw_sha256":target["raw_sha256"],
                  "members":{k:{"bytes":v.stat().st_size,"sha256":sha(v)} for k,v in members.items()},
                  "system_dependency":"xz decoder and Linux runtime"}
        mp=w/(name+".json");dump(mp,manifest);members["MANIFEST.json"]=mp
        pkg=out/(name+".tar")
        with tarfile.open(pkg,"w",format=tarfile.USTAR_FORMAT) as t:
            for k,p in sorted(members.items()):
                info=t.gettarinfo(str(p),arcname=k);info.uid=info.gid=0;info.uname=info.gname="";info.mtime=0;info.mode=0o644
                with p.open("rb") as f:t.addfile(info,f)
        row={"name":name,"bytes":pkg.stat().st_size,"sha256":sha(pkg),"payload_bytes":sum(members[s["archive"]].stat().st_size for s in segments),"key_bytes":sum(p.stat().st_size for k,p in members.items() if k.endswith(".key.xz")),"raw_bytes":target["raw_bytes"],"raw_sha256":target["raw_sha256"]}
        results.append(row);print("CIPC_ROUTED|"+json.dumps(row,sort_keys=True),flush=True)
        for seg in segments:members[seg["archive"]].unlink()
    dump(out/"ROUTING.json",{"status":"PACKAGED","source_run":47553340221,"rows":results,"source_boundaries_known":True,"general_router_claim":False})
def play():
    root=P("routing-result");r=json.loads((root/"ROUTING.json").read_text())
    assert r["status"]=="PACKAGED" and r["source_run"]==47553340221
    assert {x["name"] for x in r["rows"]}=={"joint","routed","joint-split"} and len(r["rows"])==3
    for row in r["rows"]:
        pkg=root/(row["name"]+".tar")
        assert pkg.stat().st_size==row["bytes"] and sha(pkg)==row["sha256"]
        with tempfile.TemporaryDirectory() as td:
            d=P(td)
            with tarfile.open(pkg,"r:") as t:
                infos=t.getmembers();names=[m.name for m in infos]
                assert len(names)==len(set(names)) and all(m.isfile() and P(m.name).name==m.name for m in infos)
                manifest=json.load(t.extractfile("MANIFEST.json"))
                assert set(names)=={"MANIFEST.json",*manifest["members"]} and manifest["name"]==row["name"] and manifest["order"]==2
                for k,v in manifest["members"].items():
                    with (d/k).open("wb") as f:shutil.copyfileobj(t.extractfile(k),f,4*1024*1024)
                    assert (d/k).stat().st_size==v["bytes"] and sha(d/k)==v["sha256"]
            decoder=d/"decoder";decoder.chmod(0o700);h=hashlib.sha256();n=0
            for seg in manifest["segments"]:
                assert seg["key"] in manifest["members"] and seg["archive"] in manifest["members"]
                key=d/"key.raw";dst=d/"back.bin"
                with key.open("wb") as f:call("xz","-dc",d/seg["key"],stdout=f)
                assert key.stat().st_size==33554432
                call(decoder,"dec",key,2,d/seg["archive"],seg["raw_bytes"],dst,cwd=d)
                assert dst.stat().st_size==seg["raw_bytes"] and sha(dst)==seg["raw_sha256"]
                with dst.open("rb") as f:
                    while b:=f.read(4*1024*1024):h.update(b);n+=len(b)
                dst.unlink();key.unlink()
            assert n==manifest["raw_bytes"]==row["raw_bytes"] and h.hexdigest()==manifest["raw_sha256"]==row["raw_sha256"]
        print("CIPC_ROUTED_PLAY|name="+row["name"]+"|exact=1|status=PASS",flush=True)
    r["status"]="PASS";r["independent_exact_packages"]=3
    sizes={x["name"]:x["bytes"] for x in r["rows"]};r["joint_gain_vs_routed_bytes"]=sizes["routed"]-sizes["joint"]
    dump(P("ROUTING-PLAY.json"),r)
if __name__=="__main__":
    if sys.argv[1]=="build":build()
    elif sys.argv[1]=="play":play()
    else:raise SystemExit("unknown command")
