// New experimental format; legacy IXCONT16 stays untouched.
// Global identities are full expanded bytes, assigned in bank admission
// order and local topological order. Existing IDs never move or recycle.
const APP_MAGIC:&[u8;8]=b"IXAPP001";
struct AppendLibrary{
 banks:Vec<IxBank>,maps:Vec<Vec<usize>>,exp:Vec<Vec<u8>>,
 ids:HashMap<Vec<u8>,usize>,prefix_sizes:Vec<usize>,binding:Vec<u8>
}
impl AppendLibrary{
 fn new(dict:&GlyphDict)->io::Result<Self>{
  let exp=dict.exp.clone();let mut ids=HashMap::new();
  for (i,b) in exp.iter().enumerate(){if ids.insert(b.clone(),i).is_some(){return Err(bad());}}
  Ok(Self{banks:Vec::new(),maps:Vec::new(),exp,ids,prefix_sizes:Vec::new(),binding:dict.hash.to_vec()})
 }
 fn admit(&mut self,dict:&GlyphDict,path:&str)->io::Result<()>{
  if self.banks.len()>=32{return Err(bad());}
  let bank=IxBank::load(dict,path)?;
  let mut map=Vec::with_capacity(bank.exp.len());
  for b in &bank.exp{
   let id=if let Some(&v)=self.ids.get(b){v}else{
    let v=self.exp.len();if v>=IX_CAP{return Err(bad());}
    self.ids.insert(b.clone(),v);self.exp.push(b.clone());v
   };
   map.push(id);
  }
  self.binding.extend(bank.hash);
  self.prefix_sizes.push(self.exp.len());
  self.maps.push(map);self.banks.push(bank);Ok(())
 }
 fn digest(&self,n:usize)->io::Result<String>{
  if n==0||n>self.banks.len(){return Err(bad());}
  let mut b=Vec::new();
  for v in &self.exp[..self.prefix_sizes[n-1]]{
   b.extend((v.len() as u32).to_le_bytes());b.extend(v);
  }
  for m in &self.maps[..n]{
   b.extend((m.len() as u32).to_le_bytes());
   for &i in m{b.extend((i as u16).to_le_bytes());}
  }
  Ok(sha256(&b).hex())
 }
}
fn append_run(enc:bool,mut dict:GlyphDict,paths:&[String],eager:bool,reset:bool,schedule:Option<&str>)->io::Result<()>{
 if paths.is_empty()||paths.len()>32{return Err(bad());}
 let mut lib=AppendLibrary::new(&dict)?;
 if eager{for path in paths{lib.admit(&dict,path)?;}}
 let mut input=Vec::new();io::stdin().take((SWITCH_LIMIT*13+100001) as u64).read_to_end(&mut input)?;
 if input.len()>SWITCH_LIMIT*13+100000{return Err(bad());}
 let mut pos=0usize;let mut output=Vec::new();let mut raw=Vec::new();let mut plan=Vec::new();
 let total;let segments;let target;let expected_binding;let reset_mode;
 if enc{
  let s=std::fs::read(schedule.ok_or_else(bad)?)?;
  if s.is_empty()||s.len()%6!=0||s.len()/6>1024||input.len()>SWITCH_LIMIT{return Err(bad());}
  for r in s.chunks_exact(6){plan.push((switch_u32(&r[..4]),usize::from(r[4]),usize::from(r[5])));}
  total=input.len();segments=plan.len();target=sha256(&input).0;expected_binding=[0;32];reset_mode=reset;
  if total==0||plan.iter().map(|r|r.0).sum::<usize>()!=total{return Err(bad());}
  output.extend(APP_MAGIC);output.push(u8::from(reset_mode));output.extend((segments as u32).to_le_bytes());
  output.extend((total as u32).to_le_bytes());output.extend([0;32]);output.extend(target);
 }else{
  let h=switch_take(&input,&mut pos,81)?;
  if &h[..8]!=APP_MAGIC||h[8]>1{return Err(bad());}
  reset_mode=h[8]!=0;segments=switch_u32(&h[9..13]);total=switch_u32(&h[13..17]);
  expected_binding=h[17..49].try_into().unwrap();target=h[49..81].try_into().unwrap();
  if segments==0||segments>1024||total==0||total>SWITCH_LIMIT{return Err(bad());}
 }
 let mut state=switch_new()?;let mut visible=0usize;let mut inits=1usize;let mut frames=0usize;
 let mut symbols=0usize;let mut extra_symbols=0usize;let mut epochs=0usize;let mut receipts=Vec::new();
 for j in 0..segments{
  let (n,k,v)=if enc{plan[j]}else{
   let h=switch_take(&input,&mut pos,6)?;(switch_u32(&h[..4]),usize::from(h[4]),usize::from(h[5]))
  };
  if n==0||n>1_000_000||v==0||v<visible||v>paths.len()||k>=v||(!enc&&raw.len()+n>total){return Err(bad());}
  if v>visible{
   let before=state.hash();
   let previous=if visible>0{Some(lib.digest(visible)?)}else{None};
   if !eager{for path in &paths[visible..v]{lib.admit(&dict,path)?;}}
   if let Some(h)=previous{if lib.digest(visible)?!=h{return Err(bad());}}
   if state.hash()!=before{return Err(bad());}
   epochs+=1;
   receipts.push(format!("APP_EPOCH|segment={j}|visible={v}|global_ids={}|map_sha256={}|state_sha256={before}",lib.prefix_sizes[v-1],lib.digest(v)?));
   if reset_mode&&visible>0{state=switch_new()?;inits+=1;}
   visible=v;
  }
  if enc{output.extend((n as u32).to_le_bytes());output.push(k as u8);output.push(v as u8);}
  let mut remaining=n;
  let mut allowed=vec![false;lib.prefix_sizes[v-1]];
  for &id in &lib.maps[k]{allowed[id]=true;}
  while remaining>0{
   let len=remaining.min(W);remaining-=len;frames+=1;
   if enc{
    let b=switch_take(&input,&mut pos,len)?;
    let local=lib.banks[k].tokenize(&mut dict,b);
    let mut e=OnlineEnc::new();let mut back=Vec::new();
    for &x in &local{
     let id=lib.maps[k][usize::from(x)];if id>=allowed.len()||!allowed[id]{return Err(bad());}
     state.put(id,&mut e);back.extend_from_slice(&lib.exp[id]);extra_symbols+=usize::from(id>=1024);
    }
    if back!=b{return Err(bad());}
    let payload=e.finish();symbols+=local.len();
    output.extend((local.len() as u32).to_le_bytes());output.extend((payload.len() as u32).to_le_bytes());
    output.extend(sha256(b).0);output.extend(payload);
   }else{
    let h=switch_take(&input,&mut pos,40)?;let count=switch_u32(&h[..4]);let size=switch_u32(&h[4..8]);
    if count==0||count>len||size<4||size>12*len+16{return Err(bad());}
    let payload=switch_take(&input,&mut pos,size)?;let mut d=OnlineDec::new(payload);let mut b=Vec::with_capacity(len);
    for _ in 0..count{
     let x=state.get(&mut d);if x>=allowed.len()||!allowed[x]||b.len()+lib.exp[x].len()>len{return Err(bad());}
     b.extend_from_slice(&lib.exp[x]);extra_symbols+=usize::from(x>=1024);
    }
    if b.len()!=len||sha256(&b).0!=h[8..40]{return Err(bad());}
    symbols+=count;raw.extend(b);
   }
  }
 }
 if pos!=input.len()||visible!=paths.len(){return Err(bad());}
 let binding=sha256(&lib.binding).0;
 if enc{output[17..49].copy_from_slice(&binding);}else if binding!=expected_binding||raw.len()!=total||sha256(&raw).0!=target{return Err(bad());}
 let archive=if enc{output.len()}else{input.len()};
 io::stdout().write_all(if enc{&output}else{&raw})?;io::stdout().flush()?;
 for r in receipts{eprintln!("{r}");}
 eprintln!("APP_ACCEPT|phase={}|raw_bytes={total}|archive_bytes={archive}|segments={segments}|frames={frames}|symbols={symbols}|extra_symbols={extra_symbols}|epochs={epochs}|initializations={inits}|global_ids={}|map_sha256={}|state_sha256={}|raw_sha256={}|bank_binding={}|decoder_seed_bytes=0",if enc{"encode"}else{"decode"},lib.exp.len(),lib.digest(visible)?,state.hash(),sha256(if enc{&input}else{&raw}).hex(),sha256(&lib.binding).hex());
 Ok(())
}
