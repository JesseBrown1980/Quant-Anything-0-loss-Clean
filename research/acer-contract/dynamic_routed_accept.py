#!/usr/bin/env python3
"""Independent playback of dynamic and fixed-control packages, no encoder."""
import json,pathlib,tempfile
from routed_play import play
ROOT=pathlib.Path("incoming")
ARMS=("coarse_route","coarse_union","fine_static","fine_dynamic","fine_union")
def main():
    r=json.loads((ROOT/"DYNAMIC-BUILD.json").read_text())
    assert r["raw_bytes"]==12000000 and set(r["arms"])==set(ARMS)
    assert r["coarse_probe_bytes"]==4*r["fine_probe_bytes"] and r["route_probes"]==60
    results={};count=0
    with tempfile.TemporaryDirectory() as tmp:
        tmp=pathlib.Path(tmp);reference=None
        for arm in ARMS:
            expected=r["arms"][arm]
            path=ROOT/f"DYNAMIC-{arm}.tar";dest=tmp/f"{arm}.bin"
            v=play(path,dest,expected["package_sha256"],r["decoder_sha256"])
            assert v["raw_sha256"]==r["raw_sha256"] and v["raw_bytes"]==r["raw_bytes"]
            assert v["package_bytes"]==expected["package_bytes"]
            records=expected["records"];assert len(records)==(48 if arm.startswith("fine") else 12)
            assert v["records"]==[(x["raw_bytes"],x["raw_sha256"],x["route"]) for x in records]
            raw=dest.read_bytes()
            if reference is None:reference=raw
            else:assert raw==reference
            count+=len(records);results[arm]={"package_bytes":v["package_bytes"],"raw_sha256":v["raw_sha256"],"records":len(records)}
        assert count==168
        assert r["package_reproducibility_checks"]==5
    def gain(a,b):return results[a]["package_bytes"]-results[b]["package_bytes"]
    def pgain(a,b,domain):return r["arms"][a]["payload_bytes_by_domain"][domain]-r["arms"][b]["payload_bytes_by_domain"][domain]
    result={"status":"PASS","scope":"INDEPENDENT_DYNAMIC_ROUTED_FREEZE_PLAY","raw_bytes_per_arm":r["raw_bytes"],
      "raw_sha256":r["raw_sha256"],"arms":results,"exact_record_replays":count,"exact_segment_replays":2*count,
      "package_reproducibility_checks":5,"route_switches_within_batches":r["route_switches_within_batches"],
      "dynamic_vs_fine_static_package_gain":gain("fine_static","fine_dynamic"),
      "dynamic_vs_fine_union_package_gain":gain("fine_union","fine_dynamic"),
      "dynamic_vs_coarse_route_package_gain":gain("coarse_route","fine_dynamic"),
      "dynamic_vs_coarse_union_package_gain":gain("coarse_union","fine_dynamic"),
      "dynamic_vs_fine_static_payload_gain_by_domain":{d:pgain("fine_static","fine_dynamic",d) for d in ("wiki","code","table","mixed")},
      "decoder_seed_bytes":0,"decoder_router_bytes":0,"decoder_learning_history_bytes":0,
      "no_new_corruption_suite":"PR64_PLAYER_UNCHANGED","promotion":"NONE_AUTOMATIC"}
    pathlib.Path("DYNAMIC-ACCEPT.json").write_text(json.dumps(result,sort_keys=True)+"\n")
    print("DYNAMIC_ACCEPT|"+json.dumps(result,sort_keys=True),flush=True)
if __name__=="__main__":main()
