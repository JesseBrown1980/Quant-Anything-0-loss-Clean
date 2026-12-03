// Encoder-only routing proxies. Original IX archive and decoder remain intact.
fn route_log_q8(n:u64)->u64{
 assert!(n>0&&n<=1_000_000);
 let k=63-n.leading_zeros();
 let mut z=n<<(24-k);
 let mut r=u64::from(k)*256;
 for bit in (0..8).rev(){
  z=(z*z)>>24;
  if z>=1<<25{z>>=1;r+=1<<bit;}
 }
 r
}
fn route_entropy(counts:&[u64])->u64{
 let total:u64=counts.iter().sum();
 if total==0{return 0;}
 let l=route_log_q8(total);
 counts.iter().filter(|&&n|n>0).map(|&n|n*(l-route_log_q8(n))).sum()
}
fn ix_route(dict:&mut GlyphDict,path:&str,paths:&[String])->io::Result<()>{
 let raw=std::fs::read(path)?;
 if raw.is_empty()||raw.len()>1_000_000||paths.is_empty()||paths.len()>32{return Err(bad());}
 let frames=raw.chunks(W).map(|f|dict.tokenize(f)).collect::<Vec<_>>();
 let base_count:usize=frames.iter().map(Vec::len).sum();
 println!("IX_ROUTE|source_sha256={}|base_tokens={base_count}|frames={}|banks={}|tokenizations={}",sha256(&raw).hex(),frames.len(),paths.len(),frames.len());
 for (i,path) in paths.iter().enumerate(){
  let bank=IxBank::load(dict,path)?;
  let mut hist=vec![0u64;IX_CAP];
  let mut transitions:HashMap<(u16,u16),u64>=HashMap::new();
  let mut totals=vec![0u64;IX_CAP+1];
  let mut token_count=0usize;
  for (f,original) in frames.iter().zip(raw.chunks(W)){
   let a=IxBank::replace(f,&bank.levels[0]);let z=IxBank::replace(&a,&bank.levels[1]);
   let mut back=Vec::with_capacity(original.len());let mut prev=IX_CAP as u16;
   for id in z{
    back.extend_from_slice(&bank.exp[usize::from(id)]);
    hist[usize::from(id)]+=1;totals[usize::from(prev)]+=1;
    *transitions.entry((prev,id)).or_insert(0)+=1;
    prev=id;token_count+=1;
   }
   if back!=original{return Err(bad());}
  }
  let conditional:u64=transitions.iter().map(|(&(p,_),&n)|n*(route_log_q8(totals[usize::from(p)])-route_log_q8(n))).sum();
  let overhead=(72+44*frames.len()) as u64+std::fs::metadata(path)?.len();
  let unigram=overhead+route_entropy(&hist).div_ceil(2048);
  let bigram=overhead+conditional.div_ceil(2048);
  println!("ROUTE_BANK|index={i}|bank_sha256={}|tokens={token_count}|unigram_proxy={unigram}|bigram_proxy={bigram}|inverse=EXACT",sha256(&std::fs::read(path)?).hex());
 }
 Ok(())
}
