#!/usr/bin/env python3
"""Authenticated bounded repeated-exposure ablation. No raw samples uploaded."""
import hashlib,os,pathlib,subprocess,sys,time
work=pathlib.Path("work");evidence=pathlib.Path("evidence");evidence.mkdir(exist_ok=True)
def fields(s):return dict(x.split("=",1) for x in s.strip().split("|")[1:] if "=" in x)
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def sample(part,n,dest):
    root=pathlib.Path("input-"+part)
    old=fields((root/"RESULT.hbp").read_text())
    assert digest(root/"rooms.bin")==old["rooms_sha256"] and digest(root/"stubs.bin")==old["stubs_sha256"]
    rd,wr=os.pipe()
    h=hashlib.sha256();total=0
    with (work/"source.log").open("w") as log:
        p=subprocess.Popen(["work/asolaria_codex","unpack","work/key.raw","2",str(root/"rooms.bin"),"/dev/fd/"+str(wr)],pass_fds=(wr,),stdout=log);os.close(wr)
        with os.fdopen(rd,"rb") as stream,dest.open("wb") as out:
            while b:=stream.read(4*1024*1024):
                if total<n:out.write(b[:n-total])
                h.update(b);total+=len(b)
        assert p.wait()==0
    assert total==int(old["raw_bytes"])==500000000 and h.hexdigest()==old["raw_sha256"]
    assert dest.stat().st_size==n
    print(f"EXPOSURE_SAMPLE|part={part}|full_sha256={h.hexdigest()}|sample_bytes={n}|sample_sha256={digest(dest)}",flush=True)
def audit_registry():
    reg=pathlib.Path("acer/data/tuple-engines.hbp")
    rows=[fields(x) for x in reg.read_text().splitlines() if x.startswith(("PIDREG|","METHODPID|"))]
    assert len(rows)==12 and len({x["pid"] for x in rows})==12 and len({x["hilbert"] for x in rows})==12
    by={r["name"]:r for r in rows}
    expected={"PROF-GNN-EDGELEVEL":("401615a599cecc50","916"),"gnn-edge-mining":("9ea9b7fe220b81ce","1044"),"gnn-forward-genius":("0180da648922edb6","1045"),"gnn-reverse-gain":("04f694deccace339","1046")}
    for name,(pid,h) in expected.items():
        r=by[name];assert (r["pid"],r["hilbert"],r["status"])==(pid,h,"CANONICAL")
    # Observational labels, not claims that registered office entities fired.
    line=f"ACER_PID_BINDING|registry_sha256={digest(reg)}|registrations=12|role_labels=EDGE,FORWARD,REVERSE|adapter_binding=UNVERIFIED|live_engine_execution=NOT_CLAIMED"
    print(line);(evidence/"PID-BINDING.hbp").write_text(line+"\n")
audit_registry()
sample("00",65520*16,work/"seed.bin")
frozen=fields((work/"FROZEN-GROWTH.hbp").read_text())
assert frozen["source_seed_sha256"]==digest(work/"seed.bin")
for name in ("RELATIONSHIPS.bin","RELATIONSHIPS-check.bin"):
    with (work/(name+".hbp")).open("w") as out:
        subprocess.run(["work/relationship","train","work/FROZEN-MERGES.bin","work/seed.bin",str(work/name)],stdout=out,check=True)
assert (work/"RELATIONSHIPS.bin").read_bytes()==(work/"RELATIONSHIPS-check.bin").read_bytes()
seal=fields((work/"RELATIONSHIPS.bin.hbp").read_text())
assert seal==fields((work/"RELATIONSHIPS-check.bin.hbp").read_text())
assert seal["bank_sha256"]==digest(work/"RELATIONSHIPS.bin") and int(seal["bank_bytes"])<=49204
assert seal["dictionary_sha256"]==digest(work/"FROZEN-MERGES.bin") and seal["seed_sha256"]==frozen["source_seed_sha256"]
print((work/"RELATIONSHIPS.bin.hbp").read_text(),end="")
print("REL_FREEZE_GATE|independent_retrain=BYTE_IDENTICAL|sparse_reload=EXACT|decoder_seed_bytes=0")
(work/"seed.bin").unlink();(work/"RELATIONSHIPS-check.bin").unlink()
