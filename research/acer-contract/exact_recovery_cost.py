#!/usr/bin/env python3
"""Measure actual encoded bytes, then decode without original input or seed."""
import hashlib,pathlib,subprocess,sys
P=pathlib.Path
MODES=("binary","hex","behcs64","behcs1024","hyper60","path1","path2")
def sha(b):return hashlib.sha256(b).hexdigest()
def main():
    original=P(sys.argv[1]).read_bytes()
    assert len(original)==1000000
    samples={"wiki":original,"repeat":original[:3200]*32,"distinct":hashlib.shake_256(b"ACER-EXACT-CONTROL").digest(102400)}
    binary=P("exact-ladder").stat().st_size
    for name,source in samples.items():
        for mode in MODES:
            arc=subprocess.run(["./exact-ladder","encode",mode],input=source,capture_output=True,check=True).stdout
            assert arc[:8]==b"ACEREX01" and arc[17:49].hex()==sha(source)
            decoded=subprocess.run(["./exact-ladder","decode"],input=arc,capture_output=True,check=True).stdout
            assert decoded==source
            bad=bytearray(arc);bad[17]^=1
            assert subprocess.run(["./exact-ladder","decode"],input=bad,capture_output=True).returncode!=0
            print(f"RECOVERY_COST|sample={name}|mode={mode}|raw_bytes={len(source)}|archive_bytes={len(arc)}|decoder_bytes={binary}|standalone_bytes={len(arc)+binary}|retained_store_in_archive={int(mode=='path1')}|raw_sha256={sha(source)}|archive_sha256={sha(arc)}|reverse=EXACT|tamper=HELD|json=0",flush=True)
    print("RECOVERY_FANIN|samples=3|modes=7|exact=21|tamper_held=21|external_body_bytes=0|decoder_seed_bytes=0|scope=BOUNDED_EXACT_REPRESENTATION_AND_RECOVERY|json=0")
if __name__=="__main__":main()
