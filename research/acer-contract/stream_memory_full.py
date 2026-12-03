#!/usr/bin/env python3
"""Full-corpus evaluation of two nine-batch frozen IX catalogs with retained learning memory.
Each candidate is global, not selected separately for each partition.
All exact inverse checks use original IX binary with no training source.
"""
import concurrent.futures
import hashlib,json,os,pathlib,shutil,struct,subprocess,sys,tarfile
from white_room_compact import unpack
from ix_shared_playback import digest,fields,prior_rows,write_json,PARTS,decode

P=pathlib.Path
W=P("work")
ARMS={"feedback":"STREAM-feedback.bin","length":"STREAM-length.bin"}
BASE=2604462080
BASE_PAYLOAD=2600553926
MEMORY=["WR-COMPACT.bin","white_room_compact.py"]
MEMORY_SHA="05ea23398a0c5b801e547a3914148b120cccccd2a6d46ba2db262f1cbda3bbf4"
RAW=10000000000
COMMON=["ix","FROZEN-MERGES.bin","alphabet-1024.json"]

def source_rows():
    return prior_rows(P("prior/IX-FANIN.hbp"))

def catalogs():
    records=json.loads((W/"STREAM-FINAL.json").read_text())["arms"]
    assert records["feedback"]["accepted"]==[12,286,342,351,197,352,371]
    assert records["length"]["accepted"]==[272,111,371,197,340]
    mem=W/"WR-COMPACT.bin"
    assert digest(mem)==MEMORY_SHA and mem.stat().st_size==11693
    rebuilt=unpack(mem.read_bytes())
    for a,(ledger,b) in rebuilt.items():
        assert ledger==(W/f"STREAM-{a}.hbp").read_bytes()
        assert b==(W/f"STREAM-{a}.bin").read_bytes()
    original=(W/"IX.bin").read_bytes()
    assert original[:8]==b"ACERIX01" and len(original)==4140
    assert struct.unpack_from("<HH",original,40)==(512,512)
    pool=list(struct.iter_unpack("<HH",original[44:2092]))
    for arm,name in ARMS.items():
        b=W/name
        ids=records[arm]["accepted"]
        rebuilt=original[:40]+struct.pack("<HH",len(ids),0)+b"".join(struct.pack("<HH",*pool[i]) for i in ids)
        assert b.read_bytes()==rebuilt
        if "bank_sha256" in records[arm]:assert digest(b)==records[arm]["bank_sha256"]
        assert b.stat().st_size==records[arm]["bank_bytes"]
    return records

def part(part_id):
    assert part_id in PARTS
    out=P("derived");out.mkdir()
    old=fields(P("input/RESULT.hbp").read_text())
    expected=source_rows()[part_id]
    for f in ("rooms","stubs"):
        assert digest(P("input")/(f+".bin"))==old[f+"_sha256"]
    assert old["raw_sha256"]==expected["raw_sha256"]
    assert digest(W/"FROZEN-MERGES.bin")==expected["dictionary_sha256"]
    catalogs()
    raw=W/"raw.bin"
    with (W/"source.log").open("wb") as log:
        subprocess.run([str(W/"asolaria_codex"),"unpack",str(W/"key.raw"),"2","input/rooms.bin",str(raw)],stdout=log,check=True)
    assert raw.stat().st_size==500000000 and digest(raw)==expected["raw_sha256"]
    for arm,name in ARMS.items():
        d=out/arm;d.mkdir()
        root=W/("decode-"+arm);root.mkdir()
        for f in ("ix","FROZEN-MERGES.bin"):
            os.link(W/f,root/f)
        shutil.copyfile(W/name,root/"IX-CONTROL.bin")
        arc=d/(part_id+".arc")
        cmd=[str(root/"ix"),"encode",str(root/"FROZEN-MERGES.bin"),str(root/"IX-CONTROL.bin")]
        with raw.open("rb") as inp,arc.open("wb") as af:
            e=subprocess.run(cmd,stdin=inp,stdout=af,stderr=subprocess.PIPE,check=True)
        enc=fields(e.stderr.decode())
        assert int(enc["raw_bytes"])==500000000
        assert enc["dict_sha256"]==expected["dictionary_sha256"]
        assert enc["bank_sha256"]==digest(W/name)
        assert enc["decoder_seed_bytes"]==enc["updates_stored"]=="0"
        assert int(enc["archive_bytes"])==arc.stat().st_size
        row={"part":part_id,"arm":arm,"raw_bytes":500000000,"raw_sha256":expected["raw_sha256"],
            "state_sha256":enc["state_sha256"],"bank_sha256":enc["bank_sha256"],
            "dictionary_sha256":enc["dict_sha256"],"archive_bytes":arc.stat().st_size,
            "archive_sha256":digest(arc),"decoder_seed_bytes":0,"updates_stored":0,
            "control_archive_bytes":int(expected["archive_bytes"])}
        decode(root,arc,row)
        write_json(d/(part_id+".json"),row)
        print("STREAM_MEMORY_PART|"+json.dumps(row,sort_keys=True),flush=True)
    raw.unlink()

def pack():
    cats=catalogs()
    shutil.copyfile(P(__file__).with_name("white_room_compact.py"),W/"white_room_compact.py")
    prior=source_rows()
    records={}
    total_control=sum(int(r["archive_bytes"]) for r in prior.values())
    common={n:digest(W/n) for n in COMMON+MEMORY}
    src=P("prior/IX-FANIN.hbp")
    # Charge original authenticated source receipt and all actual package bytes.
    # USTAR record size is fixed; final archive is padded to 10240 bytes.
    def padded(n):return 512+((n+511)//512)*512
    estimates={}
    manifests={}
    for arm,name in ARMS.items():
        rows=[]
        for part_id in PARTS:
            d=P("parts")/("full-"+part_id)/arm
            r=json.loads((d/(part_id+".json")).read_text())
            assert r["part"]==part_id and r["arm"]==arm
            assert r["raw_sha256"]==prior[part_id]["raw_sha256"]
            assert r["control_archive_bytes"]==int(prior[part_id]["archive_bytes"])
            assert r["dictionary_sha256"]==common["FROZEN-MERGES.bin"]
            assert r["bank_sha256"]==digest(W/name)
            assert r["decoder_seed_bytes"]==r["updates_stored"]==0
            arc=d/(part_id+".arc")
            assert arc.stat().st_size==r["archive_bytes"] and digest(arc)==r["archive_sha256"]
            rows.append(r)
        assert sum(r["raw_bytes"] for r in rows)==RAW
        manifest={"format":"IX_STREAM_MEMORY_V1","arm":arm,"raw_bytes":RAW,"platform":"linux-x86_64",
          "bank_sha256":{**common,"IX-CONTROL.bin":digest(W/name)},
          "source_receipt_sha256":digest(src),"parts":rows}
        m=(json.dumps(manifest,sort_keys=True,separators=(",",":"))+"\n").encode()
        manifests[arm]=m;records[arm]=rows
        sizes=[(W/n).stat().st_size for n in COMMON+MEMORY]+[(W/name).stat().st_size,src.stat().st_size,len(m)]+[r["archive_bytes"] for r in rows]
        payload=sum(r["archive_bytes"] for r in rows)
        tar_bytes=((sum(map(padded,sizes))+1024+10239)//10240)*10240
        ledger=cats[arm]["ledger_bytes"]
        memory_charge=sum((W/n).stat().st_size for n in MEMORY)
        payload_only_tar=((sum(map(padded,sizes))-sum(padded((W/n).stat().st_size) for n in MEMORY)+1024+10239)//10240)*10240
        estimates[arm]={"payload_bytes":payload,"control_payload_bytes":total_control,"payload_gain_bytes":total_control-payload,
            "package_bytes":tar_bytes,"logical_bytes":sum(sizes),"package_gain_bytes":BASE-tar_bytes,
            "original_learning_ledger_bytes":ledger,"compact_memory_and_decoder_source_bytes":memory_charge,"package_without_memory_members_bytes_estimate":payload_only_tar,"prior_winner_payload_gain_bytes":BASE_PAYLOAD-payload}
    # Select one catalog globally; no per-part oracle selection.
    arm=min(ARMS,key=lambda a:(estimates[a]["package_bytes"],a))
    root=P("package");root.mkdir();(root/"parts").mkdir()
    for n in COMMON+MEMORY:shutil.copyfile(W/n,root/n)
    shutil.copyfile(W/ARMS[arm],root/"IX-CONTROL.bin")
    shutil.copyfile(src,root/"IX-FANIN.hbp")
    (root/"manifest.json").write_bytes(manifests[arm])
    for r in records[arm]:
        n=r["part"]+".arc";shutil.move(P("parts")/("full-"+r["part"])/arm/n,root/"parts"/n)
    tarpath=P("wiki10-stream-memory.tar")
    with tarfile.open(tarpath,"w",format=tarfile.USTAR_FORMAT) as tar:
        for p in sorted(p for p in root.rglob("*") if p.is_file()):
            info=tar.gettarinfo(str(p),arcname=p.relative_to(root).as_posix())
            info.uid=info.gid=info.mtime=0;info.uname=info.gname=""
            info.mode=0o755 if p.name=="ix" else 0o644
            with p.open("rb") as f:tar.addfile(info,f)
    assert tarpath.stat().st_size==estimates[arm]["package_bytes"]
    receipt={"selected_arm":arm,"arms":estimates,"baseline_bytes":BASE,
       "package_bytes":tarpath.stat().st_size,"package_sha256":digest(tarpath),
       "raw_bytes":RAW,"status":"PACKAGED_PENDING_REPLAY","exact_candidate_parts":40}
    write_json(P("STREAM-MEMORY-PACK.json"),receipt)
    print("STREAM_MEMORY_PACK|"+json.dumps(receipt,sort_keys=True),flush=True)

def replay():
    tarpath=P("wiki10-stream-memory.tar");receipt=json.loads(P("STREAM-MEMORY-PACK.json").read_text())
    assert digest(tarpath)==receipt["package_sha256"] and tarpath.stat().st_size==receipt["package_bytes"]
    root=P("playback");root.mkdir()
    allowed=set(COMMON+MEMORY+["IX-CONTROL.bin","IX-FANIN.hbp","manifest.json"]+["parts/"+p+".arc" for p in PARTS])
    with tarfile.open(tarpath,"r:") as tar:
        members=tar.getmembers()
        assert len(members)==len(allowed) and {m.name for m in members}==allowed
        for m in members:
            assert m.isfile()
            p=root/m.name;p.parent.mkdir(exist_ok=True,parents=True)
            with tar.extractfile(m) as inp,p.open("wb") as out:shutil.copyfileobj(inp,out)
    (root/"ix").chmod(0o755)
    m=json.loads((root/"manifest.json").read_text())
    assert m["format"]=="IX_STREAM_MEMORY_V1" and m["raw_bytes"]==RAW
    assert m["arm"]==receipt["selected_arm"]
    for n,h in m["bank_sha256"].items():assert digest(root/n)==h
    assert set(m["bank_sha256"])==set(COMMON+MEMORY+["IX-CONTROL.bin"])
    assert digest(root/"WR-COMPACT.bin")==MEMORY_SHA
    assert (root/"white_room_compact.py").read_bytes()==P(__file__).with_name("white_room_compact.py").read_bytes()
    reconstructed=unpack((root/"WR-COMPACT.bin").read_bytes())
    assert len(reconstructed)==5
    assert reconstructed[m["arm"]][1]==(root/"IX-CONTROL.bin").read_bytes()
    assert sum(len(x[0].splitlines()) for x in reconstructed.values())==225
    assert digest(root/"IX-FANIN.hbp")==m["source_receipt_sha256"]
    prior=prior_rows(root/"IX-FANIN.hbp")
    assert [r["part"] for r in m["parts"]]==PARTS
    def one(r):
        assert r["raw_sha256"]==prior[r["part"]]["raw_sha256"]
        p=root/"parts"/(r["part"]+".arc")
        assert digest(p)==r["archive_sha256"] and p.stat().st_size==r["archive_bytes"]
        n,h=decode(root,p,r)
        print(f"STREAM_MEMORY_REPLAY|part={r['part']}|bytes={n}|sha256={h}|exact=1",flush=True)
        return n
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        assert sum(pool.map(one,m["parts"]))==RAW
    r=receipt["arms"][receipt["selected_arm"]]
    receipt.update({"exact_parts":20,"decoder_seed_bytes":0,"decoder_learning_history_bytes":0,"retained_learning_memory_bytes":11693,"exact_learning_ledgers":5,"exact_learning_rows":225,
      "gain_bytes":BASE-receipt["package_bytes"],"status":"PASS" if receipt["package_bytes"]<BASE and r["prior_winner_payload_gain_bytes"]>0 else "EXACT_NO_GAIN",
      "scope":"GLOBAL_CATALOG_SELECTED_ON_WIKI10_NOT_UNSEEN_GENERALIZATION"})
    write_json(P("STREAM-MEMORY-ACCEPT.json"),receipt)
    print("STREAM_MEMORY_ACCEPT|"+json.dumps(receipt,sort_keys=True),flush=True)

if __name__=="__main__":
    if sys.argv[1]=="part":part(sys.argv[2])
    elif sys.argv[1]=="pack":pack()
    elif sys.argv[1]=="replay":replay()
    else:raise SystemExit("unknown command")
