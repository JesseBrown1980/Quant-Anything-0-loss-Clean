// Experimental variable-level vocabulary. Original IX predictor is unchanged.
// Canonical IDs are append-only across successive levels, with no forward
// references and no duplicate byte expansions. Each level is a single pass.
const IX_ARC:&[u8;8]=b"ASIXPL16";
const IX_CAP:usize=2048;
const IX_LEVEL_CAP:usize=16;
const IX_MAGIC:&[u8;8]=b"ACERIX16";
struct IxBank {
 levels:Vec<HashMap<(u16,u16),u16>>,
 exp:Vec<Vec<u8>>,
 hash:[u8;32],
}
impl IxBank{
 fn load(dict:&GlyphDict,path:&str)->io::Result<Self>{
  let b=std::fs::read(path)?;
  if b.len()<42||&b[..8]!=IX_MAGIC||b[8..40]!=dict.hash{return Err(bad());}
  let depth=usize::from(u16::from_le_bytes(b[40..42].try_into().unwrap()));
  if depth>IX_LEVEL_CAP||b.len()<42+2*depth{return Err(bad());}
  let counts=b[42..42+2*depth].chunks_exact(2)
    .map(|x|usize::from(u16::from_le_bytes(x.try_into().unwrap()))).collect::<Vec<_>>();
  let sum:usize=counts.iter().sum();
  if counts.iter().any(|&n|n==0||n>512)||dict.exp.len()+sum>IX_CAP||
      b.len()!=42+2*depth+4*sum{return Err(bad());}
  let mut pos=42+2*depth;
  let mut exp=dict.exp.clone();
  let mut levels=Vec::with_capacity(depth);
  for n in counts{
   let bound=exp.len();
   let mut pairs=HashMap::new();
   for _ in 0..n{
    let a=u16::from_le_bytes(b[pos..pos+2].try_into().unwrap());
    let z=u16::from_le_bytes(b[pos+2..pos+4].try_into().unwrap());pos+=4;
    if usize::from(a)>=bound||usize::from(z)>=bound{return Err(bad());}
    let mut v=exp[usize::from(a)].clone();v.extend_from_slice(&exp[usize::from(z)]);
    if v.len()>160||exp.contains(&v)||pairs.insert((a,z),exp.len() as u16).is_some(){return Err(bad());}
    exp.push(v);
   }
   levels.push(pairs);
  }
  Ok(Self{levels,exp,hash:sha256(&b).0})
 }
 fn replace(tokens:&[u16],pairs:&HashMap<(u16,u16),u16>)->Vec<u16>{
  let mut out=Vec::with_capacity(tokens.len());let mut i=0;
  while i<tokens.len(){
   if i+1<tokens.len(){if let Some(&id)=pairs.get(&(tokens[i],tokens[i+1])){out.push(id);i+=2;continue;}}
   out.push(tokens[i]);i+=1;
  }
  out
 }
 fn tokenize(&self,dict:&mut GlyphDict,b:&[u8])->Vec<u16>{
  let mut ids=dict.tokenize(b);
  for level in &self.levels{ids=Self::replace(&ids,level);}
  ids
 }
}
