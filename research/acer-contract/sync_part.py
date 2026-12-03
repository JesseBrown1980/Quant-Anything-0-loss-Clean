#!/usr/bin/env python3
import hashlib,os,pathlib,subprocess,sys,time,shutil
part=sys.argv[1];root=pathlib.Path("input");work=pathlib.Path("work");out=pathlib.Path("derived");out.mkdir(exist_ok=True)
def fields(s):return dict(x.split("=",1) for x in s.strip().split("|")[1:] if "=" in x)
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
old=fields((root/"RESULT.hbp").read_text());assert digest(root/"rooms.bin")==old["rooms_sha256"] and digest(root/"stubs.bin")==old["stubs_sha256"]
before=sum((root/f).stat().st_size for f in ("rooms.bin","stubs.bin"))
binary=work/"sync";prior=work/"NEURAL-PRIOR.bin";bankbytes=prior.stat().st_size
best=before;winner="BASELINE";rows=[]
for bits in (8,10):
    for neural in (0,1):
        t=time.monotonic_ns();label=f"b{bits}-n{neural}";p_arg=str(prior) if neural else "cold"
        arc=work/"candidate.arc";rd,wr=os.pipe()
        with (work/"source.log").open("w") as sl,(work/"encode.log").open("w") as el,arc.open("wb") as af:
            p=subprocess.Popen(["work/asolaria_codex","unpack","work/key.raw","2",str(root/"rooms.bin"),"/dev/fd/"+str(wr)],pass_fds=(wr,),stdout=sl)
            os.close(wr)
            with os.fdopen(rd,"rb") as stream:
                q=subprocess.run([str(binary),"encode",str(bits),p_arg],stdin=stream,stdout=af,stderr=el)
            assert q.returncode==0 and p.wait()==0
        src=fields((work/"source.log").read_text());enc=fields((work/"encode.log").read_text())
        assert src["body_sha256"]==old["raw_sha256"] and int(src["body_bytes"])==int(enc["raw_bytes"])==500000000
        assert arc.stat().st_size==int(enc["archive_bytes"])
        h=hashlib.sha256();size=0
        # Decoder has no source input and receives no learned state or GNN weights.
        with arc.open("rb") as af,(work/"decode.log").open("w") as dl:
            p=subprocess.Popen([str(binary),"decode",str(bits),p_arg],stdin=af,stdout=subprocess.PIPE,stderr=dl)
            while b:=p.stdout.read(4*1024*1024):h.update(b);size+=len(b)
            assert p.wait()==0
        dec=fields((work/"decode.log").read_text())
        assert size==500000000 and h.hexdigest()==old["raw_sha256"]
        assert all(enc[k]==dec[k] for k in ("bits","neural","raw_bytes","frames","archive_bytes","symbols","state_sha256","updates_stored"))
        expected=size if bits==8 else size*4//5
        assert int(enc["symbols"])==expected and enc["updates_stored"]=="0"
        # Per-part conservative full decoder+prior charge (not amortized).
        charge=binary.stat().st_size+(bankbytes if neural else 0)
        encoder_bank=sum(f.stat().st_size for f in (work/"weights").glob("*.q16")) if neural else 0
        row=f"SYNC_RESULT|part={part}|arm={label}|raw_bytes={size}|raw_sha256={h.hexdigest()}|archive_bytes={arc.stat().st_size}|decoder_prior_charge={charge}|encoder_weight_bytes={encoder_bank}|state_sha256={enc['state_sha256']}|archive_sha256={digest(arc)}|updates_stored=0|reverse=EXACT|elapsed_ns={time.monotonic_ns()-t}"
        rows.append(row);print(row,flush=True)
        cost=arc.stat().st_size+charge
        # Keep best candidate only, with ample fixed reserve for the full receipt.
        if cost+8192<best:
            best=cost;winner=label;shutil.move(arc,out/"selected.arc")
        else:arc.unlink()
if winner!="BASELINE":
    shutil.copyfile(binary,out/"sync-linux-x86_64")
    if winner.endswith("n1"):shutil.copyfile(prior,out/"NEURAL-PRIOR.bin")
line=f"SYNC_SELECT|part={part}|baseline_bytes={before}|selected_cost_before_receipt={best}|winner={winner}|raw_sha256={old['raw_sha256']}"
(out/"RESULT.hbp").write_text("\n".join(rows+[line])+"\n");print(line,flush=True)
