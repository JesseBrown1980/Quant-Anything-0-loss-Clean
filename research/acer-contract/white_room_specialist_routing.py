#!/usr/bin/env python3
"""Frozen specialist routing: choose from a prefix before testing its suffix.
No current suffix results enter the router. Every candidate archive is reversed
with the original IX decoder. This is a costed experiment, not a new archive format.
"""
import hashlib,json,struct,time
from white_room_resume import W,POOL_SHA,play,sha
from white_room_relationship_ablation import PIN
from white_room_domain_expansion import catalog,measure
N=1000000
PROBE=65536
SPECS={
 "wiki":("DOMAIN-wiki-novel_only.bin","de91b99500627c065747b15c74d5179efcab60ca1b7df709f01dae7b79912419"),
 "code":("DOMAIN-code-mixed.bin","fb03b46caf29cbdbb7af249987e02b15c27fc7aa6c98fb7acda999da93a41031"),
 "table":("DOMAIN-table-novel_only.bin","79f9ad4e5a3ca2ec8f615dcd3446532180d39eceef291451b4940fcae03175cb")}
ORDER=("inherited","wiki","code","table","union")
def synthetic(domain,b):
    out=bytearray();i=0
    while len(out)<N:
        if domain=="code":
            line=f"impl Buffer{i%41} {{ pub fn read_{i}(&self, n: u32) -> u32 {{ (n + {b+i%127}) ^ {i%61} }} }}\n"
        else:
            line=f"site={i%29};seq={i};phase={b};reading={(i*43+b*101)%99991};valid={(i+b)%2};channel={i%23}\n"
        out.extend(line.encode());i+=1
    return bytes(out[:N])
def inputs():
    for i,p in enumerate((12,13,17)):
        raw=(W/f"stream-{p:02}.bin").read_bytes();assert len(raw)==4*N
        yield f"wiki-{p}-fourth-MB",raw[3*N:]
        yield f"code-{i}",synthetic("code",i)
        yield f"table-{i}",synthetic("table",i)

def main():
    blob=(W/"IX.bin").read_bytes();assert sha(blob)==POOL_SHA
    pool=list(struct.iter_unpack("<HH",blob[44:2092]))
    snapshot=(W/"RESUME-feedback-12.bin").read_bytes();assert sha(snapshot)==PIN["feedback"]
    state=play(snapshot,blob,"feedback")
    inherited=[pool[i] for i in state["ids"]];assert len(inherited)==8
    glyph=(W/"FROZEN-MERGES.bin").read_bytes();assert hashlib.sha256(glyph).digest()==blob[8:40]
    exp=[bytes([i]) for i in range(256)]
    for a,b in struct.iter_unpack("<HH",glyph[8:]):exp.append(exp[a]+exp[b])
    banks={"inherited":inherited}
    for name,(file,h) in SPECS.items():
        b=(W/file).read_bytes();assert sha(b)==h and b[:40]==blob[:40]
        n1,n2=struct.unpack_from("<HH",b,40);assert n2==0 and len(b)==44+4*n1
        pairs=list(struct.iter_unpack("<HH",b[44:]));assert pairs[:8]==inherited
        assert catalog(blob[:40],pairs)==b
        banks[name]=pairs
    union=inherited[:]
    seen={exp[a]+exp[b] for a,b in union}|set(exp)
    for name in ("wiki","code","table"):
        for a,b in banks[name][8:]:
            if exp[a]+exp[b] not in seen:
                union.append((a,b));seen.add(exp[a]+exp[b])
    banks["union"]=union
    frozen={name:catalog(blob[:40],pairs) for name,pairs in banks.items()}
    assert tuple(frozen)==ORDER
    rows=[];exact=0;previous="inherited";hashes=set()
    for label,raw in inputs():
        assert len(raw)==N and sha(raw) not in hashes;hashes.add(sha(raw))
        prefix,suffix=raw[:PROBE],raw[PROBE:]
        probes={};probe_ns=0
        for name in ORDER:
            t=time.monotonic_ns();cost,h=measure(blob[:40],banks[name],prefix)
            probe_ns+=time.monotonic_ns()-t;exact+=1
            probes[name]={"bytes":cost,"archive_sha256":h}
        # The decision is sealed before measuring any suffix archive.
        chosen=min(ORDER,key=lambda n:(probes[n]["bytes"],ORDER.index(n)))
        route=sha((label+"|"+sha(prefix)+"|"+chosen+"|"+sha(frozen[chosen])).encode())
        target={};suffix_ns={}
        for name in ORDER:
            t=time.monotonic_ns();cost,h=measure(blob[:40],banks[name],suffix)
            suffix_ns[name]=time.monotonic_ns()-t;exact+=1
            target[name]={"bytes":cost,"archive_sha256":h}
        oracle=min(ORDER,key=lambda n:(target[n]["bytes"],ORDER.index(n)))
        # All policies transmit the prefix with the inherited catalog. The
        # suffix cost already includes its selected bank; charge one route byte
        # to the two switching policies. This is conservative repeated bank
        # accounting, not a serialized aggregate package.
        shared_prefix=probes["inherited"]["bytes"]
        costs={name:shared_prefix+target[name]["bytes"] for name in ORDER}
        costs["prefix_router"]=costs[chosen]+1
        costs["lagged_router"]=costs[previous]+1
        costs["oracle_lower_bound"]=costs[oracle]+1
        rows.append({"batch":label,"source_sha256":sha(raw),"prefix_sha256":sha(prefix),"suffix_sha256":sha(suffix),
          "decision_sha256":route,"selected":chosen,"lagged_selected":previous,"oracle":oracle,
          "probe_results":probes,"target_results":target,"estimated_split_bytes":costs,
          "probe_all_codec_ns":probe_ns,"suffix_codec_ns":suffix_ns})
        previous=chosen
    assert len(rows)==9 and exact==90
    for name in ORDER:
        assert catalog(blob[:40],banks[name])==frozen[name]
        (W/f"ROUTER-{name}.bin").write_bytes(frozen[name])
    assert (W/"RESUME-feedback-12.bin").read_bytes()==snapshot
    total={name:sum(r["estimated_split_bytes"][name] for r in rows) for name in rows[0]["estimated_split_bytes"]}
    result={"scope":"PREFIX_ONLY_FROZEN_SPECIALIST_ROUTING_WITH_EXACT_SUFFIX_CONTROLS",
      "rows":rows,"total_estimated_split_bytes":total,
      "router_gain_vs_inherited":total["inherited"]-total["prefix_router"],
      "router_gain_vs_union":total["union"]-total["prefix_router"],
      "router_regret_vs_oracle":total["prefix_router"]-total["oracle_lower_bound"],
      "all_banks_bytes":sum(map(len,frozen.values())),
      "bank_bytes":{k:len(v) for k,v in frozen.items()},
      "bank_sha256":{k:sha(v) for k,v in frozen.items()},
      "exact_codec_replays":exact,"routing_probe_bytes_per_batch":PROBE,
      "routing_candidate_encodes_per_batch":5,"route_id_bytes_per_switching_batch":1,
      "no_suffix_used_for_decision":True,"shared_decoder_and_base_dictionary_cost_cancel":True,
      "archive_format":"NOT_IMPLEMENTED","library_memory_and_router_source_not_in_split_estimate":True,
      "synthetic_domains_only":True,"full_wiki_corpus_previously_evaluated":True,"promotion":"NONE_AUTOMATIC"}
    (W/"SPECIALIST-ROUTING.json").write_text(json.dumps(result,sort_keys=True)+"\n")
    print("SPECIALIST_ROUTING|"+json.dumps(result,sort_keys=True),flush=True)
if __name__=="__main__":main()
