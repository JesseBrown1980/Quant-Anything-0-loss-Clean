// Warm once on bank zero, then evaluate every candidate from the same
// predictor and canonical global library. Trial range frames restart,
// predictor memory does not. No trial state is serialized.
fn ix_learning_trials(dict:&mut GlyphDict,lib:&SwitchLibrary,bitmap:bool)->io::Result<()>{
 let mut input=Vec::new();
 io::stdin().take((3*W+1) as u64).read_to_end(&mut input)?;
 if input.len()!=3*W||lib.banks.is_empty()||lib.banks.len()>5{return Err(bad());}
 let mut state=switch_new()?;
 for b in input[..2*W].chunks(W){
  let mut e=OnlineEnc::new();let mut back=Vec::new();
  for x in lib.banks[0].tokenize(dict,b){
   let id=lib.maps[0][usize::from(x)];
   state.put(id,&mut e);back.extend_from_slice(&lib.exp[id]);
  }
  if back!=b{return Err(bad());}let _=e.finish();
 }
 let before=state.hash();
 let b=&input[2*W..];
 let base=dict.tokenize(b);
 let mut journal=if bitmap{Some(IxBitmapJournal::new(&state))}else{None};
 let mut cache:HashMap<Vec<usize>,(usize,String)>=HashMap::new();
 let mut calls=0;let mut hits=0;let mut peak=0;
 for k in 0..lib.banks.len(){
  let mut local=base.clone();
  for level in &lib.banks[k].levels{local=IxBank::replace(&local,level);}
  let ids=local.iter().map(|&x|lib.maps[k][usize::from(x)]).collect::<Vec<_>>();
  let mut back=Vec::new();for &x in &ids{back.extend_from_slice(&lib.exp[x]);}
  if back!=b{return Err(bad());}
  let (cost,digest)=if bitmap&&cache.contains_key(&ids){
   hits+=1;cache[&ids].clone()
  }else{
   let payload=if let Some(j)=journal.as_mut(){
    let (p,_,_,_)=ix_bitmap_trial(&mut state,&ids,j)?;
    peak=peak.max(j.reserved_bytes());p
   }else{
    let mut copy=state.clone();let mut e=OnlineEnc::new();
    for &x in &ids{copy.put(x,&mut e);}e.finish()
   };
   let v=(payload.len(),sha256(&payload).hex());calls+=1;
   if bitmap{cache.insert(ids,v.clone());}v
  };
  println!("LEARN_TRIAL|bank={k}|cost={cost}|payload_sha256={digest}|symbols={}",local.len());
 }
 if state.hash()!=before{return Err(bad());}
 println!("LEARN_BOUNDARY|warm_sha256={}|state_sha256={before}|library_sha256={}|eval_sha256={}",
   sha256(&input[..2*W]).hex(),sha256(&lib.binding).hex(),sha256(b).hex());
 eprintln!("LEARN_WORK|calls={calls}|hits={hits}|reserved_bytes={peak}|full_clones={}",if bitmap{0}else{calls});
 Ok(())
}
