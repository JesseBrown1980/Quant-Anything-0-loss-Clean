#!/usr/bin/env python3
"""Full Wiki10 joined gate. Only verified Floor 1 is read; no Wiki10 fetch.
Original Rust room codec is the outer carrier. New integration is charged in full.
"""
import os,sys,subprocess,hashlib,pathlib,time,shutil
part=sys.argv[1]
root=pathlib.Path("input")/part
out=pathlib.Path("derived");out.mkdir(exist_ok=True)
codec="work/asolaria_codex";joined="work/joined";key="work/key.raw"
old=root/"rooms.bin";oldstub=root/"stubs.bin"
new=out/"rooms.bin";newstub=out/"stubs.bin"
def fields(s):return dict(x.split("=",1) for x in s.strip().split("|")[1:] if "=" in x)
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def verify_rooms(r,s):
    h=hashlib.sha256();j=hashlib.sha256();n=0
    with r.open("rb") as a,s.open("rb") as b:
        while x:=a.read(3200):
            assert len(x)==3200
            y=b.read(8);assert y==hashlib.sha256(x).digest()[:8]
            h.update(x);j.update(y);n+=1
        assert not b.read(1)
    return h.hexdigest(),j.hexdigest(),n
def unpack_pipe(path,log):
    rd,wr=os.pipe()
    p=subprocess.Popen([codec,"unpack",key,"2",str(path),"/dev/fd/"+str(wr)],pass_fds=(wr,),stdout=log)
    os.close(wr)
    return p,os.fdopen(rd,"rb")
def main():
    t=time.monotonic_ns()
    orig=fields((root/"RESULT.hbp").read_text())
    a,b,n=verify_rooms(old,oldstub)
    assert a==orig["rooms_sha256"] and b==orig["stubs_sha256"] and n==int(orig["rooms"])
    with open("work/orig.log","w") as log,open("work/encode.log","w") as elog:
        p,stream=unpack_pipe(old,log)
        e=subprocess.Popen([joined,"encode"],stdin=stream,stdout=subprocess.PIPE,stderr=elog)
        stream.close()
        q=subprocess.Popen([codec,"pack",key,"2","/dev/stdin",str(new),str(newstub)],stdin=e.stdout,stdout=subprocess.PIPE)
        e.stdout.close()
        qlog=q.communicate()[0].decode()
        assert q.returncode==0 and e.wait()==0 and p.wait()==0,qlog
    original=fields(pathlib.Path("work/orig.log").read_text())
    enc=fields(pathlib.Path("work/encode.log").read_text())
    pk=fields(qlog)
    assert original["body_sha256"]==orig["raw_sha256"]
    assert int(original["body_bytes"])==int(enc["source_bytes"])==500_000_000
    assert int(pk["body_bytes_taken"])==int(enc["framed_bytes"])
    assert int(enc["crt_candidates_verified"])==int(enc["frames"])
    c,d,m=verify_rooms(new,newstub);assert m==int(pk["rooms"])
    with open("work/replay.log","w") as log,open("work/decode.log","w") as dl:
        p,stream=unpack_pipe(new,log)
        q=subprocess.Popen([joined,"decode"],stdin=stream,stdout=subprocess.PIPE,stderr=dl)
        stream.close();h=hashlib.sha256();total=0
        while x:=q.stdout.read(4*1024*1024):
            h.update(x);total+=len(x)
        assert q.wait()==0 and p.wait()==0
    de=fields(pathlib.Path("work/decode.log").read_text())
    assert total==500_000_000 and h.hexdigest()==orig["raw_sha256"] and de["sha_and_quant_reprojection"]=="PASS"
    before=old.stat().st_size+oldstub.stat().st_size
    after=new.stat().st_size+newstub.stat().st_size
    # Shared bank is already charged in Floor 1. Charge new compiled executable and
    # full integration/source bundle conservatively in each candidate decision.
    bank=pathlib.Path("research/joined-quant")
    decoder_bytes=pathlib.Path(joined).stat().st_size+sum(x.stat().st_size for x in bank.iterdir() if x.is_file())
    receipt=f"JOINED_W10|part={part}|raw_bytes={total}|raw_sha256={h.hexdigest()}|baseline_bytes={before}|candidate_bytes={after}|new_decoder_charge={decoder_bytes}|new_rooms_sha256={c}|new_stubs_sha256={d}|frames={enc['frames']}|context_selected={enc['context_selected']}|omega_nonidentity={enc['omega_nonidentity']}|crt_selected={enc['crt_selected']}|crt_candidates_verified={enc['crt_candidates_verified']}|framed_bytes={enc['framed_bytes']}|reverse=EXACT|observations=8|gnn=NOT_RUN|elapsed_ns={time.monotonic_ns()-t}"
    # Include actual receipt bytes in conservative admission; no threshold tuning.
    admit=after+decoder_bytes+len((receipt+"|admission=ACCEPT\n").encode())<before
    receipt+="|admission="+("ACCEPT" if admit else "HOLD")
    (out/"RESULT.hbp").write_text(receipt+"\n")
    if not admit:
        new.unlink();newstub.unlink()
    else:
        shutil.copyfile(joined,out/"joined-linux-x86_64")
        for x in bank.iterdir():
            if x.is_file():shutil.copyfile(x,out/x.name)
    print(pathlib.Path("work/encode.log").read_text(),flush=True)
    print(pathlib.Path("work/decode.log").read_text(),flush=True)
    print(receipt,flush=True)
if __name__=="__main__":main()
