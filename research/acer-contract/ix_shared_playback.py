#!/usr/bin/env python3
"""Build and independently replay a single-bank Wiki10 archive.

Python handles packaging, SHA-256 and process orchestration; the pinned
Rust 1.81 integer-only IX binary performs all encoding and decoding.
"""
import concurrent.futures
import hashlib
import json
import os
import pathlib
import subprocess
import sys
import tarfile

P = pathlib.Path
PARTS = [f"part-{i:02d}" for i in range(20)]
BANK = ["ix", "FROZEN-MERGES.bin", "alphabet-1024.json", "IX-CONTROL.bin"]
BASELINE = 2672829569

def fields(line):
    return dict(x.split("=",1) for x in line.strip().split("|")[1:] if "=" in x)

def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def write_json(path,obj):
    path.write_text(json.dumps(obj,sort_keys=True,separators=(",",":"))+"\n")

def prior_rows(path):
    lines=path.read_text().splitlines()
    assert len(lines)==61
    seal=fields(lines[0])
    assert int(seal["selected_bytes"])==BASELINE
    rows={}
    for line in lines[1:]:
        r=fields(line)
        if r.get("arm")=="ix-control":
            assert r["part"] not in rows
            assert r["reverse"]=="EXACT" and r["decoder_seed_bytes"]=="0"
            rows[r["part"]]=r
    assert set(rows)==set(PARTS)
    return rows

def decode(root,arc,expected):
    cmd=[str(root/"ix"),"decode",str(root/"FROZEN-MERGES.bin"),str(root/"IX-CONTROL.bin")]
    h=hashlib.sha256()
    n=0
    with arc.open("rb") as inp, subprocess.Popen(cmd,stdin=inp,stdout=subprocess.PIPE,stderr=subprocess.PIPE) as p:
        while b:=p.stdout.read(4*1024*1024):
            h.update(b)
            n+=len(b)
        log=p.stderr.read().decode()
        assert p.wait()==0,log
    r=fields(log)
    assert n==int(expected["raw_bytes"])==500000000
    assert h.hexdigest()==expected["raw_sha256"]
    for k in ("state_sha256","bank_sha256","decoder_seed_bytes","updates_stored","archive_bytes"):
        assert r[k]==str(expected[k]),(k,r[k],expected[k])
    return n,h.hexdigest()

def part(part_id):
    assert part_id in PARTS
    w=P("work")
    src=P("input")
    out=P("derived")
    out.mkdir()
    expected=prior_rows(P("prior/IX-FANIN.hbp"))[part_id]
    old=fields((src/"RESULT.hbp").read_text())
    for f in ("rooms","stubs"):
        assert digest(src/(f+".bin"))==old[f+"_sha256"]
    assert old["raw_sha256"]==expected["raw_sha256"]
    assert digest(w/"FROZEN-MERGES.bin")==expected["dictionary_sha256"]
    assert digest(w/"IX-CONTROL.bin")==expected["bank_sha256"]
    rd,wr=os.pipe()
    arc=out/(part_id+".arc")
    with (w/"source.log").open("w") as sl,(w/"encode.log").open("w") as el,arc.open("wb") as af:
        p=subprocess.Popen([str(w/"asolaria_codex"),"unpack",str(w/"key.raw"),"2",str(src/"rooms.bin"),"/dev/fd/"+str(wr)],pass_fds=(wr,),stdout=sl)
        os.close(wr)
        with os.fdopen(rd,"rb") as stream:
            q=subprocess.run([str(w/"ix"),"encode",str(w/"FROZEN-MERGES.bin"),str(w/"IX-CONTROL.bin")],stdin=stream,stdout=af,stderr=el)
        assert q.returncode==0 and p.wait()==0
    source=fields((w/"source.log").read_text())
    enc=fields((w/"encode.log").read_text())
    assert source["body_sha256"]==expected["raw_sha256"]
    assert int(source["body_bytes"])==500000000
    for k in ("state_sha256","bank_sha256","decoder_seed_bytes","updates_stored","archive_bytes"):
        assert enc[k]==expected[k],k
    assert digest(arc)==expected["archive_sha256"]
    assert arc.stat().st_size==int(expected["archive_bytes"])
    decode(w,arc,expected)
    write_json(out/(part_id+".json"),expected)
    print("IX_SHARED_PART|"+part_id+"|exact=1|archive_sha256="+digest(arc),flush=True)

def pack():
    import shutil
    root=P("package")
    root.mkdir()
    (root/"parts").mkdir()
    prior=P("prior/IX-FANIN.hbp")
    expected=prior_rows(prior)
    for name in BANK:
        shutil.copyfile(P("work")/name,root/name)
    (root/"ix").chmod(0o755)
    shutil.copyfile(prior,root/"IX-FANIN.hbp")
    records=[]
    for part_id in PARTS:
        d=P("parts")/("shared-"+part_id)
        row=json.loads((d/(part_id+".json")).read_text())
        assert row==expected[part_id]
        arc=d/(part_id+".arc")
        assert digest(arc)==row["archive_sha256"]
        assert arc.stat().st_size==int(row["archive_bytes"])
        shutil.move(arc,root/"parts"/arc.name)
        records.append(row)
    bank_hashes={name:digest(root/name) for name in BANK}
    assert all(r["dictionary_sha256"]==bank_hashes["FROZEN-MERGES.bin"] and r["bank_sha256"]==bank_hashes["IX-CONTROL.bin"] for r in records)
    write_json(root/"manifest.json",{"format":"IX_SHARED_V1","platform":"linux-x86_64","bank_sha256":bank_hashes,"prior_receipt_sha256":digest(root/"IX-FANIN.hbp"),"parts":records,"raw_bytes":10000000000})
    paths=sorted(p for p in root.rglob("*") if p.is_file())
    logical=sum(p.stat().st_size for p in paths)
    out=P("wiki10-shared.tar")
    with tarfile.open(out,"w",format=tarfile.USTAR_FORMAT) as tar:
        for p in paths:
            info=tar.gettarinfo(str(p),arcname=p.relative_to(root).as_posix())
            info.uid=info.gid=0
            info.uname=info.gname=""
            info.mtime=0
            info.mode=0o755 if p.name=="ix" else 0o644
            with p.open("rb") as f: tar.addfile(info,f)
    actual=out.stat().st_size
    assert actual>=logical
    receipt={"package_bytes":actual,"logical_bytes":logical,"tar_overhead":actual-logical,"package_sha256":digest(out),"previous_bytes":BASELINE,"gain_bytes":BASELINE-actual,"status":"PACKAGED_PENDING_INDEPENDENT_REPLAY"}
    write_json(P("IX-SHARED-PACK.json"),receipt)
    print("IX_SHARED_PACK|"+json.dumps(receipt,sort_keys=True),flush=True)

def replay_one(root,row):
    arc=root/"parts"/(row["part"]+".arc")
    assert digest(arc)==row["archive_sha256"]
    assert arc.stat().st_size==int(row["archive_bytes"])
    n,h=decode(root,arc,row)
    print(f"IX_SHARED_REPLAY|part={row['part']}|raw_bytes={n}|raw_sha256={h}|exact=1",flush=True)
    return n

def replay(package,receipt):
    package=P(package)
    receipt=json.loads(P(receipt).read_text())
    assert digest(package)==receipt["package_sha256"]
    assert package.stat().st_size==receipt["package_bytes"]
    root=P("playback")
    root.mkdir()
    allowed=set(BANK+["manifest.json","IX-FANIN.hbp"]+["parts/"+p+".arc" for p in PARTS])
    with tarfile.open(package,"r:") as tar:
        members=tar.getmembers()
        assert len(members)==len(allowed) and {m.name for m in members}==allowed
        assert all(m.isfile() for m in members)
        for m in members:
            target=root/m.name
            target.parent.mkdir(exist_ok=True,parents=True)
            with tar.extractfile(m) as inp,target.open("wb") as out:
                while b:=inp.read(4*1024*1024): out.write(b)
    (root/"ix").chmod(0o755)
    m=json.loads((root/"manifest.json").read_text())
    assert m["format"]=="IX_SHARED_V1" and m["raw_bytes"]==10000000000
    assert set(m["bank_sha256"])==set(BANK)
    for name,h in m["bank_sha256"].items(): assert digest(root/name)==h
    assert digest(root/"IX-FANIN.hbp")==m["prior_receipt_sha256"]
    prior=prior_rows(root/"IX-FANIN.hbp")
    assert [r["part"] for r in m["parts"]]==PARTS
    assert all(r==prior[r["part"]] for r in m["parts"])
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        futures=[pool.submit(replay_one,root,r) for r in m["parts"]]
        total=sum(f.result() for f in futures)
    assert total==10000000000
    receipt.update({"raw_bytes":total,"exact_parts":20,"decoder_seed_bytes":0,"status":"PASS" if receipt["gain_bytes"]>0 else "EXACT_NO_GAIN"})
    write_json(P("IX-SHARED-ACCEPT.json"),receipt)
    print("IX_SHARED_ACCEPT|"+json.dumps(receipt,sort_keys=True),flush=True)

if __name__=="__main__":
    if sys.argv[1]=="part": part(sys.argv[2])
    elif sys.argv[1]=="pack": pack()
    elif sys.argv[1]=="replay": replay(sys.argv[2],sys.argv[3])
    else: raise SystemExit("unknown operation")
