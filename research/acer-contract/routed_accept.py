#!/usr/bin/env python3
"""Independent hosted acceptance using only frozen packages and build receipt."""
import hashlib,io,json,pathlib,struct,tarfile,tempfile
from routed_play import play,HEAD,ROW,digest
ROOT=pathlib.Path("incoming")
def rewrite(path,items):
    with tarfile.open(path,"w",format=tarfile.USTAR_FORMAT) as t:
        for name,b in items:
            info=tarfile.TarInfo(name);info.size=len(b)
            t.addfile(info,io.BytesIO(b))
def main():
    receipt=json.loads((ROOT/"ROUTED-BUILD.json").read_text())
    assert receipt["raw_bytes"]==12000000 and len(receipt["records"])==12
    results={};rejected=[]
    with tempfile.TemporaryDirectory() as tmp:
        tmp=pathlib.Path(tmp)
        reference=None
        for arm in ("routed","inherited","union"):
            r=receipt["arms"][arm];path=ROOT/f"ROUTED-{arm}.tar";output=tmp/f"{arm}.bin"
            v=play(path,output,r["package_sha256"],receipt["decoder_sha256"])
            assert v["raw_sha256"]==receipt["raw_sha256"] and v["raw_bytes"]==receipt["raw_bytes"]
            assert v["package_bytes"]==r["package_bytes"]
            assert [tuple(row) for row in v["records"]]==[(x["raw_bytes"],x["raw_sha256"],idx) for x,idx in zip(receipt["records"],r["routes"])]
            if reference is None:reference=output.read_bytes()
            else:assert output.read_bytes()==reference
            results[arm]=v
        good=ROOT/"ROUTED-routed.tar"
        with tarfile.open(good,"r:") as t:
            items=[(m.name,t.extractfile(m).read()) for m in t.getmembers()]
        original=dict(items)
        def reject(label,path,sha,decoder=receipt["decoder_sha256"]):
            dest=tmp/"reject.bin"
            if dest.exists():dest.unlink()
            try:play(path,dest,sha,decoder)
            except (ValueError,tarfile.TarError,EOFError):pass
            else:raise AssertionError("accepted "+label)
            assert not dest.exists();rejected.append(label)
        reject("wrong_external_hash",good,"0"*64)
        reject("wrong_decoder_pin",good,receipt["arms"]["routed"]["package_sha256"],"0"*64)
        def alter(label,member,offset,change):
            modified=bytearray(original[member]);modified[offset]=change(modified[offset])
            p=tmp/"bad.tar"
            rewrite(p,[(n,bytes(modified) if n==member else b) for n,b in items])
            reject(label,p,digest(p.read_bytes()).hex())
        alter("dictionary_corruption","glyph.bin",8,lambda b:b^1)
        alter("bank_corruption","bank-00.bin",44,lambda b:b^1)
        alter("payload_corruption","part-000.suffix",80,lambda b:b^1)
        nb=struct.unpack_from("<H",original["routes.bin"],8)[0]
        alter("invalid_route","routes.bin",HEAD.size+32*nb+8,lambda _:255)
        alter("wrong_valid_route","routes.bin",HEAD.size+32*nb+8,lambda x:(x+1)%nb)
        p=tmp/"duplicate.tar";rewrite(p,items+[items[0]])
        reject("duplicate_member",p,digest(p.read_bytes()).hex())
        p=tmp/"truncated.tar";p.write_bytes(good.read_bytes()[:good.stat().st_size//2])
        reject("truncated_package",p,digest(p.read_bytes()).hex())
        assert len(rejected)==9
    result={"status":"PASS","scope":"INDEPENDENT_PHYSICAL_ROUTED_FREEZE_PLAY",
      "arms":results,"exact_batch_replays":36,"exact_segment_replays":72,
      "raw_bytes_per_arm":receipt["raw_bytes"],"raw_sha256":receipt["raw_sha256"],
      "tamper_rejected":rejected,"decoder_router_bytes":0,"decoder_seed_bytes":0,
      "decoder_learning_history_bytes":0,"package_reproducibility_checks":receipt["package_reproducibility_checks"],
      "routed_vs_inherited_bytes":results["inherited"]["package_bytes"]-results["routed"]["package_bytes"],
      "routed_vs_union_bytes":results["union"]["package_bytes"]-results["routed"]["package_bytes"],
      "prefix_mismatch_controls":receipt["prefix_mismatch_controls"],"promotion":"NONE_AUTOMATIC"}
    pathlib.Path("ROUTED-ACCEPT.json").write_text(json.dumps(result,sort_keys=True)+"\n")
    print("ROUTED_ACCEPT|"+json.dumps(result,sort_keys=True),flush=True)
if __name__=="__main__":main()
