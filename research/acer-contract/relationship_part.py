#!/usr/bin/env python3
"""Full-partition learned glyph replay; keep all previously accepted candidates."""
import hashlib,os,pathlib,subprocess,sys,time,shutil
part=sys.argv[1];root=pathlib.Path("input");w=pathlib.Path("work");out=pathlib.Path("derived");out.mkdir(exist_ok=True)
def fields(s):return dict(x.split("=",1) for x in s.strip().split("|")[1:] if "=" in x)
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
old=fields((root/"RESULT.hbp").read_text())
assert digest(root/"rooms.bin")==old["rooms_sha256"] and digest(root/"stubs.bin")==old["stubs_sha256"]
before=sum((root/f).stat().st_size for f in ("rooms.bin","stubs.bin"))
old_lines=[l for l in pathlib.Path("prior/FROZEN-FANIN.hbp").read_text().splitlines() if fields(l).get("part")==part]
assert len(old_lines)==2
prev=fields(old_lines[-1]);assert prev["raw_sha256"]==old["raw_sha256"] and int(prev["baseline_bytes"])==before
prev_cost=int(prev["selected_cost_before_receipt"])
if prev["winner"]!="PREVIOUS":prev_cost+=len(("\n".join(old_lines)+"\n").encode())
binary=w/"relationship";dictionary=w/"FROZEN-MERGES.bin";prior=w/"RELATIONSHIPS.bin";alphabet=w/"alphabet-1024.json"
best=prev_cost;winner="PREVIOUS";rows=[]
for neural in (0,):
    t=time.monotonic_ns();label="frozen-relationship";arg=str(prior);arc=w/"candidate.arc";rd,wr=os.pipe()
    with (w/"source.log").open("w") as sl,(w/"encode.log").open("w") as el,arc.open("wb") as af:
        p=subprocess.Popen(["work/asolaria_codex","unpack","work/key.raw","2",str(root/"rooms.bin"),"/dev/fd/"+str(wr)],pass_fds=(wr,),stdout=sl);os.close(wr)
        with os.fdopen(rd,"rb") as stream:
            q=subprocess.run([str(binary),"encode",str(dictionary),arg],stdin=stream,stdout=af,stderr=el)
        assert q.returncode==0 and p.wait()==0
    src=fields((w/"source.log").read_text());enc=fields((w/"encode.log").read_text())
    assert src["body_sha256"]==old["raw_sha256"] and int(src["body_bytes"])==int(enc["raw_bytes"])==500000000
    assert arc.stat().st_size==int(enc["archive_bytes"]) and enc["dict_sha256"]==digest(dictionary)
    h=hashlib.sha256();size=0
    with arc.open("rb") as af,(w/"decode.log").open("w") as dl:
        p=subprocess.Popen([str(binary),"decode",str(dictionary),arg],stdin=af,stdout=subprocess.PIPE,stderr=dl)
        while b:=p.stdout.read(4*1024*1024):h.update(b);size+=len(b)
        assert p.wait()==0
    dec=fields((w/"decode.log").read_text())
    assert size==500000000 and h.hexdigest()==old["raw_sha256"]
    assert all(enc[k]==dec[k] for k in ("neural","raw_bytes","frames","archive_bytes","symbols","state_sha256","dict_sha256","updates_stored"))
    assert int(enc["symbols"])<=size and enc["updates_stored"]=="0"
    assert enc["decoder_seed_bytes"]==dec["decoder_seed_bytes"]=="0"
    assert enc["bank_sha256"]==dec["bank_sha256"]==digest(prior)
    assert enc["initial_state_sha256"]==dec["initial_state_sha256"]==fields((w/"RELATIONSHIPS.bin.hbp").read_text())["initial_state_sha256"]
    cold=fields(old_lines[0]);assert cold["dictionary_sha256"]==enc["dict_sha256"] and cold["raw_sha256"]==h.hexdigest()
    cold_cost=int(cold["archive_bytes"])+int(cold["decoder_dictionary_prior_charge"])
    charge=binary.stat().st_size+dictionary.stat().st_size+alphabet.stat().st_size+prior.stat().st_size
    row=f"REL_RESULT|part={part}|arm={label}|raw_bytes={size}|raw_sha256={h.hexdigest()}|symbols={enc['symbols']}|archive_bytes={arc.stat().st_size}|decoder_dictionary_prior_charge={charge}|state_sha256={enc['state_sha256']}|dictionary_sha256={enc['dict_sha256']}|archive_sha256={digest(arc)}|bank_sha256={enc['bank_sha256']}|bank_bytes={prior.stat().st_size}|initial_state_sha256={enc['initial_state_sha256']}|cold_archive_bytes={cold['archive_bytes']}|cold_cost={cold_cost}|decoder_seed_bytes=0|updates_stored=0|reverse=EXACT|elapsed_ns={time.monotonic_ns()-t}"
    rows.append(row);print(row,flush=True)
    cost=arc.stat().st_size+charge
    if cost+8192<best:
        best=cost;winner=label;shutil.move(arc,out/"selected.arc")
    else:arc.unlink()
if winner!="PREVIOUS":
    for f in (binary,dictionary,alphabet):shutil.copyfile(f,out/f.name)
    shutil.copyfile(prior,out/prior.name)
line=f"REL_SELECT|part={part}|baseline_bytes={before}|previous_selected_bytes={prev_cost}|selected_cost_before_receipt={best}|winner={winner}|raw_sha256={old['raw_sha256']}"
(out/"RESULT.hbp").write_text("\n".join(rows+[line])+"\n");print(line,flush=True)
