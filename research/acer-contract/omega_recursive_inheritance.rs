// Recursive inheritance of original frozen glyph functions, without renumbering.
// Each ordered pair inherits the already-authenticated prefix of its catalog.
// Only residual operand addresses are serialized. The second representation
// can inherit the immediately previous left operand. Both are exact.
const INHERIT_MAGIC:&[u8;8]=b"TRIMIN01";
fn inherit_width(bound:usize)->usize{usize::BITS as usize-(bound-1).leading_zeros() as usize}
fn inherit_layout(b:&[u8])->io::Result<(u8,usize,Vec<usize>)>{
 if b.len()==3080&&&b[..8]==b"ACERGM01"{return Ok((0,8,(256..1024).collect()));}
 if b.len()<42||&b[..8]!=b"ACERIX16"{return Err(bad());}
 let depth=usize::from(u16::from_le_bytes([b[40],b[41]]));
 if depth>16||b.len()<42+2*depth{return Err(bad());}
 let head=42+2*depth;let mut bound=1024usize;let mut bounds=Vec::new();
 for c in b[42..head].chunks_exact(2){
  let n=usize::from(u16::from_le_bytes([c[0],c[1]]));
  if n==0||n>512||bound+n>2048{return Err(bad());}
  bounds.extend(std::iter::repeat(bound).take(n));bound+=n;
 }
 if b.len()!=head+4*bounds.len(){return Err(bad());}
 Ok((1,head,bounds))
}
fn inherit_put(out:&mut Vec<u8>,pos:&mut usize,x:usize,w:usize){
 for i in 0..w{if *pos%8==0{out.push(0);}let j=out.len()-1;out[j]|=(((x>>i)&1) as u8)<<(*pos%8);*pos+=1;}
}
fn inherit_get(b:&[u8],pos:&mut usize,w:usize)->io::Result<usize>{
 let mut v=0usize;for i in 0..w{let x=*b.get(*pos/8).ok_or_else(bad)?;v|=usize::from((x>>(*pos%8))&1)<<i;*pos+=1;}Ok(v)
}
fn inherit_pack(b:&[u8],method:u8)->io::Result<Vec<u8>>{
 if method>1{return Err(bad());}
 let(kind,head,bounds)=inherit_layout(b)?;
 let mut out=INHERIT_MAGIC.to_vec();out.extend([kind,method]);
 if kind==1{out.extend_from_slice(&b[8..head]);}
 let mut pos=0;let mut prev=None;let mut payload=Vec::new();
 for (c,bound) in b[head..].chunks_exact(4).zip(bounds){
  let a=usize::from(u16::from_le_bytes([c[0],c[1]]));let z=usize::from(u16::from_le_bytes([c[2],c[3]]));
  if a>=bound||z>=bound{return Err(bad());}
  let w=inherit_width(bound);
  let same=prev==Some(a);
  if method==1{inherit_put(&mut payload,&mut pos,usize::from(same),1);}
  if method==0||!same{inherit_put(&mut payload,&mut pos,a,w);}
  inherit_put(&mut payload,&mut pos,z,w);prev=Some(a);
 }
 out.extend(payload);Ok(out)
}
fn inherit_expand(b:&[u8])->io::Result<Vec<u8>>{
 if !b.starts_with(INHERIT_MAGIC){return Ok(b.to_vec());}
 if b.len()<10||b[8]>1||b[9]>1{return Err(bad());}
 let kind=b[8];let method=b[9];
 let(mut raw,bounds,start)=if kind==0{(b"ACERGM01".to_vec(),(256..1024).collect::<Vec<_>>(),10)}
 else{
  if b.len()<44{return Err(bad());}
  let depth=usize::from(u16::from_le_bytes([b[42],b[43]]));let end=44+2*depth;
  if depth>16||b.len()<end{return Err(bad());}
  let mut bound=1024usize;let mut bounds=Vec::new();
  for c in b[44..end].chunks_exact(2){
   let n=usize::from(u16::from_le_bytes([c[0],c[1]]));
   if n==0||n>512||bound+n>2048{return Err(bad());}
   bounds.extend(std::iter::repeat(bound).take(n));bound+=n;
  }
  let mut raw=b"ACERIX16".to_vec();raw.extend_from_slice(&b[10..end]);(raw,bounds,end)
 };
 let payload=&b[start..];let mut pos=0usize;let mut prev=None;
 for bound in bounds{
  let w=inherit_width(bound);
  let same=method==1&&inherit_get(payload,&mut pos,1)?==1;
  let a=if same{prev.ok_or_else(bad)?}else{inherit_get(payload,&mut pos,w)?};
  let z=inherit_get(payload,&mut pos,w)?;
  if a>=bound||z>=bound{return Err(bad());}
  raw.extend_from_slice(&(a as u16).to_le_bytes());raw.extend_from_slice(&(z as u16).to_le_bytes());prev=Some(a);
 }
 if (pos+7)/8!=payload.len()||pos%8!=0&&payload.last().copied().unwrap_or(0)>>(pos%8)!=0{return Err(bad());}
 // Require the one canonical encoding for this method, not merely same expansion.
 if inherit_pack(&raw,method)?!=b{return Err(bad());}
 Ok(raw)
}
fn inherit_cli(mode:&str,input:&str,output:&str)->io::Result<()>{
 let raw=std::fs::read(input)?;
 let out=if mode=="inherit-pack"{
  let a=inherit_pack(&raw,0)?;let b=inherit_pack(&raw,1)?;
  assert_eq!(inherit_expand(&a)?,raw);assert_eq!(inherit_expand(&b)?,raw);
  let best=[raw.clone(),a.clone(),b.clone()].into_iter().min_by_key(Vec::len).ok_or_else(bad)?;
  println!("INHERIT_BANK|original={}|bounded_rank={}|left_inheritance={}|selected={}|json=0",raw.len(),a.len(),b.len(),best.len());
  // Reject a truncated and an appended compact packet, independently.
  for v in [&a,&b]{assert!(inherit_expand(&v[..v.len()-1]).is_err());let mut x=v.clone();x.push(0);assert!(inherit_expand(&x).is_err());}
  best
 }else if mode=="inherit-unpack"{inherit_expand(&raw)?}else{return Err(bad());};
 std::fs::write(output,out)?;Ok(())
}
