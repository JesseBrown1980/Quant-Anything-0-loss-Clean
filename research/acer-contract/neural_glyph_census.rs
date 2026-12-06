// Full corpus census for append-only additions to the original last layer.
// Preserve the existing 1040 identities and enforce the last-layer input bound.
fn neural_glyph_census(glyph:&str,bank_path:&str,input:&str)->io::Result<()>{
 use std::collections::HashMap;
 let mut dict=GlyphDict::load(glyph)?;let bank=IxBank::load(&dict,bank_path)?;
 let last=bank.levels.last().ok_or_else(bad)?;
 let bound=bank.exp.len()-last.len();
 let mut counts=HashMap::<(u16,u16),u64>::new();
 let mut r=std::io::BufReader::new(std::fs::File::open(input)?);
 let mut b=vec![0u8;W];let mut raw=0u64;let mut frames=0u64;
 loop{
  let n=read_block(&mut r,&mut b)?;if n==0{break;}
  let ids=bank.tokenize(&mut dict,&b[..n]);
  for p in ids.windows(2){
   if usize::from(p[0])<bound&&usize::from(p[1])<bound{*counts.entry((p[0],p[1])).or_default()+=1;}
  }
  raw+=n as u64;frames+=1;
 }
 assert_eq!(raw,1_000_000_000);
 let mut rows=counts.into_iter().filter(|&((a,b),n)|{
  if n<8{return false;}
  let mut v=bank.exp[usize::from(a)].clone();v.extend_from_slice(&bank.exp[usize::from(b)]);
  v.len()<=160&&!bank.exp.contains(&v)
 }).collect::<Vec<_>>();
 rows.sort_unstable_by_key(|&(p,n)|(std::cmp::Reverse(n),p));rows.truncate(81);
 assert!(rows.len()>=4);
 let hex=|v:&[u8]|v.iter().map(|x|format!("{x:02x}")).collect::<String>();
 for ((a,b),n) in rows{println!("{a} {b} {n} {} {}",hex(&bank.exp[usize::from(a)]),hex(&bank.exp[usize::from(b)]));}
 eprintln!("NEURAL_GLYPH_CENSUS|status=PASS|raw={raw}|frames={frames}|input_bound={bound}|original_ids={}|json=0",bank.exp.len());
 Ok(())
}
