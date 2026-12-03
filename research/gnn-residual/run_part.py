#!/usr/bin/env python3
"""Read verified source rooms, test trained L4 ranking, verify the entire inverse.
No raw Wiki10 stored; no model needed during replay; no new source fetch.
"""
import hashlib,os,pathlib,subprocess,sys,time,shutil
part=sys.argv[1];root=pathlib.Path("input");out=pathlib.Path("derived");out.mkdir(exist_ok=True)
archive=out/"gnn-archive.bin";codec="work/asolaria_codex";gnn="work/gnn";key="work/key.raw"
def fields(s):return dict(x.split("=",1) for x in s.strip().split("|")[1:] if "=" in x)
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def main():
    t=time.monotonic_ns();old=fields((root/"RESULT.hbp").read_text())
    assert digest(root/"rooms.bin")==old["rooms_sha256"] and digest(root/"stubs.bin")==old["stubs_sha256"]
    n=0
    with (root/"rooms.bin").open("rb") as f,(root/"stubs.bin").open("rb") as s:
        while b:=f.read(3200):
            assert len(b)==3200 and s.read(8)==hashlib.sha256(b).digest()[:8];n+=1
        assert not s.read(1)
    assert n==int(old["rooms"])
    rd,wr=os.pipe()
    with open("work/source.log","w") as log,open("work/encode.log","w") as enc_log,archive.open("wb") as af:
        p=subprocess.Popen([codec,"unpack",key,str(2),str(root/"rooms.bin"),"/dev/fd/"+str(wr)],pass_fds=(wr,),stdout=log)
        os.close(wr)
        with os.fdopen(rd,"rb") as stream:
            q=subprocess.run([gnn,"encode",key,"work/weights/gslgnn_w9_3_seq47.pt.q16","work/weights/gslgnn_w9_3_seq47_v2.pt.q16"],stdin=stream,stdout=af,stderr=enc_log)
        assert q.returncode==0 and p.wait()==0
    src=fields(pathlib.Path("work/source.log").read_text());enc=fields(pathlib.Path("work/encode.log").read_text())
    assert src["body_sha256"]==old["raw_sha256"] and int(src["body_bytes"])==int(enc["raw_bytes"])==500_000_000
    assert archive.stat().st_size==int(enc["gate_bytes"])
    h=hashlib.sha256();size=0
    with archive.open("rb") as af,open("work/decode.log","w") as dl:
        p=subprocess.Popen([gnn,"decode",key],stdin=af,stdout=subprocess.PIPE,stderr=dl)
        while b:=p.stdout.read(4*1024*1024):h.update(b);size+=len(b)
        assert p.wait()==0
    dec=fields(pathlib.Path("work/decode.log").read_text());assert size==500_000_000 and h.hexdigest()==old["raw_sha256"] and dec["sha_and_quant"]=="PASS"
    before=(root/"rooms.bin").stat().st_size+(root/"stubs.bin").stat().st_size
    # Conservative: charge original weights, converted weights and new executable
    # on EACH candidate even though only one shared bank would be required.
    files=[pathlib.Path(gnn),*pathlib.Path("work/weights").glob("*.q16"),*pathlib.Path("work/checkpoints").glob("*.pt")]
    charge=sum(x.stat().st_size for x in files)
    body=f"GNN_W10|part={part}|raw_bytes={size}|raw_sha256={h.hexdigest()}|baseline_bytes={before}|archive_sha256={digest(archive)}|new_bank_charge={charge}|reverse=EXACT|elapsed_ns={time.monotonic_ns()-t}|"+"|".join(f"{k}={v}" for k,v in enc.items() if k!="raw_bytes")
    admit=archive.stat().st_size+charge+len((body+"|admission=ACCEPT\n").encode())<before
    line=body+"|admission="+("ACCEPT" if admit else "HOLD")
    (out/"RESULT.hbp").write_text(line+"\n")
    if not admit:archive.unlink()
    print(pathlib.Path("work/encode.log").read_text(),flush=True)
    print(pathlib.Path("work/decode.log").read_text(),flush=True)
    print(line,flush=True)
if __name__=="__main__":main()
