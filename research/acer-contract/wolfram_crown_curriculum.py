# Wolfram mathematical curriculum — all-Crown population
# Original numerical fixtures, not a copy of MathWorld prose or Alpha cache.
# Reference: https://reference.wolfram.com/language/ref/CellularAutomaton.html
# Public supplementary dataset: Wolfram Research (2017), Repetition Periods
# for Elementary Cellular Automata, DOI 10.24097/wolfram.75508.data,
# CC BY-SA 4.0 https://creativecommons.org/licenses/by-sa/4.0/
import hashlib,struct,pathlib
P=pathlib.Path
MASK=(1<<256)-1
def advance(rule,x):
    l=((x<<1)|(x>>255))&MASK
    r=(x>>1)|((x&1)<<255)
    y=0
    for i in range(8):
        if (rule>>i)&1:
            y|=(l if i&4 else MASK^l)&(x if i&2 else MASK^x)&(r if i&1 else MASK^r)
    return y
def scalar(rule,x):
    return sum(((rule>>(((x>>((i-1)%256)&1)<<2)|((x>>i&1)<<1)|(x>>((i+1)%256)&1)))&1)<<i for i in range(256))
assert advance(90,1<<128)==(1<<127)|(1<<129)
for rule in range(256):
    x=int.from_bytes(hashlib.sha256(b'oracle'+bytes([rule])).digest(),'little')
    assert advance(rule,x)==scalar(rule,x)
# Complete rule population, disjoint deterministic initial configurations.
# 64 training seeds and 16 held-out seeds; 128 frames per seed.
for name,seeds in [('train',range(64)),('test',range(64,80))]:
    with P(name+'.bin').open('wb') as f:
        for rule in range(256):
            for seed in seeds:
                x=int.from_bytes(hashlib.sha256(b'WOLFRAM-CROWN-V1'+bytes([rule,seed])).digest(),'little')
                if seed==0:x=1<<128
                f.write(struct.pack('<BB',rule,seed))
                for step in range(128):
                    f.write(x.to_bytes(32,'little'));x=advance(rule,x)
    p=P(name+'.bin');print(f'WOLFRAM_CURRICULUM|split={name}|bytes={p.stat().st_size}|rules=256|sha256={hashlib.file_digest(p.open("rb"),"sha256").hexdigest()}')
# All binary rule families covered; no hidden service extraction.
