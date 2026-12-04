// Experimental continuous IX stream. Global symbol identity is expanded bytes,
// not a bank-local ordinal. All arms use the same ordered bank library.
const SWITCH_MAGIC:&[u8;8]=b"IXCONT01";
const SWITCH_LIMIT:usize=16_000_000;
struct SwitchLibrary{
 banks:Vec<IxBank>,maps:Vec<Vec<usize>>,allowed:Vec<Vec<bool>>,exp:Vec<Vec<u8>>,binding:[u8;32]
}
impl SwitchLibrary{
 fn load(dict:&GlyphDict,paths:&[String])->io::Result<Self>{
  if paths.is_empty()||paths.len()>32{return Err(bad());}
  let mut banks=Vec::new();let mut binding=Vec::new();
  binding.extend(dict.hash);
  for path in paths{let b=IxBank::load(dict,path)?;binding.extend(b.hash);banks.push(b);}
  let mut exp=dict.exp.clone();
  let mut ids=HashMap::new();
  for (i,b) in exp.iter().enumerate(){if ids.insert(b.clone(),i).is_some(){return Err(bad());}}
  let mut extra=Vec::new();
  for bank in &banks{for b in &bank.exp[dict.exp.len()..]{extra.push(b.clone());}}
  extra.sort();extra.dedup();
  for b in extra{if !ids.contains_key(&b){let i=exp.len();if i>=IX_CAP{return Err(bad());}ids.insert(b.clone(),i);exp.push(b);}}
  let mut maps=Vec::new();let mut allowed=Vec::new();
  for bank in &banks{
   let map=bank.exp.iter().map(|b|ids[b]).collect::<Vec<_>>();
   let mut mask=vec![false;exp.len()];for &i in &map{mask[i]=true;}
   maps.push(map);allowed.push(mask);
  }
  Ok(Self{banks,maps,allowed,exp,binding:sha256(&binding).0})
 }
}
fn switch_new()->io::Result<IxLearner>{Ok(IxLearner::new(11,Prior::load(2048,None)?,false))}
fn switch_u32(b:&[u8])->usize{u32::from_le_bytes(b.try_into().unwrap()) as usize}
fn switch_take<'a>(b:&'a[u8],p:&mut usize,n:usize)->io::Result<&'a[u8]>{
 let end=p.checked_add(n).ok_or_else(bad)?;let out=b.get(*p..end).ok_or_else(bad)?;*p=end;Ok(out)
}
fn switch_run(enc:bool,mut dict:GlyphDict,lib:SwitchLibrary,mode:Option<bool>,schedule:Option<&str>)->io::Result<()>{
 let mut input=Vec::new();io::stdin().take((SWITCH_LIMIT*13+100000) as u64).read_to_end(&mut input)?;
 let mut pos=0usize;let mut out=Vec::new();let mut raw=Vec::new();
 let reset;let segments;let total;let target;
 let mut plan=Vec::new();
 if enc{
  reset=mode.ok_or_else(bad)?;let s=std::fs::read(schedule.ok_or_else(bad)?)?;
  if s.is_empty()||s.len()%5!=0||s.len()/5>1024||input.len()>SWITCH_LIMIT{return Err(bad());}
  for r in s.chunks_exact(5){let n=switch_u32(&r[..4]);let k=usize::from(r[4]);if n==0||n>1_000_000||k>=lib.banks.len(){return Err(bad());}plan.push((n,k));}
  segments=plan.len();total=input.len();if plan.iter().map(|x|x.0).sum::<usize>()!=total{return Err(bad());}
  target=sha256(&input).0;
  out.extend(SWITCH_MAGIC);out.push(u8::from(reset));out.extend((segments as u32).to_le_bytes());
  out.extend((total as u32).to_le_bytes());out.extend(lib.binding);out.extend(target);
 }else{
  let h=switch_take(&input,&mut pos,81)?;
  if &h[..8]!=SWITCH_MAGIC||h[8]>1||h[17..49]!=lib.binding{return Err(bad());}
  reset=h[8]!=0;segments=switch_u32(&h[9..13]);total=switch_u32(&h[13..17]);target=h[49..81].try_into().unwrap();
  if segments==0||segments>1024||total==0||total>SWITCH_LIMIT{return Err(bad());}
 }
 let mut state=switch_new()?;let mut inits=1usize;let mut frames=0usize;let mut symbols=0usize;let mut switches=0usize;let mut previous=None;
 for j in 0..segments{
  if reset&&j>0{state=switch_new()?;inits+=1;}
  let (n,k)=if enc{plan[j]}else{
   let h=switch_take(&input,&mut pos,5)?;(switch_u32(&h[..4]),usize::from(h[4]))
  };
  if n==0||n>1_000_000||k>=lib.banks.len()||(!enc&&raw.len()+n>total){return Err(bad());}
  if previous.is_some_and(|v|v!=k){switches+=1;}previous=Some(k);
  if enc{out.extend((n as u32).to_le_bytes());out.push(k as u8);}
  let mut remaining=n;
  while remaining>0{
   let len=remaining.min(W);remaining-=len;frames+=1;
   if enc{
    let b=switch_take(&input,&mut pos,len)?;
    let local=lib.banks[k].tokenize(&mut dict,b);
    let mut e=OnlineEnc::new();let mut back=Vec::new();
    for &x in &local{let id=lib.maps[k][usize::from(x)];state.put(id,&mut e);back.extend_from_slice(&lib.exp[id]);}
    if back!=b{return Err(bad());}
    let payload=e.finish();symbols+=local.len();
    out.extend((local.len() as u32).to_le_bytes());out.extend((payload.len() as u32).to_le_bytes());
    out.extend(sha256(b).0);out.extend(payload);
   }else{
    let h=switch_take(&input,&mut pos,40)?;let count=switch_u32(&h[..4]);let size=switch_u32(&h[4..8]);
    if count==0||count>len||size<4||size>12*len+16{return Err(bad());}
    let payload=switch_take(&input,&mut pos,size)?;let mut d=OnlineDec::new(payload);let mut b=Vec::with_capacity(len);
    for _ in 0..count{
     let x=state.get(&mut d);if x>=lib.exp.len()||!lib.allowed[k][x]||b.len()+lib.exp[x].len()>len{return Err(bad());}
     b.extend_from_slice(&lib.exp[x]);
    }
    if b.len()!=len||sha256(&b).0!=h[8..40]{return Err(bad());}
    symbols+=count;raw.extend(b);
   }
  }
 }
 if pos!=input.len(){return Err(bad());}
 if !enc&&(raw.len()!=total||sha256(&raw).0!=target){return Err(bad());}
 let archive=if enc{out.len()}else{input.len()};
 let bytes=if enc{&out}else{&raw};
 io::stdout().write_all(bytes)?;io::stdout().flush()?;
 eprintln!("IX_CONT|phase={}|raw_bytes={total}|archive_bytes={archive}|segments={segments}|frames={frames}|symbols={symbols}|initializations={inits}|switches={switches}|global_ids={}|state_sha256={}|raw_sha256={}|updates_stored=0|decoder_seed_bytes=0",if enc{"encode"}else{"decode"},lib.exp.len(),state.hash(),sha256(if enc{&input}else{&raw}).hex());
 Ok(())
}
