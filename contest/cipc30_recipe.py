#!/usr/bin/env python3
"""Second-generation representation of accepted statistical freezes (not raw archives)."""
import hashlib,json,pathlib,subprocess,shutil,sys,lzma,struct
P=pathlib.Path
def sha(p):
    with P(p).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def call(*a,**kw):return subprocess.run(list(map(str,a)),check=True,**kw)
def dump(p,x):P(p).write_text(json.dumps(x,sort_keys=True,indent=2)+"\n")
def xz(src,dst):
    with P(dst).open("wb") as f:call("xz","-3","-c",src,stdout=f)
def unxz(src,dst):
    with P(dst).open("wb") as f:call("xz","-dc",src,stdout=f)
def varint(f):
    x=0
    for i in range(10):
        b=f.read(1);assert len(b)==1
        v=b[0];assert i<9 or v<=1;x|=(v&127)<<(7*i)
        if v<128:
            assert i==0 or v!=0
            return x
    raise AssertionError("overlong varint")
def independent_decode(src,dst):
    with lzma.open(src,"rb") as f,P(dst).open("wb") as w:
        assert f.read(8)==b"CNT30V01";n=f.read(8);assert len(n)==8
        w.write(b"CNT27001"+n);mass=0
        for _ in range((1<<24)//256):
            mask=f.read(32);assert len(mask)==32
            data=bytearray(4096)
            for i in range(256):
                if mask[i//8]&(1<<(i%8)):
                    a,b=varint(f),varint(f);assert a or b
                    struct.pack_into("<QQ",data,16*i,a,b);mass+=a+b
            w.write(data)
        assert not f.read(1) and mass==8*int.from_bytes(n,"little")
def freeze():
    out=P("recipe");out.mkdir()
    receipt=json.loads(P("accepted/FULL-POPULATION-PLAY.json").read_text())
    assert receipt["status"]=="PASS" and receipt["independently_verified_key_entries"]==50331648
    shutil.copyfile("accepted/FULL-POPULATION-PLAY.json",out/"SOURCE.json")
    shutil.copyfile("counter",out/"counter")
    rows=[];original=0
    for arm,r in zip(("W","A","WA"),receipt["populations"]):
        root=P("pop-"+arm);assert r["arm"]==arm
        assert json.loads((root/"POPULATION.json").read_text())==r
        shutil.copyfile(root/"POPULATION.json",out/(arm+".json"))
        row={"arm":arm,"counts_sha256":r["counts_sha256"],"key_sha256":r["key_sha256"],"counts_xz_bytes":r["counts_xz_bytes"],"key_xz_bytes":r["key_xz_bytes"]}
        for kind in ("counts","key"):
            p=root/(kind+".xz");assert p.stat().st_size==r[kind+"_xz_bytes"]
            row[kind+"_xz_sha256"]=sha(p);original+=p.stat().st_size
        if arm!="WA":
            unxz(root/"counts.xz","raw.counts");assert sha("raw.counts")==r["counts_sha256"]
            call("./count-codec","encode","raw.counts","sparse.bin")
            call("./count-codec","decode","sparse.bin","back.counts");assert sha("back.counts")==r["counts_sha256"]
            xz("sparse.bin","sparse.xz")
            row["sparse_xz_bytes"]=P("sparse.xz").stat().st_size
            mode="sparse" if row["sparse_xz_bytes"]<row["counts_xz_bytes"] else "dense"
            chosen=P("sparse.xz") if mode=="sparse" else root/"counts.xz"
            dest=out/(arm+".counts.xz");shutil.copyfile(chosen,dest)
            row.update(mode=mode,retained_bytes=dest.stat().st_size,retained_sha256=sha(dest))
            for p in ("raw.counts","sparse.bin","back.counts","sparse.xz"):P(p).unlink()
        else:row.update(mode="sum",retained_bytes=0)
        rows.append(row)
    meta=sum((out/p).stat().st_size for p in ("W.json","A.json","WA.json","SOURCE.json"))
    dump(out/"RECIPE.json",{"version":"CIPC30-V1","status":"FROZEN","rows":rows,"original_data_bytes":original,"shared_metadata_bytes":meta,"counter_sha256":sha(out/"counter"),"counter_bytes":(out/"counter").stat().st_size,"independent_decoder_source_sha256":sha("contest/cipc30_recipe.py"),"independent_decoder_source_bytes":P("contest/cipc30_recipe.py").stat().st_size})
    shutil.copyfile("contest/cipc30_recipe.py",out/"restore.py")
    print("POP_RECIPE_FREEZE|"+json.dumps({"rows":rows,"original_data_bytes":original},sort_keys=True),flush=True)
def play():
    root=P("recipe");m=json.loads((root/"RECIPE.json").read_text());assert m["status"]=="FROZEN" and sha(root/"counter")==m["counter_sha256"] and sha(root/"restore.py")==m["independent_decoder_source_sha256"]
    assert not any(P("pop-"+a).exists() for a in ("W","A","WA"))
    import os
    os.chmod(root/"counter",0o755)
    for row in m["rows"][:2]:
        arm=row["arm"];p=root/(arm+".counts.xz");assert sha(p)==row["retained_sha256"]
        if row["mode"]=="dense":unxz(p,arm+".counts")
        else:
            assert row["mode"]=="sparse";independent_decode(p,arm+".counts")
        assert sha(arm+".counts")==row["counts_sha256"]
    call(root/"counter","merge-counts","W.counts","A.counts","WA.counts")
    for row in m["rows"]:
        arm=row["arm"];assert sha(arm+".counts")==row["counts_sha256"]
        call(root/"counter","key-counts",arm+".counts",arm+".key");assert sha(arm+".key")==row["key_sha256"]
        p=P("pop-"+arm);p.mkdir()
        shutil.copyfile(root/(arm+".json"),p/"POPULATION.json")
        for kind in ("counts","key"):
            xz(arm+"."+kind,p/(kind+".xz"))
            assert sha(p/(kind+".xz"))==row[kind+"_xz_sha256"]
            P(arm+"."+kind).unlink()
    # Separate independent integer quantization and count-addition verifier.
    call(sys.executable,"contest/cipc27_verify.py")
    independent=json.loads(P("FULL-POPULATION-PLAY.json").read_text())
    assert independent==json.loads((root/"SOURCE.json").read_text())
    shared=m["shared_metadata_bytes"]+m["counter_bytes"]
    baseline=m["original_data_bytes"]+shared
    retained=sum(r["retained_bytes"] for r in m["rows"])+shared+(root/"RECIPE.json").stat().st_size+(root/"restore.py").stat().st_size
    result=dict(m,status="PASS",exact_original_frozen_members=6,independent_probability_entries=50331648,baseline_member_bytes=baseline,recipe_member_bytes=retained,bytes_saved=baseline-retained,scope="FULL_POPULATION_STATISTICS_ONLY_NOT_RAW_ARCHIVES",xz_runtime_excluded_both=True)
    P("recipe-play").mkdir();dump("recipe-play/RESULT.json",result)
    print("POP_RECIPE_PLAY|"+json.dumps({k:v for k,v in result.items() if k!="rows"},sort_keys=True),flush=True)
if __name__=="__main__":
    {"freeze":freeze,"play":play}[sys.argv[1]]()
