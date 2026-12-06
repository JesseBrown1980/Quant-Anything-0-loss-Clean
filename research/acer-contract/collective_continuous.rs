// Appended only to pinned CIPC16 generated ix-warm-play.rs.
// Preserve IXWARM01 header, frame format, tokenizer and predictor equations.
// Stream one complete body, retaining one adaptive state, with bounded body buffers.
fn cont_hash(path:&str)->io::Result<(u64,String)>{
 let mut f=std::fs::File::open(path)?;
 let mut h=room_core::Sha256::new();let mut n=0u64;let mut b=vec![0u8;W];
 loop{let k=f.read(&mut b)?;if k==0{break;}h.update(&b[..k]);n=n.checked_add(k as u64).ok_or_else(bad)?;}
 Ok((n,h.hex()))
}
fn cont_take<const N:usize>(f:&mut impl Read)->io::Result<[u8;N]>{let mut b=[0;N];f.read_exact(&mut b)?;Ok(b)}
fn cont_u32(f:&mut impl Read)->io::Result<usize>{Ok(u32::from_le_bytes(cont_take(f)?) as usize)}
fn cont_unhex(s:&str)->io::Result<[u8;32]>{
 if s.len()!=64||!s.is_ascii(){return Err(bad());}
 let mut b=[0;32];for (i,x) in b.iter_mut().enumerate(){*x=u8::from_str_radix(&s[2*i..2*i+2],16).map_err(|_|bad())?;}Ok(b)
}
fn cont_enc(s:&mut WidePredictor,dict:&mut GlyphDict,bank:&IxBank,input:&str,out:&mut impl Write,binding:&[u8;32])->io::Result<u64>{
 let (n,expected)=cont_hash(input)?;if n==0||n>u64::from(u32::MAX){return Err(bad());}
 let mut f=std::fs::File::open(input)?;
 out.write_all(b"IXWARM01")?;out.write_all(binding)?;out.write_all(s.hash().as_bytes())?;
 out.write_all(&(n as u32).to_le_bytes())?;out.write_all(&cont_unhex(&expected)?)?;
 let mut remaining=n;let mut h=room_core::Sha256::new();let mut b=vec![0u8;W];
 while remaining>0{
  let len=remaining.min(W as u64) as usize;let frame=&mut b[..len];f.read_exact(frame)?;h.update(frame);
  let ids=bank.tokenize(dict,frame).iter().map(|&x|usize::from(x)).collect::<Vec<_>>();
  let mut back=Vec::new();for &x in &ids{back.extend_from_slice(&bank.exp[x]);}if back!=frame{return Err(bad());}
  let payload=checkpoint_feed(s,&ids);
  for z in [len,ids.len(),payload.len()]{out.write_all(&(z as u32).to_le_bytes())?;}
  out.write_all(&sha256(frame).0)?;out.write_all(&payload)?;remaining-=len as u64;
 }
 if f.read(&mut [0;1])?!=0||h.hex()!=expected{return Err(bad());}Ok(n)
}
fn cont_dec(s:&mut WidePredictor,bank:&IxBank,input:&str,out:&mut impl Write,binding:&[u8;32])->io::Result<u64>{
 let mut f=std::fs::File::open(input)?;
 if &cont_take::<8>(&mut f)?!=b"IXWARM01"||&cont_take::<32>(&mut f)?!=binding||cont_take::<64>(&mut f)?!=s.hash().as_bytes(){return Err(bad());}
 let n=cont_u32(&mut f)?;if n==0{return Err(bad());}
 let target=cont_take::<32>(&mut f)?;let mut h=room_core::Sha256::new();let mut remaining=n;
 while remaining>0{
  let len=cont_u32(&mut f)?;let count=cont_u32(&mut f)?;let size=cont_u32(&mut f)?;
  if len!=remaining.min(W)||count==0||count>len||size<4||size>12*len+16{return Err(bad());}
  let expected=cont_take::<32>(&mut f)?;let mut payload=vec![0;size];f.read_exact(&mut payload)?;
  let mut d=OnlineDec::new(&payload);let mut raw=Vec::with_capacity(len);
  for _ in 0..count{let x=s.get(&mut d);if x>=bank.exp.len()||raw.len()+bank.exp[x].len()>len{return Err(bad());}raw.extend_from_slice(&bank.exp[x]);}
  if raw.len()!=len||sha256(&raw).0!=expected{return Err(bad());}h.update(&raw);out.write_all(&raw)?;remaining-=len;
 }
 if f.read(&mut [0;1])?!=0||cont_unhex(&h.hex())?!=target{return Err(bad());}Ok(n as u64)
}
fn cont_cli(mode:&str,glyph:&str,bank_path:&str,input:&str,output:&str)->io::Result<()>{
 let mut dict=GlyphDict::load(glyph)?;let bank=IxBank::load(&dict,bank_path)?;let binding=real_binding(&dict,&bank);
 let mut s=WidePredictor::new()?;let before=s.hash();
 let mut out=std::fs::OpenOptions::new().write(true).create_new(true).open(output)?;
 let r=match mode{
  "continuous-encode"=>cont_enc(&mut s,&mut dict,&bank,input,&mut out,&binding),
  "continuous-decode"=>cont_dec(&mut s,&bank,input,&mut out,&binding),
  _=>Err(bad())
 };
 let n=match r{Ok(n)=>{out.flush()?;n},Err(e)=>{drop(out);let _=std::fs::remove_file(output);return Err(e)}};
 eprintln!("REAL_STATE|before={before}|after={}",s.hash());
 println!("CONTINUOUS|status=PASS|bytes={n}|predictor_initializations=1");Ok(())
}
