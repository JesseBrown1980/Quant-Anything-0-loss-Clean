// Bounded first-write bitmaps and reusable undo vectors. No hash-table
// lookup is needed for each mutated predictor entry. Full-state audit
// at the selection boundary is still mandatory in the integration test.
struct IxBitmapJournal {
 p_seen:Vec<u64>,c_seen:Vec<u64>,g_seen:Vec<u64>,
 p:Vec<(usize,u16,u16)>,c:Vec<(usize,Cell)>,g:Vec<(usize,u16)>
}
impl IxBitmapJournal{
 fn new(s:&IxLearner)->Self{
  Self{p_seen:vec![0;s.base.p.len().div_ceil(64)],
       c_seen:vec![0;s.cells.len().div_ceil(64)],
       g_seen:vec![0;s.gate.len().div_ceil(64)],
       p:Vec::new(),c:Vec::new(),g:Vec::new()}
 }
 fn mark(bits:&mut [u64],i:usize)->bool{
  let word=&mut bits[i/64];let mask=1u64<<(i%64);
  let fresh=*word&mask==0;*word|=mask;fresh
 }
 fn unmark(bits:&mut [u64],i:usize){
  bits[i/64]&=!(1u64<<(i%64));
 }
 fn record(&mut self,s:&IxLearner,i:usize,c:usize,g:usize){
  if Self::mark(&mut self.p_seen,i){self.p.push((i,s.base.p[i],s.base.w[i]));}
  if Self::mark(&mut self.c_seen,c){self.c.push((c,s.cells[c]));}
  if Self::mark(&mut self.g_seen,g){self.g.push((g,s.gate[g]));}
 }
 fn counts(&self)->(usize,usize,usize){(self.p.len(),self.c.len(),self.g.len())}
 fn reserved_bytes(&self)->usize{
  (self.p_seen.capacity()+self.c_seen.capacity()+self.g_seen.capacity())*std::mem::size_of::<u64>()+
  self.p.capacity()*std::mem::size_of::<(usize,u16,u16)>()+
  self.c.capacity()*std::mem::size_of::<(usize,Cell)>()+
  self.g.capacity()*std::mem::size_of::<(usize,u16)>()
 }
 fn restore(&mut self,s:&mut IxLearner){
  while let Some((i,p,w))=self.p.pop(){s.base.p[i]=p;s.base.w[i]=w;Self::unmark(&mut self.p_seen,i);}
  while let Some((i,c))=self.c.pop(){s.cells[i]=c;Self::unmark(&mut self.c_seen,i);}
  while let Some((i,g))=self.g.pop(){s.gate[i]=g;Self::unmark(&mut self.g_seen,i);}
 }
 fn empty(&self)->bool{self.p.is_empty()&&self.c.is_empty()&&self.g.is_empty()}
}
fn ix_bitmap_trial(state:&mut IxLearner,ids:&[usize],journal:&mut IxBitmapJournal)->io::Result<(Vec<u8>,usize,usize,usize)>{
 if !journal.empty()||ids.iter().any(|&x|x>=2048){return Err(bad());}
 let saved=(state.prev2,state.base.prev,state.symbols,state.base.symbols,state.hits,state.misses,state.evictions);
 let mut e=OnlineEnc::new();
 for &x in ids{
  let mut node=1usize;
  for depth in 0..11{
   let i=state.base.prev*state.base.n+node;
   let tag=((state.prev2 as u64)<<22)|((state.base.prev as u64)<<11)|node as u64;
   let slot=IxLearner::slot(tag);let g=state.base.prev*11+depth;
   journal.record(state,i,slot,g);
   let bit=((x>>(10-depth))&1) as u8;
   let t=state.predict(node,depth);
   // This is an invariant of the pinned predictor. Failure aborts encoding.
   if (t.0,t.4,t.5)!=(i,slot,g){return Err(bad());}
   e.bit(t.7 as u16,bit);state.learn(t,bit);
   node=node*2+usize::from(bit);
  }
  state.finish_symbol(x);
 }
 let payload=e.finish();let (p,c,g)=journal.counts();
 journal.restore(state);
 (state.prev2,state.base.prev,state.symbols,state.base.symbols,state.hits,state.misses,state.evictions)=saved;
 if !journal.empty(){return Err(bad());}
 Ok((payload,p,c,g))
}
fn ix_bitmap_selftest()->io::Result<()>{
 let mut state=switch_new()?;let mut warm=OnlineEnc::new();
 for j in 0..8192usize{state.put((j*7919+j/17)%1080,&mut warm);}
 let before=state.hash();let mut journal=IxBitmapJournal::new(&state);
 if ix_bitmap_trial(&mut state,&[0,2048],&mut journal).is_ok()||state.hash()!=before{return Err(bad());}
 for n in [0usize,1,27,243,2187,19683,243,0]{
  let ids=(0..n).map(|j|(j*31337+j/9+1024)%1080).collect::<Vec<_>>();
  let (expected,p,c,g)=ix_rollback_trial(&mut state,&ids)?;
  let (actual,pp,cc,gg)=ix_bitmap_trial(&mut state,&ids,&mut journal)?;
  if actual!=expected||(p,c,g)!=(pp,cc,gg)||state.hash()!=before||
      journal.p_seen.iter().chain(&journal.c_seen).chain(&journal.g_seen).any(|&v|v!=0){return Err(bad());}
  eprintln!("ROLLBACK_SELFTEST|symbols={n}|probabilities={p}|cells={c}|gates={g}|payload_sha256={}|status=PASS",sha256(&actual).hex());
 }
 // Boundary audit detects a planted change even if journal vectors are empty.
 let old=state.gate[0];state.gate[0]=old^1;
 if state.hash()==before{return Err(bad());}
 state.gate[0]=old;
 if state.hash()!=before{return Err(bad());}
 Ok(())
}
