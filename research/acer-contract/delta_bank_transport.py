#!/usr/bin/env python3
"""Exact delta-bank transport: same ordered libraries and IXAPP001 archive,
with all physical decoder/package bytes charged. Package-only replay."""
import hashlib,json,pathlib,struct,subprocess,sys,tarfile,tempfile
import persistent_addresses as pa
import recursive_continuous as rc
from transfer_learning import W,N,sha,digest,require,tarwrite
MAGIC=b"IXBNPK01"
NAMES=pa.NAMES
RAW="b18788c863c6c745a7bd34ece5d15b82d82cc59c244dc9a4cb6a09332789d50a"
STATE="64ba8a75532ddc470e3a895a8cc1e8465c829753106294cc113aba09281d35ed"
def dump(p,v):p.write_text(json.dumps(v,sort_keys=True)+"\n")
def build():
    pa.build()
    s=(W/"ix-append.rs").read_text()
    old=" fn load(dict:&GlyphDict,path:&str)->io::Result<Self>{\n  let b=std::fs::read(path)?;"
    require(s.count(old)==1)
    s=s.replace(old," fn load(dict:&GlyphDict,path:&str)->io::Result<Self>{Self::load_bytes(dict,&std::fs::read(path)?)}\n fn load_bytes(dict:&GlyphDict,b:&[u8])->io::Result<Self>{",1)
    marker="fn ix_run(enc:bool,"
    require(s.count(marker)==1)
    s=s.replace(marker,pathlib.Path(__file__).with_name("ix_bank_pack.rs").read_text()+"\n"+marker,1)
    marker='  "append-encode" if a.len()>=7=>'
    require(s.count(marker)==1)
    s=s.replace(marker,'''  "pack-banks" if a.len()>=4=>pack_cli(&dict,&a[3..]),
  "unpack-banks" if a.len()==5=>unpack_cli(&dict,&a[3],&a[4]),
'''+marker,1)
    (W/"ix-bank-pack.rs").write_text(s)
def layers(g,b):
    rc.parse(g,b)
    d=struct.unpack_from("<H",b,40)[0];pos=42+2*d;rows=[]
    for i in range(d):
        n=struct.unpack_from("<H",b,42+2*i)[0]
        rows.append(struct.pack("<H",n)+b[pos:pos+4*n]);pos+=4*n
    require(pos==len(b));return rows
def bank(g,rows):
    b=b"ACERIX16"+digest(g)+struct.pack("<H",len(rows))+b"".join(v[:2] for v in rows)+b"".join(v[2:] for v in rows)
    rc.parse(g,b);return b
def reference(g,banks):
    out=bytearray(MAGIC+digest(g)+bytes([len(banks)]));prev=[];records=[]
    for b in banks:
        r=layers(g,b);best=(0,255,0)
        for i,a in enumerate(prev):
            n=0
            while n<min(len(a),len(r)) and a[n]==r[n]:n+=1
            size=sum(map(len,r[:n]))
            if size>best[0]:best=(size,i,n)
        _,p,n=best
        out.extend(bytes([p,n,len(r)-n]));out.extend(b"".join(r[n:]));prev.append(r)
        records.append({"parent":p,"prefix_layers":n,"suffix_layers":len(r)-n,"record_bytes":3+sum(map(len,r[n:]))})
    return bytes(out)+digest(out),records
def unpack_tar(path):
    with tarfile.open(path,"r:") as z:
        ms=z.getmembers();require(len(ms)<=16 and len({v.name for v in ms})==len(ms))
        require(all(v.isfile() and 0<v.size<=16*N for v in ms))
        return {v.name:z.extractfile(v).read() for v in ms}
def command(args,raw=b""):
    return subprocess.run(args,input=raw,capture_output=True,check=True,timeout=300)
def native_pack(root,exe,glyph,blobs):
    paths=[]
    for i,b in enumerate(blobs):
        p=root/f"input-{i:02}.bin";p.write_bytes(b);paths.append(str(p))
    z=command([str(exe),"pack-banks",str(glyph),*paths]);require(not z.stderr)
    return z.stdout
def native_unpack(root,exe,glyph,pack,name):
    p=root/(name+".pack");p.write_bytes(pack);dest=root/name
    z=command([str(exe),"unpack-banks",str(glyph),str(p),str(dest)])
    require(not z.stdout and not z.stderr)
    return [v.read_bytes() for v in sorted(dest.glob("bank-*.bin"))]
def prepare():
    p=pathlib.Path("accepted");r=json.loads((p/"BUILD.json").read_text())
    ref=r["arms"]["staged"];require(ref["archive_bytes"]==1620856 and ref["package_bytes"]==2119680)
    path=p/"staged.tar";require(sha(path.read_bytes())==ref["package_sha256"] and path.stat().st_size==ref["package_bytes"])
    old=unpack_tar(path);mb=old.pop("MANIFEST.json");m=json.loads(mb)
    require(sha(mb)==ref["manifest_sha256"] and set(old)==set(m["members"])=={"ix","glyph.bin","stream.bin",*NAMES})
    require(all(sha(v)==m["members"][k] for k,v in old.items()))
    require(m["receipt"]==ref["receipt"] and m["epochs"]==ref["epochs"] and m["receipt"]["raw_sha256"]==RAW and m["receipt"]["state_sha256"]==STATE)
    require(sha(old["stream.bin"])==ref["archive_sha256"] and sha(old["ix"])==r["decoder_sha256"])
    g=old["glyph.bin"];banks=[old[k] for k in NAMES];maps,churn=pa.reference(g,banks)
    require(maps==r["prefix_maps"] and churn==108)
    new=(W/"ix-bank-pack").read_bytes();out=pathlib.Path("packages");out.mkdir()
    with tempfile.TemporaryDirectory() as t:
        root=pathlib.Path(t);exe=root/"ix";exe.write_bytes(new);exe.chmod(0o700)
        glyph=root/"glyph.bin";glyph.write_bytes(g)
        pack,records=reference(g,banks);require(native_pack(root,exe,glyph,banks)==pack)
        require(native_unpack(root,exe,glyph,pack,"unpacked")==banks)
        # The authenticated MR catalog has six inherited singleton levels and
        # two learned singleton levels. Exercise exact one-level extensions.
        rows=layers(g,banks[7]);require(len(rows)==8 and all(len(v)==6 for v in rows))
        chain=[bank(g,rows[:i]) for i in (6,7,8)]
        chain_pack,chain_records=reference(g,chain)
        require(native_pack(root,exe,glyph,chain)==chain_pack and native_unpack(root,exe,glyph,chain_pack,"chain")==chain)
        require([v["record_bytes"] for v in chain_records[1:]]==[9,9])
        # Corruption, including structurally invalid data with fresh digest.
        def seal(b):return bytes(b)+digest(b)
        body=pack[:-32];bad={}
        for name,offset,value in (("magic",0,0),("dictionary",8,body[8]^1),("zero_count",40,0),("future_parent",41,0),("bad_prefix",42,1)):
            b=bytearray(body);b[offset]=value;bad[name]=seal(b)
        bad.update(checksum=pack[:-1]+bytes([pack[-1]^1]),truncated=pack[:-1],trailing=pack+b"X",extra_body=seal(body+b"X"))
        rejects=[]
        for name,b in bad.items():
            f=root/"bad.pack";f.write_bytes(b);dest=root/("bad-"+name)
            z=subprocess.run([str(exe),"unpack-banks",str(glyph),str(f),str(dest)],capture_output=True,timeout=60)
            require(z.returncode!=0 and not z.stdout and not dest.exists());rejects.append(name)
    common={"ix":new,"glyph.bin":g,"stream.bin":old["stream.bin"]}
    report={}
    for arm,extra in (("full",dict(zip(NAMES,banks))),("packed",{"banks.pack":pack})):
        items={**common,**extra}
        man={"arm":arm,"members":{k:sha(v) for k,v in items.items()},"receipt":m["receipt"],"epochs":m["epochs"]}
        items["MANIFEST.json"]=(json.dumps(man,sort_keys=True)+"\n").encode()
        path=out/f"{arm}.tar";tarwrite(path,items)
        report[arm]={"package_bytes":path.stat().st_size,"package_sha256":sha(path.read_bytes()),"manifest_sha256":sha(items["MANIFEST.json"]),
           "catalog_bytes":sum(map(len,extra.values())),"decoder_bytes":len(new),"archive_bytes":len(old["stream.bin"])}
    result={"arms":report,"source_package_bytes":ref["package_bytes"],"source_decoder_bytes":len(old["ix"]),
        "bank_hashes":[sha(b) for b in banks],"prefix_maps":maps,"receipt":m["receipt"],"epochs":m["epochs"],
        "native_python_pack_match":True,"native_exact_bank_reconstructions":13,"negative_controls":rejects,
        "chain_full_bytes":sum(map(len,chain)),"chain_packed_bytes":len(chain_pack),"chain_records":chain_records,"records":records,
        "decoder_sha256":sha(new),"pack_sha256":sha(pack),"scope":"EXACT_PREFIX_LAYER_TRANSPORT"}
    dump(out/"BUILD.json",result)
def play():
    p=pathlib.Path("packages");r=json.loads((p/"BUILD.json").read_text());require(set(r["arms"])=={"full","packed"})
    results={};first=None
    with tempfile.TemporaryDirectory() as t:
        root=pathlib.Path(t)
        for arm,m in r["arms"].items():
            f=p/f"{arm}.tar";require(sha(f.read_bytes())==m["package_sha256"] and f.stat().st_size==m["package_bytes"])
            items=unpack_tar(f);mb=items.pop("MANIFEST.json");man=json.loads(mb)
            require(sha(mb)==m["manifest_sha256"] and man["arm"]==arm and set(items)==set(man["members"]))
            require(all(sha(v)==man["members"][k] for k,v in items.items()) and sha(items["ix"])==r["decoder_sha256"])
            require(man["receipt"]==r["receipt"] and man["epochs"]==r["epochs"])
            exe=root/"ix";exe.write_bytes(items["ix"]);exe.chmod(0o700);glyph=root/"glyph.bin";glyph.write_bytes(items["glyph.bin"])
            if arm=="full":
                require(set(items)=={"ix","glyph.bin","stream.bin",*NAMES})
                banks=[items[k] for k in NAMES];dest=root/"full";dest.mkdir()
                for k,b in zip(NAMES,banks):(dest/k).write_bytes(b)
            else:
                require(set(items)=={"ix","glyph.bin","stream.bin","banks.pack"} and sha(items["banks.pack"])==r["pack_sha256"])
                banks=native_unpack(root,exe,glyph,items["banks.pack"],"packed");dest=root/"packed"
                require(reference(items["glyph.bin"],banks)[0]==items["banks.pack"])
            require([sha(v) for v in banks]==r["bank_hashes"])
            require(pa.reference(items["glyph.bin"],banks)[0]==r["prefix_maps"])
            paths=[str(dest/k) for k in NAMES];arc=items["stream.bin"]
            z=command([str(exe),"append-decode",str(glyph),"staged",*paths],arc)
            lines=z.stderr.splitlines();expected=dict(r["receipt"]);expected["phase"]="decode"
            require([rc.fields(v) for v in lines[:-1]]==r["epochs"] and rc.fields(lines[-1])==expected)
            require(len(z.stdout)==6*N and sha(z.stdout)==RAW)
            if first is None:first=(arc,z.stdout)
            else:require(first==(arc,z.stdout))
            results[arm]=True
    require(len(results)==2)
    r.update(status="PASS",isolated_stream_decodes=2,exact_segment_decodes=48,exact_reconstructed_ordered_banks=10,
      catalog_gain=r["arms"]["full"]["catalog_bytes"]-r["arms"]["packed"]["catalog_bytes"],
      matched_package_gain=r["arms"]["full"]["package_bytes"]-r["arms"]["packed"]["package_bytes"],
      net_gain_vs_original_package=r["source_package_bytes"]-r["arms"]["packed"]["package_bytes"],
      stable_ids=True,wire_format_unchanged=True,full_decoder_charged=True,production_promotion="NONE_AUTOMATIC")
    dump(pathlib.Path("PACK-ACCEPT.json"),r);print("BANK_PACK_ACCEPT|"+json.dumps(r,sort_keys=True),flush=True)
if __name__=="__main__":
    {"build":build,"prepare":prepare,"play":play}[sys.argv[1]]()
