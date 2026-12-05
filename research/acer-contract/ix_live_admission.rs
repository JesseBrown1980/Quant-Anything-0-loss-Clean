// Live admission experiment: one predictor, two three-frame candidate horizons.
// A candidate has the next unused address provisionally; only the winner
// becomes an admitted bank. All trial effects are undone before commit.
fn live_hex(b:&[u8])->String{b.iter().map(|x|format!("{x:02x}")).collect()}
fn live_extend(old:&[u8],pair:(u16,u16))->io::Result<Vec<u8>>{
 let d=usize::from(u16::from_le_bytes(old[40..42].try_into().unwrap()));
 if d>=16{return Err(bad());}
 let mut b=old[..40].to_vec();b.extend(((d+1) as u16).to_le_bytes());
 b.extend(&old[42..42+2*d]);b.extend(1u16.to_le_bytes());b.extend(&old[42+2*d..]);
 b.extend(pair.0.to_le_bytes());b.extend(pair.1.to_le_bytes());Ok(b)
}
fn live_frames(state:&mut IxLearner,frames:&[Vec<usize>])->Vec<Vec<u8>>{
 frames.iter().map(|ids|{let mut e=OnlineEnc::new();for &x in ids{state.put(x,&mut e);}e.finish()}).collect()
}
fn live_undo(state:&mut IxLearner,frames:&[Vec<usize>],journal:&mut IxBitmapJournal)->io::Result<Vec<Vec<u8>>>{
 if !journal.empty()||frames.iter().flatten().any(|&x|x>=2048){return Err(bad());}
 let before=state.hash();
 let saved=(state.prev2,state.base.prev,state.symbols,state.base.symbols,state.hits,state.misses,state.evictions);
 let mut out=Vec::new();
 for ids in frames{
  let mut e=OnlineEnc::new();
  for &x in ids{
   let mut node=1usize;
   for depth in 0..11{
    let i=state.base.prev*state.base.n+node;
    let tag=((state.prev2 as u64)<<22)|((state.base.prev as u64)<<11)|node as u64;
    let slot=IxLearner::slot(tag);let g=state.base.prev*11+depth;
    journal.record(state,i,slot,g);
    let bit=((x>>(10-depth))&1) as u8;let t=state.predict(node,depth);
    if (t.0,t.4,t.5)!=(i,slot,g){return Err(bad());}
    e.bit(t.7 as u16,bit);state.learn(t,bit);node=node*2+usize::from(bit);
   }
   state.finish_symbol(x);
  }
  out.push(e.finish());
 }
 journal.restore(state);
 (state.prev2,state.base.prev,state.symbols,state.base.symbols,state.hits,state.misses,state.evictions)=saved;
 if !journal.empty()||state.hash()!=before{return Err(bad());}Ok(out)
}
fn live_candidates(dict:&mut GlyphDict,bank:&IxBank,cal:&[u8])->Vec<((u16,u16),usize)>{
 let ids=bank.tokenize(dict,cal);let mut counts=HashMap::new();
 for p in ids.windows(2){*counts.entry((p[0],p[1])).or_insert(0usize)+=1;}
 let mut rows=Vec::new();
 for (p,n) in counts{
  if n<8{continue;}
  let mut b=bank.exp[usize::from(p.0)].clone();b.extend(&bank.exp[usize::from(p.1)]);
  if b.len()<=160&&!bank.exp.contains(&b){rows.push((p,n));}
 }
 rows.sort_by_key(|&(p,n)|(std::cmp::Reverse(n),p));rows.truncate(81);rows
}
fn live_rank(rows:&[((u16,u16),usize)],bank:&IxBank,worker:&str,arm:&str)->io::Result<Vec<(u16,u16)>>{
 if rows.len()<4||arm!="hybrid"{return Ok(rows.iter().take(4).map(|r|r.0).collect());}
 let mut req=String::new();
 for &((a,b),n) in rows{
  req.push_str(&format!("{a} {b} {n} {} {}\n",live_hex(&bank.exp[usize::from(a)]),live_hex(&bank.exp[usize::from(b)])));
 }
 let mut child=std::process::Command::new("python3").arg(worker)
  .stdin(std::process::Stdio::piped()).stdout(std::process::Stdio::piped()).spawn()?;
 child.stdin.take().ok_or_else(bad)?.write_all(req.as_bytes())?;
 let output=child.wait_with_output()?;if !output.status.success(){return Err(bad());}
 let answer=String::from_utf8(output.stdout).map_err(|_|bad())?;
 let mut result=Vec::new();
 for line in answer.lines(){
  let r=line.split_whitespace().map(|x|x.parse::<u16>().map_err(|_|bad())).collect::<io::Result<Vec<_>>>()?;
  if r.len()!=2{return Err(bad());}let p=(r[0],r[1]);
  if !rows.iter().any(|v|v.0==p)||result.contains(&p){return Err(bad());}result.push(p);
 }
 if result.len()!=4||result[..3]!=rows[..3].iter().map(|v|v.0).collect::<Vec<_>>(){return Err(bad());}
 Ok(result)
}
fn live_commit(state:&mut IxLearner,lib:&AppendLibrary,dict:&mut GlyphDict,b:&[u8],out:&mut Vec<u8>,schedule:&mut Vec<u8>)->io::Result<(usize,String)>{
 let k=lib.banks.len()-1;let v=lib.banks.len();let local=lib.banks[k].tokenize(dict,b);
 let ids=local.iter().map(|&x|lib.maps[k][usize::from(x)]).collect::<Vec<_>>();
 let mut back=Vec::new();for &x in &ids{back.extend_from_slice(&lib.exp[x]);}if back!=b{return Err(bad());}
 let payload=live_frames(state,&[ids]).pop().ok_or_else(bad)?;
 let mut header=(b.len() as u32).to_le_bytes().to_vec();header.extend([k as u8,v as u8]);
 schedule.extend(&header);out.extend(header);
 out.extend((local.len() as u32).to_le_bytes());out.extend((payload.len() as u32).to_le_bytes());
 out.extend(sha256(b).0);out.extend(&payload);
 Ok((payload.len(),sha256(&payload).hex()))
}
fn live_run(mut dict:GlyphDict,initial:&str,dest:&str,worker:&str,mode:&str,arm:&str)->io::Result<()>{
 if !matches!(mode,"copy"|"bitmap")||!matches!(arm,"frequency"|"hybrid"|"forced"){return Err(bad());}
 let mut raw=Vec::new();io::stdin().take((8*W+1) as u64).read_to_end(&mut raw)?;
 if raw.len()!=8*W{return Err(bad());}
 let root=std::path::Path::new(dest);std::fs::create_dir(root)?;
 let mut lib=AppendLibrary::new(&dict)?;lib.admit(&dict,initial)?;
 let mut old=std::fs::read(initial)?;std::fs::write(root.join("bank-00.bin"),&old)?;
 let mut state=switch_new()?;let mut journal=IxBitmapJournal::new(&state);
 let mut out=APP_MAGIC.to_vec();out.push(0);out.extend(8u32.to_le_bytes());out.extend((raw.len() as u32).to_le_bytes());
 out.extend([0;32]);out.extend(sha256(&raw).0);let mut schedule=Vec::new();
 let _=live_commit(&mut state,&lib,&mut dict,&raw[..W],&mut out,&mut schedule)?;
 let mut calls=0usize;let mut admissions=0usize;let mut trial_digests=0usize;
 for round in 0..2{
  let start=(1+round*3)*W;let k=lib.banks.len()-1;
  let incumbent=&lib.banks[k];let rows=live_candidates(&mut dict,incumbent,&raw[start-W..start]);
  let chosen=if incumbent.levels.len()<16&&lib.exp.len()<IX_CAP{live_rank(&rows,incumbent,worker,arm)?}else{Vec::new()};
  let locals=raw[start..start+3*W].chunks(W).map(|b|incumbent.tokenize(&mut dict,b)).collect::<Vec<_>>();
  let map=&lib.maps[k];let provisional=lib.exp.len();
  let boundary=state.hash();let oldmap=lib.digest(lib.banks.len())?;
  let mut scores=Vec::new();let mut payloads=Vec::new();
  for i in 0..=chosen.len(){
   let pair=if i==0{None}else{Some(chosen[i-1])};
   let frames=locals.iter().map(|tokens|{
    if let Some(p)=pair{
     let next=IxBank::replace(tokens,&HashMap::from([(p,incumbent.exp.len() as u16)]));
     next.iter().map(|&x|if usize::from(x)==map.len(){provisional}else{map[usize::from(x)]}).collect()
    }else{tokens.iter().map(|&x|map[usize::from(x)]).collect()}
   }).collect::<Vec<Vec<usize>>>();
   let payload=if mode=="bitmap"{live_undo(&mut state,&frames,&mut journal)?}else{live_frames(&mut state.clone(),&frames)};
   if state.hash()!=boundary{return Err(bad());}
   let cost=payload.iter().map(Vec::len).sum::<usize>()+if pair.is_some(){old.len()+6}else{0};
   let hashes=payload.iter().map(|p|sha256(p).hex()).collect::<Vec<_>>();
   println!("LIVE_TRIAL|round={round}|index={i}|pair={}|cost={cost}|payloads={}",pair.map_or("base".to_string(),|p|format!("{},{}",p.0,p.1)),hashes.join(","));
   scores.push(cost);payloads.push(hashes);calls+=1;trial_digests+=3;
  }
  let mut winner=(0..scores.len()).min_by_key(|&i|(scores[i],i)).ok_or_else(bad)?;
  if arm=="forced"&&round==0{if chosen.is_empty(){return Err(bad());}winner=1;}
  if winner>0{
   let p=chosen[winner-1];old=live_extend(&old,p)?;
   let path=root.join(format!("bank-{:02}.bin",lib.banks.len()));std::fs::write(&path,&old)?;
   let n=lib.banks.len();lib.admit(&dict,path.to_str().ok_or_else(bad)?)?;
   if lib.exp.len()!=provisional+1||lib.digest(n)?!=oldmap||state.hash()!=boundary{return Err(bad());}
   admissions+=1;
  }
  for (j,b) in raw[start..start+3*W].chunks(W).enumerate(){
   let (_,h)=live_commit(&mut state,&lib,&mut dict,b,&mut out,&mut schedule)?;
   if h!=payloads[winner][j]{return Err(bad());}
  }
  println!("LIVE_ROUND|round={round}|eligible_shortlist={}|tested={}|winner={winner}|gain={}|state_before={boundary}|state_after={}|global_ids={}|map_sha256={}",
    rows.len(),chosen.len(),scores[0] as i64-scores[winner] as i64,state.hash(),lib.exp.len(),lib.digest(lib.banks.len())?);
 }
 let _=live_commit(&mut state,&lib,&mut dict,&raw[7*W..],&mut out,&mut schedule)?;
 out[17..49].copy_from_slice(&sha256(&lib.binding).0);
 std::fs::write(root.join("schedule.bin"),schedule)?;std::fs::write(root.join("stream.bin"),&out)?;
 println!("LIVE_FINAL|admissions={admissions}|trials={calls}|payload_digests={trial_digests}|state_sha256={}|raw_sha256={}|archive_sha256={}|archive_bytes={}|global_ids={}|initializations=1",
  state.hash(),sha256(&raw).hex(),sha256(&out).hex(),out.len(),lib.exp.len());
 eprintln!("LIVE_WORK|full_clones={}|rollbacks={}|reserved_bytes={}",if mode=="copy"{calls}else{0},if mode=="bitmap"{calls}else{0},journal.reserved_bytes());
 Ok(())
}
