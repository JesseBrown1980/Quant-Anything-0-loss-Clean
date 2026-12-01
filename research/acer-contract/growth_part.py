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
seed=work/"seed.bin";heldout=work/"heldout.bin"
sample("00",65520*16,seed);sample("19",65520*128,heldout)
rounds=int(sys.argv[1]);adaptive=int(sys.argv[2])
prior=work/"NEURAL-PRIOR.bin";dictionary=work/"GLYPH-MERGES.bin";alphabet=work/"alphabet-1024.json";binary=work/"growth"
arg="adaptive" if adaptive else "fixed"
rows=[]
for name,target in [("repeat",seed),("heldout",heldout)]:
    arc=work/"candidate.arc";start=time.monotonic_ns()
    with target.open("rb") as src,arc.open("wb") as dst,(work/"encode.log").open("w") as log:
        subprocess.run([str(binary),"encode",str(dictionary),arg,str(rounds),str(seed)],stdin=src,stdout=dst,stderr=log,check=True)
    enc=fields((work/"encode.log").read_text())
    h=hashlib.sha256();size=0
    with arc.open("rb") as src,(work/"decode.log").open("w") as log:
        p=subprocess.Popen([str(binary),"decode",str(dictionary),arg,str(rounds),str(seed)],stdin=src,stdout=subprocess.PIPE,stderr=log)
        while b:=p.stdout.read(4*1024*1024):h.update(b);size+=len(b)
        assert p.wait()==0
    dec=fields((work/"decode.log").read_text())
    assert all(enc[k]==dec[k] for k in enc if k!="phase")
    assert size==target.stat().st_size and h.hexdigest()==digest(target) and arc.stat().st_size==int(enc["archive_bytes"])
    assert enc["updates_stored"]=="0"
    assert 512<=int(enc["initial_vocab"])<=int(enc["final_vocab"])<=1024
    assert int(enc["promotions"])==int(enc["final_vocab"])-512
    if not adaptive:assert int(enc["promotions"])==0
    assert int(enc["seed_bytes"])==(seed.stat().st_size if rounds else 0)
    seed_charge=int(enc["seed_bytes"])
    fixed=binary.stat().st_size+dictionary.stat().st_size+alphabet.stat().st_size+0
    row=f"GROWTH_RESULT|rounds={rounds}|adaptive={adaptive}|target={name}|target_bytes={size}|target_sha256={h.hexdigest()}|seed_bytes_charged={seed_charge}|seed_symbols={enc['seed_symbols']}|target_symbols={enc['target_symbols']}|archive_bytes={arc.stat().st_size}|fixed_decoder_dictionary_prior_bytes={fixed}|fully_charged_bytes={arc.stat().st_size+seed_charge+fixed}|initial_state_sha256={enc['initial_state_sha256']}|final_state_sha256={enc['final_state_sha256']}|initial_vocab={enc['initial_vocab']}|final_vocab={enc['final_vocab']}|promotions={enc['promotions']}|initial_dictionary_sha256={enc['initial_dictionary_sha256']}|final_dictionary_sha256={enc['final_dictionary_sha256']}|updates_stored=0|reverse=EXACT|elapsed_ns={time.monotonic_ns()-start}"
    print(row,flush=True);rows.append(row)
    arc.unlink()
assert fields(rows[0])["initial_state_sha256"]==fields(rows[1])["initial_state_sha256"]
assert fields(rows[0])["initial_dictionary_sha256"]==fields(rows[1])["initial_dictionary_sha256"]
(evidence/"RESULT.hbp").write_text("\n".join(rows)+"\n")
seed.unlink();heldout.unlink()
