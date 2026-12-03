// Bounded discovery from original frame-local glyph tokenizer.
// The output is a proposal inventory, not a decoder dependency.
fn ix_discover(dict:&mut GlyphDict,path:&str)->io::Result<()>{
 let raw=std::fs::read(path)?;
 if raw.is_empty()||raw.len()>1_000_000{return Err(bad());}
 let mut counts:HashMap<(u16,u16),u64>=HashMap::new();
 let mut tokens=0u64;
 for frame in raw.chunks(W){
  let ids=dict.tokenize(frame);
  let mut back=Vec::new();
  for &id in &ids{back.extend_from_slice(&dict.exp[usize::from(id)]);}
  if back!=frame{return Err(bad());}
  tokens+=ids.len() as u64;
  for p in ids.windows(2){
   let a=usize::from(p[0]);let b=usize::from(p[1]);
   if dict.exp[a].len()+dict.exp[b].len()<=160{
    *counts.entry((p[0],p[1])).or_insert(0)+=1;
   }
  }
 }
 let mut rows=counts.into_iter().collect::<Vec<_>>();
 rows.sort_unstable_by_key(|&(p,n)|(Reverse(n),p));
 println!("IX_DISCOVER|source_bytes={}|source_sha256={}|dict_sha256={}|tokens={tokens}|pairs={}|inverse=EXACT",raw.len(),sha256(&raw).hex(),sha256(&std::fs::read(std::env::args().nth(2).unwrap())?).hex(),rows.len());
 for ((a,b),n) in rows{println!("{a} {b} {n}");}
 Ok(())
}
