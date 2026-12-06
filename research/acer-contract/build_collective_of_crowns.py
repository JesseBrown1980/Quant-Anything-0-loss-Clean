"""Build source-bound four-Crown collective; share only prefix-driven tables.
The full parent range-coded streams must match the independently encoded originals.
No table width reduction, no resets, no floating point, no source reordering.
"""
from pathlib import Path
import re
def change(s,a,b):
    assert s.count(a)==1,(a,s.count(a))
    return s.replace(a,b,1)
def part(s,a,b):
    i=s.index(a);j=s.index(b,i);return i,j,s[i:j]
for name in ['vc65','vc28m','rainbow24','stack1g']:
    s=Path('original',name+'.rs').read_text()
    assert s.count('fn main() {')==1
    s=s.split('fn main() {',1)[0].replace('use std::time::Instant;','')
    replacements={'(0.3 * 65536.0) as i32':'19660i32','(0.2*65536.0) as i32':'13107i32'}
    assert sum(s.count(k) for k in replacements)==2
    for a,b in replacements.items():s=s.replace(a,b)
    # Only VC65 owns the common byte history and full match-position map.
    # Every follower still has its own match pointer and mixer/APM state.
    if name!='vc65':
        i,j,b=part(s,'fn begin_symbol(&mut self)', '    // APM refine')
        sig='fn begin_symbol(&mut self, hist:&[u8]'
        if name!='stack1g':sig+=', mpos:&std::collections::HashMap<u64,usize>'
        b=b.replace('fn begin_symbol(&mut self)',sig+')').replace('self.hist','hist')
        if name!='stack1g':b=b.replace('self.mpos','mpos')
        if name=='rainbow24':b=change(b,'{ hist[self.match_ptr as usize] }','{ hist[self.match_ptr as usize] as i32 }')
        s=s[:i]+b+s[j:]
        i,j,b=part(s,'fn update_symbol(&mut self, s: i32)','\n}\n\n// ---- integer binary range coder')
        start=b.index('        self.hist.push(')
        tail=b[start:]
        rest=tail[tail.index('        let n = self.hist.len();'):]
        b=b[:start].replace('fn update_symbol(&mut self, s: i32)','fn update_symbol(&mut self, s: i32, hist:&[u8])').replace('self.hist','hist')
        if name=='rainbow24':b=change(b,'hist[self.match_ptr as usize] == s','hist[self.match_ptr as usize] as i32 == s')
        b+='    }'
        if name=='stack1g':
            b+='\n    pub(super) fn map_after(&mut self,hist:&[u8]){\n'+rest.replace('self.hist','hist')
        s=s[:i]+b+s[j:]
    if name in ['vc28m','stack1g']:
        # The read address and update law match the same-width leader.
        # Remove duplicate table allocations, not their mathematical effects.
        for field in ['t','tn','t0','t0n','tw','twn']+(['tu','tun'] if name=='vc28m' else []):
            pat=r'\b'+field+r': (?:\(0\.\.k\)|\(0\.\.2\))\.map\(\|_\| vec!\[[^\]]*\]\)\.collect\(\)|\b'+field+r': vec!\[[^\]]*\]'
            s,n=re.subn(pat,field+': Vec::new()',s,count=1)
            assert n==1,field
        i,j,b=part(s,'fn predict_bit(&mut self, c: usize, j: u32)','fn update_bit')
        b=change(b,'fn predict_bit(&mut self, c: usize, j: u32)','fn predict_bit(&mut self, c: usize, j: u32, shared:(&[Vec<u16>],&[u16],&[Vec<u16>],&[u16]))')
        for field,n in [('t',0),('t0',1),('tw',2),('tu',3)]:
            b=b.replace('self.'+field+'[','shared.'+str(n)+'[')
        s=s[:i]+b+s[j:]
        i,j,b=part(s,'fn update_bit(&mut self, bit: i32)','fn update_symbol')
        a=b.index('        for o in 1..=k {');z=b.index('        let g = bit << 16;',a)
        b=b[:a]+b[z:];s=s[:i]+b+s[j:]
    # Expose only the exact immutable table interfaces to the parent.
    i=s.index('\n}\n\n// ---- integer binary range coder',s.index('fn update_symbol'))
    access=''
    if name in ['vc65','rainbow24']:
        last='&self.tu' if name=='vc65' else '&[]'
        access+='\n    pub(super) fn tables(&self)->(&[Vec<u16>],&[u16],&[Vec<u16>],&[u16]){(&self.t,&self.t0,&self.tw,'+last+')}\n'
    if name=='vc65':
        access+='\n    pub(super) fn history(&self)->&[u8]{&self.hist}\n    pub(super) fn matches(&self)->&std::collections::HashMap<u64,usize>{&self.mpos}\n'
    s=s[:i]+access+s[i:]
    if name=='vc65':
        s=s.split('fn compress(',1)[0]
        s=change(s,'struct Enc {','pub(super) struct Enc {')
        s=change(s,"struct Dec<'a> {","pub(super) struct Dec<'a> {")
        s=change(s,'    fn flush(mut self)', '    pub(super) fn drain(&mut self,w:&mut impl std::io::Write){w.write_all(&self.out).unwrap();self.out.clear();}\n    fn flush(mut self)')
        for a in ['fn new() -> Enc','fn new(data:', 'fn encode(&mut self','fn decode(&mut self','fn flush(mut self)']:
            s=change(s,a,'pub(super) '+a)
    else:
        s=s.split('struct Enc {',1)[0]
    s=change(s,'struct Model {','pub(super) struct Model {')
    for a in ['fn new(v:', 'fn begin_symbol(', 'fn predict_bit(', 'fn update_bit(', 'fn update_symbol(']:
        s=change(s,a,'pub(super) '+a)
    Path('work',name+'.rs').write_text('#![allow(dead_code,unused_imports,unused_variables)]\n'+s)
