from pathlib import Path
import re
s=Path("research/acer-contract/context_mixer.rs").read_text()
s=s.replace("Learner2","IxLearner").replace("1024","2048")
s=s.replace("assert_eq!(bits,10)","assert_eq!(bits,11)").replace("2048*10","2048*11").replace("self.base.prev*10+depth","self.base.prev*11+depth").replace("0..10","0..11").replace("9-depth","10-depth")
s=s.replace("tag:u32","tag:u64").replace("u32::MAX","u64::MAX").replace("as u32)<<20","as u64)<<22").replace("as u32)<<10","as u64)<<11").replace("node as u32","node as u64")
# Keep tag equality exact; hash selects only the bounded table slot.
a=s.index("  let mut h=tag;");b=s.index("\n }",a)
s=s[:a]+"""  let mut h=tag;h^=h>>30;h=h.wrapping_mul(0xbf58476d1ce4e5b9);
  h^=h>>27;h=h.wrapping_mul(0x94d049bb133111eb);h^=h>>31;
  h as usize&(T_LEN-1)"""+s[b:]
# The tree's midpoint must remain 2048; original replacement touched it only identically.
assert "tag:u64" in s and "as u64)<<22" in s and "as u64)<<11" in s
assert "self.base.prev*11+depth" in s and "let x=node-2048" in s
assert "let bit=((x>>(10-depth))&1)" in s
assert "gate:vec![128;2048*11]" in s
# Probability initialization is Q12, not vocabulary dependent.
assert "p:2048" in s
with Path("work/ix.rs").open("a") as f:
    f.write(s)
    f.write(Path("research/acer-contract/learned_glyph_sync.rs").read_text().split("fn glyph_run(",1)[0])
    f.write(Path("research/acer-contract/ix_chain.rs").read_text())
