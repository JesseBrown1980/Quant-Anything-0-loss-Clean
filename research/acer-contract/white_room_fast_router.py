#!/usr/bin/env python3
"""One shared tokenizer pass per frame, three frozen integer routing proxies.
Full IX prefix encode/decode is a reference only. Suffix outcomes never select
a route. All costs are split-archive estimates, not a serialized package.
"""
import json,struct,subprocess,time,pathlib
from white_room_resume import W,sha
from ix_shared_playback import fields
N=1000000
PROBE=65536
PINS={
 "inherited":("ROUTER-inherited.bin","d004c2d065a4861d684cbc676601ca46c7be0bcc47cfe7ac2c36ff5f6ddb6816"),
 "wiki":("ROUTER-wiki.bin","de91b99500627c065747b15c74d5179efcab60ca1b7df709f01dae7b79912419"),
 "code":("ROUTER-code.bin","fb03b46caf29cbdbb7af249987e02b15c27fc7aa6c98fb7acda999da93a41031"),
 "table":("ROUTER-table.bin","79f9ad4e5a3ca2ec8f615dcd3446532180d39eceef291451b4940fcae03175cb"),
 "union":("ROUTER-union.bin","d45a805a27b51ddbd8a13627e1cbc15eeb58c0912388bf65a13d04539af404ca"),
 "wiki2":("COMPOSE-wiki-composed.bin","1804a52f3343b8c1b4b65be2fc3f4b1bf17c0807d1fb5c2a22f94fa0db145d9f"),
 "code2":("COMPOSE-code-composed.bin","2243569a3abdaf490c79bddeeeb2ee978b785f0604085f3d3530f89ec88d8346"),
 "table2":("COMPOSE-table-composed.bin","afbce77c763a3fbd4940ebb65525e4307f246d0e7cd26660686529cb4ebc6c28")}
ORDER=list(PINS)
def build():
    s=(W/"ix.rs").read_text()
    marker="fn ix_run(enc:bool,"
    assert s.count(marker)==1
    prefix,tail=s.split(marker,1)
    needle='  "train" if a.len()==6=>'
    assert tail.count(needle)==1
    tail=tail.replace(needle,'  "route" if a.len()>=5=>ix_route(&mut dict,&a[3],&a[4..]),\n'+needle,1)
    extra=pathlib.Path(__file__).with_name("ix_route_proxy.rs").read_text()
    (W/"ix-route.rs").write_text(prefix+extra+"\n"+marker+tail)

def generated(domain,b):
    out=bytearray();i=0
    while len(out)<N:
        if domain=="code":
            line=f"impl Queue{i%47} {{ pub fn push_{i}(&self, n: u32) -> u32 {{ (n + {i%103+b}) ^ {i%73} }} }}\n"
        else:
            line=f"zone={i%23};seq={i};phase={b};reading={(i*97+b*29)%100003};valid={(i+b)%2};channel={i%31}\n"
        out.extend(line.encode());i+=1
    return bytes(out[:N])
def batches():
    for i,p in enumerate((12,13,17)):
        raw=(W/f"stream-{p:02}.bin").read_bytes();assert len(raw)==6*N
        yield f"wiki-{p}-sixth-MB",raw[5*N:]
        yield f"code-{i}",generated("code",i)
        yield f"table-{i}",generated("table",i)

def measure(path,raw):
    args=[str(W/"ix"),"encode",str(W/"FROZEN-MERGES.bin"),str(path)]
    start=time.monotonic_ns()
    e=subprocess.run(args,input=raw,capture_output=True,check=True)
    enc_ns=time.monotonic_ns()-start
    d=subprocess.run([args[0],"decode",*args[2:]],input=e.stdout,capture_output=True,check=True)
    both_ns=time.monotonic_ns()-start
    assert d.stdout==raw and e.stderr.replace(b"phase=encode",b"phase=decode")==d.stderr
    f=fields(e.stderr.decode().strip().splitlines()[-1])
    return {"bytes":len(e.stdout)+path.stat().st_size,"symbols":int(f["symbols"]),
      "archive_sha256":sha(e.stdout),"encode_ns":enc_ns,"roundtrip_ns":both_ns}
def main():
    paths=[W/PINS[name][0] for name in ORDER]
    for name,p in zip(ORDER,paths):assert sha(p.read_bytes())==PINS[name][1]
    data=list(batches());assert len(data)==9 and len({sha(b) for _,b in data})==9
    rows=[];exact=0;proxy_checks=0;negative=0
    for label,raw in data:
        prefix,suffix=raw[:PROBE],raw[PROBE:]
        p=W/"route-prefix.bin";p.write_bytes(prefix)
        args=[str(W/"ix-route"),"route",str(W/"FROZEN-MERGES.bin"),str(p),*map(str,paths)]
        t=time.monotonic_ns();a=subprocess.run(args,text=True,capture_output=True,check=True).stdout
        proxy_ns=time.monotonic_ns()-t
        b=subprocess.run(args,text=True,capture_output=True,check=True).stdout
        assert a==b;proxy_checks+=1
        h,*lines=a.splitlines();f=fields(h)
        assert f["source_sha256"]==sha(prefix) and int(f["banks"])==len(paths)
        assert f["tokenizations"]==f["frames"]
        proxies={}
        for i,(name,line) in enumerate(zip(ORDER,lines)):
            r=fields(line);assert int(r["index"])==i and r["bank_sha256"]==PINS[name][1] and r["inverse"]=="EXACT"
            proxies[name]={k:int(r[k]) for k in ("tokens","unigram_proxy","bigram_proxy")}
        assert len(lines)==len(proxies)==len(paths)
        choices={key:min(ORDER,key=lambda n:(proxies[n][key],ORDER.index(n))) for key in ("tokens","unigram_proxy","bigram_proxy")}
        decision=sha(json.dumps([sha(prefix),choices],sort_keys=True).encode())
        if not rows:
            bad=W/"route-bad.bin";z=bytearray(paths[0].read_bytes());z[8]^=1;bad.write_bytes(z)
            assert subprocess.run([*args[:4],str(bad)],capture_output=True).returncode!=0
            bad.unlink();negative+=1
        probes={name:measure(path,prefix) for name,path in zip(ORDER,paths)}
        exact+=len(paths)
        for name in ORDER:assert proxies[name]["tokens"]==probes[name]["symbols"]
        # All selections are fixed before the suffix control is evaluated.
        choices["codec_prefix"]=min(ORDER,key=lambda n:(probes[n]["bytes"],ORDER.index(n)))
        targets={name:measure(path,suffix) for name,path in zip(ORDER,paths)}
        exact+=len(paths)
        oracle=min(ORDER,key=lambda n:(targets[n]["bytes"],ORDER.index(n)))
        common=probes["inherited"]["bytes"]
        costs={k:common+targets[v]["bytes"]+1 for k,v in choices.items()}
        costs.update({"oracle":common+targets[oracle]["bytes"]+1,
                      "inherited":common+targets["inherited"]["bytes"],
                      "union":common+targets["union"]["bytes"]})
        rows.append({"batch":label,"source_sha256":sha(raw),"decision_sha256":decision,
          "choices":choices,"oracle":oracle,"proxies":proxies,"prefix":probes,"suffix":targets,
          "costs":costs,"proxy_ns":proxy_ns,
          "codec_encode_ns":sum(r["encode_ns"] for r in probes.values()),
          "codec_roundtrip_ns":sum(r["roundtrip_ns"] for r in probes.values())})
    assert exact==144 and proxy_checks==9
    total={k:sum(r["costs"][k] for r in rows) for k in rows[0]["costs"]}
    result={"scope":"SINGLE_SHARED_TOKENIZATION_INTEGER_ROUTING_PROXY_VS_EXACT_PREFIX",
      "rows":rows,"total_split_estimated_bytes":total,"exact_codec_replays":exact,
      "token_count_reference_matches":len(rows)*len(paths),"deterministic_proxy_checks":proxy_checks,
      "wrong_dictionary_binding_rejected":negative,
      "proxy_total_ns":sum(r["proxy_ns"] for r in rows),
      "reference_encode_total_ns":sum(r["codec_encode_ns"] for r in rows),
      "reference_roundtrip_total_ns":sum(r["codec_roundtrip_ns"] for r in rows),
      "bank_bytes":sum(p.stat().st_size for p in paths),"router_binary_bytes":(W/"ix-route").stat().st_size,
      "no_suffix_selection":True,"archive_format":"NOT_IMPLEMENTED",
      "synthetic_code_table":True,"wiki_not_independent_corpus":True,"promotion":"NONE_AUTOMATIC"}
    (W/"FAST-ROUTER.json").write_text(json.dumps(result,sort_keys=True)+"\n")
    print("FAST_ROUTER|"+json.dumps(result,sort_keys=True),flush=True)
if __name__=="__main__":
    import sys
    if sys.argv[1]=="build":build()
    elif sys.argv[1]=="test":main()
    else:raise SystemExit("unknown operation")
