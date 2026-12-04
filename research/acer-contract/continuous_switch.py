#!/usr/bin/env python3
"""Matched native continuous-state and reset controls on PR65's exact inputs."""
import json,pathlib,struct,subprocess,time,tarfile,tempfile
from hashlib import sha256
W=pathlib.Path("work")
HERE=pathlib.Path(__file__).resolve().parent
ARMS=("reset_dynamic","continuous_dynamic","continuous_static","continuous_union")
def digest(b):return sha256(b).hexdigest()
def fields(line):return dict(x.split("=",1) for x in line.strip().split("|")[1:])
def build():
    s=(W/"ix.rs").read_text()
    marker="fn ix_run(enc:bool,"
    assert s.count(marker)==1
    prefix,tail=s.split(marker,1)
    needle='  "train" if a.len()==6=>'
    assert tail.count(needle)==1
    tail=tail.replace(needle,'''  "stream-encode" if a.len()>=6=>{
    let reset=match a[3].as_str(){"reset"=>true,"continuous"=>false,_=>return Err(bad())};
    let lib=SwitchLibrary::load(&dict,&a[5..])?;switch_run(true,dict,lib,Some(reset),Some(&a[4]))
  },
  "stream-decode" if a.len()>=4=>{let lib=SwitchLibrary::load(&dict,&a[3..])?;switch_run(false,dict,lib,None,None)},
'''+needle,1)
    (W/"ix-continuous.rs").write_text(prefix+(HERE/"ix_continuous.rs").read_text()+"\n"+marker+tail)
def freeze():
    from dynamic_routed_freeze import inputs,BLOCK,LOCAL_PROBE
    from routed_freeze import PINS,ORDER,PROBE,route,tarwrite
    paths=[W/PINS[n][0] for n in ORDER]
    for n,p in zip(ORDER,paths):assert digest(p.read_bytes())==PINS[n][1]
    rows=inputs();raw=b"".join(b for _,b in rows)
    assert len(raw)==12000000 and digest(raw)=="8f804bbb323bfaeddf63aec571350fc44466feb03b72265b5366f1629c4dddec"
    dynamic=[];static=[];union=[];decisions=[]
    for name,b in rows:
        coarse,_,_=route(b[:PROBE],paths)
        for off in range(0,len(b),BLOCK):
            k,scores,ns=route(b[off:off+LOCAL_PROBE],paths)
            for plan,idx in ((dynamic,k),(static,coarse),(union,ORDER.index("union"))):
                plan.extend([(LOCAL_PROBE,0),(BLOCK-LOCAL_PROBE,idx)])
            decisions.append({"batch":name,"offset":off,"bank":ORDER[k],"scores":scores,"route_ns":ns})
    assert len(dynamic)==96 and len(decisions)==48
    shared={"ix":(W/"ix-continuous").read_bytes(),"glyph.bin":(W/"FROZEN-MERGES.bin").read_bytes()}
    shared.update({f"bank-{i:02}.bin":p.read_bytes() for i,p in enumerate(paths)})
    result={}
    for arm in ARMS:
        plan=static if arm=="continuous_static" else union if arm=="continuous_union" else dynamic
        mode="reset" if arm=="reset_dynamic" else "continuous"
        schedule=b"".join(struct.pack("<IB",n,k) for n,k in plan)
        p=W/"continuous-schedule.bin";p.write_bytes(schedule)
        args=[str(W/"ix-continuous"),"stream-encode",str(W/"FROZEN-MERGES.bin"),mode,str(p),*map(str,paths)]
        t=time.monotonic_ns();e=subprocess.run(args,input=raw,capture_output=True,check=True,timeout=300)
        elapsed=time.monotonic_ns()-t
        f=fields(e.stderr.decode())
        assert int(f["raw_bytes"])==len(raw) and f["raw_sha256"]==digest(raw)
        assert int(f["initializations"])==(96 if mode=="reset" else 1)
        assert int(f["segments"])==96 and int(f["archive_bytes"])==len(e.stdout)
        files=dict(shared);files["stream.bin"]=e.stdout
        path=W/f"CONT-{arm}.tar";tarwrite(path,files)
        result[arm]={"archive_bytes":len(e.stdout),"archive_sha256":digest(e.stdout),
          "package_bytes":path.stat().st_size,"package_sha256":digest(path.read_bytes()),
          "encode_ns":elapsed,"encoder_receipt":f,"schedule_sha256":digest(schedule)}
    assert result["reset_dynamic"]["schedule_sha256"]==result["continuous_dynamic"]["schedule_sha256"]
    r={"scope":"CONTINUOUS_NATIVE_SWITCH_MATCHED_RESET_CONTROL","raw_bytes":len(raw),
       "raw_sha256":digest(raw),"arms":result,"bank_count":len(paths),
       "shared_members":{k:digest(v) for k,v in shared.items()},"decoder_bytes":len(shared["ix"]),
       "decision_count":len(decisions),"decisions":decisions,"same_pr65_inputs":True,
       "global_identity":"CANONICAL_EXPANDED_BYTES","range_frame_restarts_retained":True}
    (W/"CONT-BUILD.json").write_text(json.dumps(r,sort_keys=True)+"\n")
    print("CONT_BUILD|"+json.dumps(r,sort_keys=True),flush=True)
def accept():
    root=pathlib.Path("incoming");r=json.loads((root/"CONT-BUILD.json").read_text())
    assert set(r["arms"])==set(ARMS) and r["raw_bytes"]==12000000
    results={};rejects=[]
    with tempfile.TemporaryDirectory() as temp:
        dest=pathlib.Path(temp)
        for arm in ARMS:
            meta=r["arms"][arm];p=root/f"CONT-{arm}.tar"
            assert p.stat().st_size==meta["package_bytes"] and digest(p.read_bytes())==meta["package_sha256"]
            with tarfile.open(p,"r:") as t:
                ms=t.getmembers();names=set(r["shared_members"])|{"stream.bin"}
                assert len(ms)==len(names) and {m.name for m in ms}==names
                assert all(m.isfile() and 0<m.size<=16_000_000 for m in ms)
                items={m.name:t.extractfile(m).read() for m in ms}
            for name,h in r["shared_members"].items():
                assert digest(items[name])==h
                (dest/name).write_bytes(items[name])
            exe=dest/"ix";exe.chmod(0o700)
            paths=[str(dest/f"bank-{i:02}.bin") for i in range(r["bank_count"])]
            args=[str(exe),"stream-decode",str(dest/"glyph.bin"),*paths]
            arc=items["stream.bin"];assert digest(arc)==meta["archive_sha256"]
            t=time.monotonic_ns();d=subprocess.run(args,input=arc,capture_output=True,check=True,timeout=300)
            ns=time.monotonic_ns()-t
            f=fields(d.stderr.decode());expected=dict(meta["encoder_receipt"]);expected["phase"]="decode"
            assert f==expected and len(d.stdout)==r["raw_bytes"] and digest(d.stdout)==r["raw_sha256"]
            results[arm]={"archive_bytes":len(arc),"package_bytes":meta["package_bytes"],
              "decode_ns":ns,"receipt":f}
            if arm=="continuous_dynamic":
                def reject(name,cmd,data):
                    z=subprocess.run(cmd,input=data,capture_output=True,timeout=300)
                    assert z.returncode!=0 and z.stdout==b"";rejects.append(name)
                for name,off in (("bad_magic",0),("bad_library_binding",17),("bad_raw_digest",49),("bad_frame_digest",94)):
                    b=bytearray(arc);b[off]^=1;reject(name,args,bytes(b))
                b=bytearray(arc);b[85]=255;reject("invalid_route",args,bytes(b))
                reject("wrong_bank_order",args[:3]+paths[::-1],arc)
                reject("truncated_archive",args,arc[:-1])
                reject("trailing_bytes",args,arc+b"X")
    assert len(rejects)==8
    gain=lambda a,b:results[a]["archive_bytes"]-results[b]["archive_bytes"]
    out={"status":"PASS","scope":"INDEPENDENT_CONTINUOUS_NATIVE_SWITCH_PLAYBACK",
      "arms":results,"raw_bytes_per_arm":r["raw_bytes"],"raw_sha256":r["raw_sha256"],
      "exact_stream_replays":4,"exact_segments":384,"negative_controls":rejects,
      "continuous_vs_reset_archive_gain":gain("reset_dynamic","continuous_dynamic"),
      "dynamic_vs_static_archive_gain":gain("continuous_static","continuous_dynamic"),
      "dynamic_vs_union_archive_gain":gain("continuous_union","continuous_dynamic"),
      "decoder_bytes":r["decoder_bytes"],"original_codec_unchanged":True,"promotion":"NONE_AUTOMATIC"}
    pathlib.Path("CONT-ACCEPT.json").write_text(json.dumps(out,sort_keys=True)+"\n")
    print("CONT_ACCEPT|"+json.dumps(out,sort_keys=True),flush=True)
if __name__=="__main__":
    import sys
    {"build":build,"freeze":freeze,"accept":accept}[sys.argv[1]]()
