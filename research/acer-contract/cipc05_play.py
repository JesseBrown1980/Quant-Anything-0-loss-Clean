#!/usr/bin/env python3
"""Isolated playback using only the frozen participant bundle and receipts."""
import hashlib,json,pathlib,subprocess,tempfile
P=pathlib.Path
def sha(b):return hashlib.sha256(b).hexdigest()
root=P("participant-result").resolve()
r=json.loads((root/"RESULT.json").read_text());m=json.loads((root/"INPUT.json").read_text())
assert r["status"]=="PASS" and r["scope"]=="142_INDEPENDENT_CATALOGS_SELECTIVE_EXCHANGE"
assert sha((root/"INPUT.json").read_bytes())==r["input_manifest_sha256"]
assert { (v["id"],v["arm"]) for v in r["rows"]}=={(i,a) for i in range(142) for a in ("isolated","exchange")} and len(r["rows"])==284
assert sha((root/"ix").read_bytes())==r["decoder_sha256"] and sha((root/"glyph.bin").read_bytes())==r["glyph_sha256"]
receipts=[]
with tempfile.TemporaryDirectory() as td:
    d=P(td);exe=d/"ix";exe.write_bytes((root/"ix").read_bytes());exe.chmod(0o700)
    glyph=d/"glyph.bin";glyph.write_bytes((root/"glyph.bin").read_bytes())
    for row in r["rows"]:
        i=row["id"];arm=row["arm"];stem=f"{i:03}-{arm}"
        bank=(root/(stem+".bank")).read_bytes();arc=(root/(stem+".arc")).read_bytes()
        assert len(bank)==row["bank_bytes"] and sha(bank)==row["bank_sha256"]
        assert len(arc)==row["archive_bytes"] and sha(arc)==row["archive_sha256"]
        bp=d/"bank.bin";bp.write_bytes(bank)
        z=subprocess.run([str(exe),"wide-decode",str(glyph),"staged",str(bp)],input=arc,capture_output=True,check=True,cwd=d)
        target=m["participants"][i]["samples"]["test"]
        assert len(z.stdout)==row["raw_bytes"]==target["bytes"] and sha(z.stdout)==row["raw_sha256"]==target["sha256"]
        receipts.append({"id":i,"arm":arm,"raw_sha256":row["raw_sha256"]})
cost={a:sum(v["member_bytes"] for v in r["rows"] if v["arm"]==a) for a in ("isolated","exchange")}
accepted=sum(v["import_accepted"] for v in r["history"] if v["generation"]==2)
result={"status":"PASS","exact":len(receipts),"participants":142,"accepted_imports":accepted,"donor_functions":len(r["donor_pool"]),"member_cost":cost,"exchange_gain_bytes":cost["isolated"]-cost["exchange"],"shared_decoder_and_glyph_cancel":True,"receipts":receipts}
P("PARTICIPANT-PLAY.json").write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
print("PARTICIPANT_PLAY|"+json.dumps({k:v for k,v in result.items() if k!="receipts"},sort_keys=True),flush=True)
