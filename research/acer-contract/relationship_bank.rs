// Sparse learned relationship initialization. The original range coder,
// dictionary and causal context update are unchanged. No source replay at decode.
const RMAGIC:&[u8;8]=b"ACERREL1";
const BASE_MAX:usize=2048;
const EDGE_MAX:usize=4096;
const GATE_MAX:usize=1024;
fn rel_load(path:&str,dict_hash:[u8;32])->io::Result<(Learner2,[u8;32])>{
 let b=std::fs::read(path)?;
 if b.len()<52||&b[..8]!=RMAGIC||b[8..40]!=dict_hash{return Err(bad());}
 let u32at=|i:usize|u32::from_le_bytes(b[i..i+4].try_into().unwrap());
 let u16at=|i:usize|u16::from_le_bytes(b[i..i+2].try_into().unwrap());
 let(nb,ne,ng)=(u32at(40) as usize,u32at(44) as usize,u32at(48) as usize);
 if nb>BASE_MAX||ne>EDGE_MAX||ng>GATE_MAX||b.len()!=52+6*nb+8*ne+4*ng{return Err(bad());}
 let mut s=Learner2::new(10,Prior::load(1024,None)?,false);
 let mut pos=52;let mut last=None;
 for _ in 0..nb{
  let i=u32at(pos) as usize;let p=u16at(pos+4);pos+=6;
  if i>=s.base.p.len()||i%1024==0||p==0||p>=4096||p==2048||last.is_some_and(|x|i<=x){return Err(bad());}
  s.base.p[i]=p;last=Some(i);
 }
 let mut last=None;
 for _ in 0..ne{
  let tag=u32at(pos);let p=u16at(pos+4);let visits=u16at(pos+6);pos+=8;
  if tag>=1<<30||tag&1023==0||p==0||p>=4096||visits<8||last.is_some_and(|x|tag<=x){return Err(bad());}
  let i=Learner2::slot(tag);if s.cells[i].tag!=u32::MAX{return Err(bad());}
  s.cells[i]=Cell{tag,p,visits};last=Some(tag);
 }
 let mut last=None;
 for _ in 0..ng{
  let i=usize::from(u16at(pos));let w=u16at(pos+2);pos+=4;
  if i>=s.gate.len()||w>256||w==128||last.is_some_and(|x|i<=x){return Err(bad());}
  s.gate[i]=w;last=Some(i);
 }
 assert_eq!(pos,b.len());
 Ok((s,sha256(&b).0))
}
fn rel_train(dict:&mut GlyphDict,seed:&[u8],path:&str)->io::Result<()>{
 if seed.len()!=65520*16{return Err(bad());}
 let mut s=Learner2::new(10,Prior::load(1024,None)?,false);
 let mut bc=vec![0u32;1024*1024];let mut gc=vec![0u32;1024*10];
 for _ in 0..9{
  s.prev2=0;s.base.prev=0;
  for frame in seed.chunks(W){
   let tokens=dict.tokenize(frame);
   let mut e=OnlineEnc::new();
   for x in tokens{
    let x=usize::from(x);let prev=s.base.prev;let mut node=1;
    for depth in 0..10{
     bc[prev*1024+node]+=1;gc[prev*10+depth]+=1;
     node=node*2+((x>>(9-depth))&1);
    }
    s.put(x,&mut e);
   }
   let _=e.finish();
  }
 }
 let mut bkeys=(0..bc.len()).filter(|&i|bc[i]>=8&&s.base.p[i]!=2048).collect::<Vec<_>>();
 bkeys.sort_unstable_by_key(|&i|(std::cmp::Reverse(bc[i]),i));bkeys.truncate(BASE_MAX);bkeys.sort_unstable();
 let mut edges=s.cells.iter().copied().filter(|c|c.tag!=u32::MAX&&c.visits>=8).collect::<Vec<_>>();
 edges.sort_unstable_by_key(|c|(std::cmp::Reverse(c.visits),c.tag));edges.truncate(EDGE_MAX);edges.sort_unstable_by_key(|c|c.tag);
 let mut gates=(0..gc.len()).filter(|&i|gc[i]>=8&&s.gate[i]!=128).collect::<Vec<_>>();
 gates.sort_unstable_by_key(|&i|(std::cmp::Reverse(gc[i]),i));gates.truncate(GATE_MAX);gates.sort_unstable();
 let mut b=Vec::new();b.extend(RMAGIC);b.extend(dict.hash);
 for n in [bkeys.len(),edges.len(),gates.len()]{b.extend((n as u32).to_le_bytes());}
 for &i in &bkeys{b.extend((i as u32).to_le_bytes());b.extend(s.base.p[i].to_le_bytes());}
 for c in &edges{b.extend(c.tag.to_le_bytes());b.extend(c.p.to_le_bytes());b.extend(c.visits.to_le_bytes());}
 for &i in &gates{b.extend((i as u16).to_le_bytes());b.extend(s.gate[i].to_le_bytes());}
 std::fs::write(path,&b)?;
 let (check,h)=rel_load(path,dict.hash)?;
 for &i in &bkeys{assert_eq!(check.base.p[i],s.base.p[i]);}
 for c in &edges{let d=check.cells[Learner2::slot(c.tag)];assert_eq!((d.tag,d.p,d.visits),(c.tag,c.p,c.visits));}
 for &i in &gates{assert_eq!(check.gate[i],s.gate[i]);}
 println!("REL_BANK|rounds=9|seed_bytes={}|seed_sha256={}|dictionary_sha256={}|base_entries={}|edge_entries={}|gate_entries={}|bank_bytes={}|bank_sha256={}|initial_state_sha256={}|decoder_seed_bytes=0|snapshot=SPARSE_SUBSET_NOT_FULL_STATE",seed.len(),sha256(seed).hex(),sha256(&std::fs::read(std::env::args().nth(2).unwrap())?).hex(),bkeys.len(),edges.len(),gates.len(),b.len(),sha256(&b).hex(),check.hash());
 assert_eq!(h,sha256(&b).0);
 Ok(())
}
