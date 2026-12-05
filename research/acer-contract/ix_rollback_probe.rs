// First-write undo journal for the accepted IxLearner.
// Prior and immutable dimensions are never modified by put().
fn ix_rollback_trial(state:&mut IxLearner,ids:&[usize])->io::Result<(Vec<u8>,usize,usize,usize)>{
 if ids.iter().any(|&x|x>=2048){return Err(bad());}
 let before=state.hash();
 let saved=(state.prev2,state.base.prev,state.symbols,state.base.symbols,state.hits,state.misses,state.evictions);
 let mut probabilities:HashMap<usize,(u16,u16)>=HashMap::new();
 let mut cells:HashMap<usize,Cell>=HashMap::new();
 let mut gates:HashMap<usize,u16>=HashMap::new();
 let mut e=OnlineEnc::new();
 for &x in ids{
  let mut node=1usize;
  for depth in 0..11{
   let i=state.base.prev*state.base.n+node;
   let tag=((state.prev2 as u64)<<22)|((state.base.prev as u64)<<11)|node as u64;
   let slot=IxLearner::slot(tag);
   let g=state.base.prev*11+depth;
   probabilities.entry(i).or_insert_with(||(state.base.p[i],state.base.w[i]));
   cells.entry(slot).or_insert(state.cells[slot]);
   gates.entry(g).or_insert(state.gate[g]);
   let bit=((x>>(10-depth))&1) as u8;
   let t=state.predict(node,depth);
   if (t.0,t.4,t.5)!=(i,slot,g){return Err(bad());}
   e.bit(t.7 as u16,bit);state.learn(t,bit);
   node=node*2+usize::from(bit);
  }
  state.finish_symbol(x);
 }
 let payload=e.finish();
 let counts=(probabilities.len(),cells.len(),gates.len());
 for (i,(p,w)) in probabilities{state.base.p[i]=p;state.base.w[i]=w;}
 for (i,c) in cells{state.cells[i]=c;}
 for (i,g) in gates{state.gate[i]=g;}
 (state.prev2,state.base.prev,state.symbols,state.base.symbols,state.hits,state.misses,state.evictions)=saved;
 if state.hash()!=before{return Err(bad());}
 Ok((payload,counts.0,counts.1,counts.2))
}
// Deliberately warm non-base symbols as well as base symbols. Exercise
// collisions by revisiting many distinct order-two tags, repeated writes,
// an empty trial, and multiple overlapping trials from the same state.
fn ix_rollback_selftest()->io::Result<()>{
 let mut state=switch_new()?;
 let mut warm=OnlineEnc::new();
 for j in 0..8192usize{state.put((j*7919+j/17)%1080,&mut warm);}
 let before=state.hash();
 if ix_rollback_trial(&mut state,&[0,2048]).is_ok()||state.hash()!=before{return Err(bad());}
 for n in [0usize,1,27,243,2187,19683]{
  let ids=(0..n).map(|j|(j*31337+j/9+1024)%1080).collect::<Vec<_>>();
  let mut reference=state.clone();let mut e=OnlineEnc::new();
  for &x in &ids{reference.put(x,&mut e);}
  let expected=e.finish();
  let (actual,p,c,g)=ix_rollback_trial(&mut state,&ids)?;
  if actual!=expected||state.hash()!=before||p>11*n||c>11*n||g>11*n{return Err(bad());}
  eprintln!("ROLLBACK_SELFTEST|symbols={n}|probabilities={p}|cells={c}|gates={g}|payload_sha256={}|status=PASS",sha256(&actual).hex());
 }
 Ok(())
}
