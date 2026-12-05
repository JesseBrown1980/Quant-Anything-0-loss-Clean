// Experimental exact predictor checkpoint, bound to a frozen catalog
// identity. Fixed-width canonical serialization; no executable pointers.
fn checkpoint_words(out:&mut Vec<u8>,v:&[u16]){
 for &x in v{out.extend(x.to_le_bytes());}
}
fn checkpoint_body(s:&WidePredictor,binding:&[u8;32])->Vec<u8>{
 let mut out=b"IXSTATE1".to_vec();out.extend(binding);
 out.extend((s.prev as u64).to_le_bytes());out.extend(s.high.to_le_bytes());
 checkpoint_words(&mut out,&s.gate);
 for p in &s.pages{
  out.extend(p.base.prior.hash);
  for x in [p.base.prev as u64,p.base.symbols,p.prev2 as u64,p.symbols,p.hits,p.misses,p.evictions]{out.extend(x.to_le_bytes());}
  checkpoint_words(&mut out,&p.base.p);checkpoint_words(&mut out,&p.base.w);
  checkpoint_words(&mut out,&p.gate);
  for c in &p.cells{out.extend(c.tag.to_le_bytes());out.extend(c.p.to_le_bytes());out.extend(c.visits.to_le_bytes());}
 }
 out
}
fn checkpoint_freeze(s:&WidePredictor,binding:&[u8;32])->Vec<u8>{
 let mut b=checkpoint_body(s,binding);let digest=sha256(&b).0;b.extend(digest);b
}
fn checkpoint_u64(b:&[u8],pos:&mut usize)->io::Result<u64>{
 Ok(u64::from_le_bytes(switch_take(b,pos,8)?.try_into().unwrap()))
}
fn checkpoint_u16(b:&[u8],pos:&mut usize)->io::Result<u16>{
 Ok(u16::from_le_bytes(switch_take(b,pos,2)?.try_into().unwrap()))
}
fn checkpoint_load(b:&[u8],binding:&[u8;32])->io::Result<WidePredictor>{
 if b.len()<72{return Err(bad());}
 let (body,digest)=b.split_at(b.len()-32);
 if sha256(body).0!=digest{return Err(bad());}
 let mut pos=0usize;
 if switch_take(body,&mut pos,8)?!=b"IXSTATE1"||switch_take(body,&mut pos,32)?!=binding{return Err(bad());}
 let mut s=WidePredictor::new()?;
 s.prev=usize::try_from(checkpoint_u64(body,&mut pos)?).map_err(|_|bad())?;
 s.high=checkpoint_u64(body,&mut pos)?;
 if s.prev>=WIDE_CAP{return Err(bad());}
 for x in &mut s.gate{*x=checkpoint_u16(body,&mut pos)?;if !(1..=4095).contains(x){return Err(bad());}}
 for p in &mut s.pages{
  if switch_take(body,&mut pos,32)?!=p.base.prior.hash{return Err(bad());}
  p.base.prev=usize::try_from(checkpoint_u64(body,&mut pos)?).map_err(|_|bad())?;
  p.base.symbols=checkpoint_u64(body,&mut pos)?;
  p.prev2=usize::try_from(checkpoint_u64(body,&mut pos)?).map_err(|_|bad())?;
  p.symbols=checkpoint_u64(body,&mut pos)?;
  p.hits=checkpoint_u64(body,&mut pos)?;p.misses=checkpoint_u64(body,&mut pos)?;p.evictions=checkpoint_u64(body,&mut pos)?;
  if p.base.prev>=2048||p.prev2>=2048||p.base.symbols!=p.symbols||p.evictions>p.misses{return Err(bad());}
  for x in &mut p.base.p{*x=checkpoint_u16(body,&mut pos)?;if !(1..=4095).contains(x){return Err(bad());}}
  for x in &mut p.base.w{*x=checkpoint_u16(body,&mut pos)?;if *x>256{return Err(bad());}}
  for x in &mut p.gate{*x=checkpoint_u16(body,&mut pos)?;if *x>256{return Err(bad());}}
  for (i,c) in p.cells.iter_mut().enumerate(){
   c.tag=checkpoint_u64(body,&mut pos)?;c.p=checkpoint_u16(body,&mut pos)?;c.visits=checkpoint_u16(body,&mut pos)?;
   if !(1..=4095).contains(&c.p){return Err(bad());}
   if c.tag!=u64::MAX&&(c.tag>=1u64<<33||IxLearner::slot(c.tag)!=i){return Err(bad());}
  }
 }
 if pos!=body.len()||s.high!=s.pages[1].symbols{return Err(bad());}
 if checkpoint_body(&s,binding)!=body{return Err(bad());}
 Ok(s)
}
fn checkpoint_seq(phase:usize)->Vec<usize>{
 (0..8192usize).map(|j|match j%7{0=>0,1=>2047,2=>2048,3=>4095,_=>(j*7919+j/11+phase*97)%4096}).collect()
}
fn checkpoint_feed(s:&mut WidePredictor,ids:&[usize])->Vec<u8>{
 let mut e=OnlineEnc::new();for &x in ids{s.put(x,&mut e);}e.finish()
}
fn checkpoint_cli(mode:&str,path:&str)->io::Result<()>{
 // The synthetic catalog has fixed permanent identities 0..4095.
 let binding=sha256(b"synthetic-permanent-ids-0-through-4095").0;
 let first=checkpoint_seq(0);let second=checkpoint_seq(1);
 let mut s=WidePredictor::new()?;
 match mode{
  "checkpoint-freeze"=>{
   checkpoint_feed(&mut s,&first);let b=checkpoint_freeze(&s,&binding);
   std::fs::write(path,&b)?;
   println!("CHECKPOINT_FREEZE|bytes={}|state={}|sha256={}",b.len(),s.hash(),sha256(&b).hex());
  },
  "checkpoint-resume"=>{
   let b=std::fs::read(path)?;s=checkpoint_load(&b,&binding)?;
   let before=s.hash();let payload=checkpoint_feed(&mut s,&second);
   println!("CHECKPOINT_CONTINUE|before={before}|after={}|payload={}|bytes={}",s.hash(),sha256(&payload).hex(),payload.len());
  },
  "checkpoint-reference"=>{
   checkpoint_feed(&mut s,&first);let before=s.hash();let payload=checkpoint_feed(&mut s,&second);
   let mut dstate=WidePredictor::new()?;checkpoint_feed(&mut dstate,&first);
   let mut d=OnlineDec::new(&payload);for x in second{if dstate.get(&mut d)!=x{return Err(bad());}}
   if dstate.hash()!=s.hash(){return Err(bad());}
   println!("CHECKPOINT_CONTINUE|before={before}|after={}|payload={}|bytes={}",s.hash(),sha256(&payload).hex(),payload.len());
  },
  "checkpoint-negative"=>{
   let b=std::fs::read(path)?;let mut broken=b.clone();broken[100]^=1;
   if checkpoint_load(&broken,&binding).is_ok()||checkpoint_load(&b,&[0;32]).is_ok()||checkpoint_load(&b[..b.len()-1],&binding).is_ok(){return Err(bad());}
   println!("CHECKPOINT_NEGATIVE|corrupt=REJECT|wrong_binding=REJECT|truncated=REJECT");
  },
  _=>return Err(bad())
 }
 Ok(())
}
