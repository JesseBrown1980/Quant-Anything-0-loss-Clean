#!/usr/bin/env python3
"""Compare dynamic routing to frozen coarse routing and matched fixed controls.
No change to IXROUT01 or the original decoder. All route choices precede
encoding their corresponding suffix. Mixed fixtures intentionally change type
at non-aligned boundaries. Actual complete physical packages are compared.
"""
import json,struct
from routed_freeze import W,PINS,ORDER,PROBE,N,HERE,route,encode,tarwrite,generated
from routed_play import HEAD,ROW,MAGIC,digest,manifest
BLOCK=250000
LOCAL_PROBE=PROBE//4
ARMS=("coarse_route","coarse_union","fine_static","fine_dynamic","fine_union")
def inputs():
    rows=[]
    for i,p in enumerate((12,13,17)):
        raw=(W/f"stream-{p:02}.bin").read_bytes();assert len(raw)==8*N
        a=generated("code",17+i);b=generated("table",17+i)
        rows.extend([(f"wiki-{p}-eighth-MB",raw[7*N:]),(f"code-{i}",a),(f"table-{i}",b)])
    for i in range(3):
        a,b=rows[3*i+1][1],rows[3*i+2][1]
        if i%2:a,b=b,a
        mixed=a[:PROBE]+b[PROBE:375000]+a[375000:750000]+b[750000:]
        rows.append((f"mixed-{i}",mixed))
    assert len(rows)==12 and len({digest(b) for _,b in rows})==12
    return rows

def main():
    paths=[W/PINS[name][0] for name in ORDER]
    for name,p in zip(ORDER,paths):assert digest(p.read_bytes()).hex()==PINS[name][1]
    glyph=(W/"FROZEN-MERGES.bin").read_bytes()
    exe=(W/"ix").read_bytes();player=(HERE/"routed_play.py").read_bytes()
    shared={"glyph.bin":glyph,"ix":exe,"routed_play.py":player}
    rows=inputs();raw_all=b"".join(b for _,b in rows);total=digest(raw_all)
    union=ORDER.index("union")
    decisions=[];coarse=[];fine=[]
    # Seal route decisions without inspecting suffix codec outcomes.
    for label,raw in rows:
        k,scores,ns=route(raw[:PROBE],paths)
        coarse.append(k);local=[]
        for offset in range(0,N,BLOCK):
            idx,v,t=route(raw[offset:offset+LOCAL_PROBE],paths)
            local.append(idx)
            decisions.append({"label":label,"offset":offset,"selected":ORDER[idx],"scores":v,"route_ns":t,
                "prefix_sha256":digest(raw[offset:offset+LOCAL_PROBE]).hex()})
        fine.append(local)
        decisions.append({"label":label,"offset":0,"coarse_selected":ORDER[k],"scores":scores,
            "route_ns":ns,"prefix_sha256":digest(raw[:PROBE]).hex()})
    cache={}
    def arc(k,raw):
        key=(k,digest(raw))
        if key not in cache:cache[key]=encode(paths[k],raw)
        return cache[key]
    results={}
    for arm in ARMS:
        isfine=arm.startswith("fine")
        fixed=arm.endswith("union")
        ids=[0,union] if fixed else list(range(len(paths)))
        files=dict(shared);banks=[paths[k].read_bytes() for k in ids]
        for i,b in enumerate(banks):files[f"bank-{i:02}.bin"]=b
        nr=len(rows)*(4 if isfine else 1)
        table=bytearray(HEAD.pack(MAGIC,len(ids),nr,digest(glyph),digest(exe),digest(player),total))
        table.extend(b"".join(digest(b) for b in banks))
        records=[];domain_costs={};row_index=0
        for i,(label,raw) in enumerate(rows):
            chunk=BLOCK if isfine else N;p=LOCAL_PROBE if isfine else PROBE
            for j,offset in enumerate(range(0,N,chunk)):
                part=raw[offset:offset+chunk];assert len(part)==chunk
                k=union if fixed else fine[i][j] if arm=="fine_dynamic" else coarse[i]
                a,b=arc(0,part[:p]),arc(k,part[p:]);idx=ids.index(k)
                table.extend(ROW.pack(len(part),p,idx,digest(part),digest(a),digest(b)))
                files[f"part-{row_index:03}.prefix"]=a;files[f"part-{row_index:03}.suffix"]=b
                records.append({"label":label,"offset":offset,"raw_bytes":len(part),"raw_sha256":digest(part).hex(),
                                "route":idx,"bank":ORDER[k],"payload_bytes":len(a)+len(b)})
                group=label.split("-")[0]
                domain_costs[group]=domain_costs.get(group,0)+len(a)+len(b)
                row_index+=1
        assert row_index==nr and len(manifest(bytes(table))[-1])==nr
        files["routes.bin"]=bytes(table)
        path=W/f"DYNAMIC-{arm}.tar";tarwrite(path,files)
        dup=W/"dynamic-repeat.tar";tarwrite(dup,files)
        assert dup.read_bytes()==path.read_bytes();dup.unlink()
        logical=sum(map(len,files.values()))
        results[arm]={"package_bytes":path.stat().st_size,"package_sha256":digest(path.read_bytes()).hex(),
          "member_bytes":logical,"tar_overhead_bytes":path.stat().st_size-logical,"bank_bytes":sum(map(len,banks)),
          "manifest_bytes":len(table),"payload_bytes_by_domain":domain_costs,
          "payload_bytes":sum(domain_costs.values()),"records":records}
    result={"scope":"DYNAMIC_ROUTED_FREEZE_PHYSICAL_MATCHED_CONTROLS","raw_bytes":len(raw_all),
        "raw_sha256":total.hex(),"decoder_sha256":digest(exe).hex(),"decoder_bytes":len(exe),
        "dictionary_bytes":len(glyph),"player_source_bytes":len(player),"arms":results,
        "decisions":decisions,"route_probes":len(decisions),"encoded_distinct_segments":len(cache),
        "route_switches_within_batches":sum(sum(a!=b for a,b in zip(v,v[1:])) for v in fine),
        "coarse_probe_bytes":PROBE,"fine_probe_bytes":LOCAL_PROBE,"fine_block_bytes":BLOCK,
        "same_total_probe_bytes_per_batch":True,"route_policy":"FROZEN_UNIGRAM_PROXY",
        "original_player_unchanged":True,"no_suffix_codec_outcomes_for_selection":True,
        "synthetic_mixed_fixtures":3,"synthetic_code_table":True,"package_reproducibility_checks":5}
    (W/"DYNAMIC-BUILD.json").write_text(json.dumps(result,sort_keys=True)+"\n")
    print("DYNAMIC_BUILD|"+json.dumps(result,sort_keys=True),flush=True)
if __name__=="__main__":main()
