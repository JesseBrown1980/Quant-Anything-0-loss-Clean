#!/usr/bin/env python3
"""Quant the actual joint test runtime and both paid data archives.
Use unchanged Rust room codec. No source data or source code during PLAY.
Python orchestrates file I/O and exact integer cost accounting."""
import hashlib, pathlib, subprocess, sys, json, shutil
P=pathlib.Path
ROOM=3200
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def check(rooms,stubs):
    n=0
    with rooms.open("rb") as f,stubs.open("rb") as g:
        while b:=f.read(ROOM):
            assert len(b)==ROOM and g.read(8)==hashlib.sha256(b).digest()[:8];n+=1
        assert not g.read(1)
    assert n>0
    return n
def quant(source,name):
    d=P("root")/name;d.mkdir()
    work=P("work")/name;work.mkdir()
    exe=str(P("root/quant").resolve());key=str(P("root/key.raw").resolve())
    cur=source;origin={"raw_bytes":source.stat().st_size,"raw_sha256":digest(source)}
    rows=[]
    for floor in (1,2):
        r=work/f"f{floor}.rooms";s=work/f"f{floor}.stubs";back=work/"back"
        subprocess.run([exe,"pack",key,"2",str(cur),str(r),str(s)],check=True)
        n=check(r,s)
        subprocess.run([exe,"unpack",key,"2",str(r),str(back)],check=True)
        assert back.stat().st_size==cur.stat().st_size and digest(back)==digest(cur)
        back.unlink()
        row={"floor":floor,"rooms":n,"room_bytes":ROOM,"wire_bytes":r.stat().st_size+s.stat().st_size,
             "input_sha256":digest(cur),"room_sha256":digest(r),"stub_sha256":digest(s)}
        rows.append(row)
        print("QUANT_FLOOR|stream="+name+"|"+"|".join(f"{k}={v}" for k,v in row.items()),flush=True)
        cur=r
    winner=min(rows,key=lambda x:(x["wire_bytes"],x["floor"]))
    f=winner["floor"]
    for suffix in ("rooms","stubs"):shutil.move(work/f"f{f}.{suffix}",d/suffix)
    m={**origin,"selected_floor":f,"floors":rows}
    (d/"manifest.json").write_text(json.dumps(m,sort_keys=True)+"\n")
    shutil.rmtree(work)
    print(f"QUANT_SELECTED|stream={name}|floor={f}|seeds={winner['rooms']}|room_bytes={ROOM}|wire_bytes={winner['wire_bytes']}|manifest_bytes={(d/'manifest.json').stat().st_size}",flush=True)
def replay(name):
    d=P("root")/name;m=json.loads((d/"manifest.json").read_text());f=m["selected_floor"];rows=m["floors"]
    assert f in (1,2);r=rows[f-1]
    assert digest(d/"rooms")==r["room_sha256"] and digest(d/"stubs")==r["stub_sha256"] and check(d/"rooms",d/"stubs")==r["rooms"]
    exe=str(P("root/quant").resolve());key=str(P("root/key.raw").resolve())
    cur=d/"rooms"
    for i in range(f,0,-1):
        out=P(f"{name}.floor{i-1}")
        subprocess.run([exe,"unpack",key,"2",str(cur),str(out)],check=True)
        assert digest(out)==rows[i-1]["input_sha256"]
        if i>1:assert out.stat().st_size==rows[i-2]["rooms"]*ROOM
        if cur!=d/"rooms":cur.unlink()
        cur=out
    assert cur.stat().st_size==m["raw_bytes"] and digest(cur)==m["raw_sha256"]
    cur.rename(P(name+".tar"))
if __name__=="__main__":
    if sys.argv[1]=="freeze":
        for n in ["system","payload"]:quant(P(n+".tar"),n)
        paid=sum(p.stat().st_size for p in P("root").rglob("*") if p.is_file())
        raw=sum(P(n+".tar").stat().st_size for n in ["system","payload"])
        print(f"QUANT_ROOT|input_bytes={raw}|paid_bytes_before_outer_manifest={paid}|bootstrap_bytes={P('root/quant').stat().st_size+P('root/key.raw').stat().st_size}|single_seed_claim=0",flush=True)
    elif sys.argv[1]=="play":
        for n in ["system","payload"]:replay(n)
    else:raise SystemExit("mode")
