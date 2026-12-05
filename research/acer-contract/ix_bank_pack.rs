// Exact prefix-layer transport of ordered ACERIX16 catalogs.
// Local/global identities and the IXAPP001 payload are unchanged.
const BANK_PACK_MAGIC:&[u8;8]=b"IXBNPK01";
type PackLayers=Vec<Vec<u8>>;
fn pack_layers(dict:&GlyphDict,b:&[u8])->io::Result<PackLayers>{
 let _=IxBank::load_bytes(dict,b)?;
 let depth=usize::from(u16::from_le_bytes(b[40..42].try_into().unwrap()));
 let mut pos=42+2*depth;let mut rows=Vec::new();
 for i in 0..depth{
  let count=usize::from(u16::from_le_bytes(b[42+2*i..44+2*i].try_into().unwrap()));
  let mut row=(count as u16).to_le_bytes().to_vec();row.extend(&b[pos..pos+4*count]);pos+=4*count;
  rows.push(row);
 }
 if pos!=b.len(){return Err(bad());}Ok(rows)
}
fn pack_bank(dict:&GlyphDict,rows:&PackLayers)->io::Result<Vec<u8>>{
 if rows.len()>16{return Err(bad());}
 let mut b=IX_MAGIC.to_vec();b.extend(dict.hash);b.extend((rows.len() as u16).to_le_bytes());
 for r in rows{b.extend(&r[..2]);}for r in rows{b.extend(&r[2..]);}
 let _=IxBank::load_bytes(dict,&b)?;Ok(b)
}
fn pack_encode(dict:&GlyphDict,banks:&[Vec<u8>])->io::Result<Vec<u8>>{
 if banks.is_empty()||banks.len()>32{return Err(bad());}
 let mut out=BANK_PACK_MAGIC.to_vec();out.extend(dict.hash);out.push(banks.len() as u8);
 let mut prev:Vec<PackLayers>=Vec::new();
 for b in banks{
  let rows=pack_layers(dict,b)?;
  let mut best=(0usize,255u8,0usize);
  for (i,old) in prev.iter().enumerate(){
   let n=old.iter().zip(&rows).take_while(|(a,b)|a==b).count();
   let bytes=rows[..n].iter().map(Vec::len).sum::<usize>();
   if bytes>best.0{best=(bytes,i as u8,n);}
  }
  out.extend([best.1,best.2 as u8,(rows.len()-best.2) as u8]);
  for r in &rows[best.2..]{out.extend(r);}
  prev.push(rows);
 }
 out.extend(sha256(&out).0);Ok(out)
}
fn pack_decode(dict:&GlyphDict,b:&[u8])->io::Result<Vec<Vec<u8>>>{
 if b.len()<76||b.len()>140_000||&b[..8]!=BANK_PACK_MAGIC||b[8..40]!=dict.hash{return Err(bad());}
 let end=b.len()-32;if sha256(&b[..end]).0!=b[end..]{return Err(bad());}
 let data=&b[..end];let count=usize::from(data[40]);if count==0||count>32{return Err(bad());}
 let mut pos=41;let mut prev:Vec<PackLayers>=Vec::new();let mut banks=Vec::new();
 for i in 0..count{
  let h=switch_take(data,&mut pos,3)?;let (p,n,s)=(usize::from(h[0]),usize::from(h[1]),usize::from(h[2]));
  if n+s>16{return Err(bad());}
  let mut rows=if p==255{if n!=0{return Err(bad());}Vec::new()}else{
   if p>=i||n==0||n>prev[p].len(){return Err(bad());}prev[p][..n].to_vec()
  };
  for _ in 0..s{
   let h=switch_take(data,&mut pos,2)?;let c=usize::from(u16::from_le_bytes(h.try_into().unwrap()));
   if c==0||c>512{return Err(bad());}
   let mut r=h.to_vec();r.extend(switch_take(data,&mut pos,4*c)?);rows.push(r);
  }
  banks.push(pack_bank(dict,&rows)?);prev.push(rows);
 }
 if pos!=end||pack_encode(dict,&banks)?!=b{return Err(bad());}
 Ok(banks)
}
fn pack_cli(dict:&GlyphDict,paths:&[String])->io::Result<()>{
 let banks=paths.iter().map(std::fs::read).collect::<io::Result<Vec<_>>>()?;
 let b=pack_encode(dict,&banks)?;if pack_decode(dict,&b)?!=banks{return Err(bad());}
 io::stdout().write_all(&b)?;Ok(())
}
fn unpack_cli(dict:&GlyphDict,path:&str,dest:&str)->io::Result<()>{
 let b=std::fs::read(path)?;let banks=pack_decode(dict,&b)?;
 let root=std::path::Path::new(dest);std::fs::create_dir(root)?;
 for (i,bank) in banks.iter().enumerate(){std::fs::write(root.join(format!("bank-{i:02}.bin")),bank)?;}
 Ok(())
}
