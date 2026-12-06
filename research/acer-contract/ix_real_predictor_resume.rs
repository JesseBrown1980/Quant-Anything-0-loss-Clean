// Real-source checkpoint continuation, fixed authenticated catalog.
// A new format binds the starting adaptive state and validates each frame.
fn real_binding(dict:&GlyphDict,bank:&IxBank)->[u8;32]{
 let mut b=dict.hash.to_vec();b.extend(bank.hash);sha256(&b).0
}
fn real_read()->io::Result<Vec<u8>>{
 let mut b=Vec::new();io::stdin().take(16_000_001).read_to_end(&mut b)?;
 if b.is_empty()||b.len()>16_000_000{return Err(bad());}Ok(b)
}
fn real_warm(s:&mut WidePredictor,dict:&mut GlyphDict,bank:&IxBank,b:&[u8]){
 for f in b.chunks(W){
  let ids=bank.tokenize(dict,f).iter().map(|&x|usize::from(x)).collect::<Vec<_>>();
  let _=checkpoint_feed(s,&ids);
 }
}
fn real_encode(s:&mut WidePredictor,dict:&mut GlyphDict,bank:&IxBank,b:&[u8],binding:&[u8;32])->io::Result<Vec<u8>>{
 let mut out=b"IXWARM01".to_vec();out.extend(binding);out.extend(s.hash().as_bytes());
 out.extend((b.len() as u32).to_le_bytes());out.extend(sha256(b).0);
 for f in b.chunks(W){
  let ids=bank.tokenize(dict,f).iter().map(|&x|usize::from(x)).collect::<Vec<_>>();
  let mut back=Vec::new();for &x in &ids{back.extend_from_slice(&bank.exp[x]);}if back!=f{return Err(bad());}
  let payload=checkpoint_feed(s,&ids);
  for n in [f.len(),ids.len(),payload.len()]{out.extend((n as u32).to_le_bytes());}
  out.extend(sha256(f).0);out.extend(payload);
 }
 Ok(out)
}
fn real_decode(s:&mut WidePredictor,bank:&IxBank,b:&[u8],binding:&[u8;32])->io::Result<Vec<u8>>{
 let mut pos=0usize;
 if switch_take(b,&mut pos,8)?!=b"IXWARM01"||switch_take(b,&mut pos,32)?!=binding||
 switch_take(b,&mut pos,64)?!=s.hash().as_bytes(){return Err(bad());}
 let n=switch_u32(switch_take(b,&mut pos,4)?);
 if n==0||n>16_000_000{return Err(bad());}
 let target=switch_take(b,&mut pos,32)?;
 let mut out=Vec::with_capacity(n);
 while out.len()<n{
  let len=switch_u32(switch_take(b,&mut pos,4)?);
  let count=switch_u32(switch_take(b,&mut pos,4)?);
  let size=switch_u32(switch_take(b,&mut pos,4)?);
  if len!=(n-out.len()).min(W)||count==0||count>len||size<4||size>12*len+16{return Err(bad());}
  let h=switch_take(b,&mut pos,32)?;
  let mut d=OnlineDec::new(switch_take(b,&mut pos,size)?);
  let mut raw=Vec::with_capacity(len);
  for _ in 0..count{
   let x=s.get(&mut d);if x>=bank.exp.len()||raw.len()+bank.exp[x].len()>len{return Err(bad());}
   raw.extend_from_slice(&bank.exp[x]);
  }
  if raw.len()!=len||sha256(&raw).0!=h{return Err(bad());}out.extend(raw);
 }
 if pos!=b.len()||sha256(&out).0!=target{return Err(bad());}Ok(out)
}
fn real_cli(mode:&str,glyph:&str,bank_path:&str,state_path:&str)->io::Result<()>{
 let mut dict=GlyphDict::load(glyph)?;let bank=IxBank::load(&dict,bank_path)?;
 let binding=real_binding(&dict,&bank);
 let input=real_read()?;
 let mut s=WidePredictor::new()?;
 match mode{
  "real-freeze"=>{
   real_warm(&mut s,&mut dict,&bank,&input);
   let b=checkpoint_freeze(&s,&binding);std::fs::write(state_path,&b)?;
   println!("REAL_FREEZE|bytes={}|state={}|sha256={}",b.len(),s.hash(),sha256(&b).hex());
  },
  "real-reference"|"real-encode"|"real-decode"=>{
   if mode=="real-reference"{
    let train=std::fs::read(state_path)?;
    if train.is_empty()||train.len()>16_000_000{return Err(bad());}
    real_warm(&mut s,&mut dict,&bank,&train);
   }else if state_path!="cold"{s=checkpoint_load(&std::fs::read(state_path)?,&binding)?;}
   let before=s.hash();
   let out=if mode=="real-decode"{real_decode(&mut s,&bank,&input,&binding)?}else{real_encode(&mut s,&mut dict,&bank,&input,&binding)?};
   io::stdout().write_all(&out)?;
   eprintln!("REAL_STATE|before={before}|after={}",s.hash());
  },
  _=>return Err(bad())
 }
 Ok(())
}
