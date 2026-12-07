// Exact hereditary storage of the frozen TRIDST01 prior.
// 256-cell rooms; choose smallest of raw, constant, bounded residual,
// previous room inheritance, sparse default and sparse previous room.
// No change to probability values or cell addresses.
const RAW_MAGIC:&[u8;8]=b"TRIDST01";
const MAGIC:&[u8;8]=b"TRIPRI01";
const CELLS:usize=1<<20;
const ROOM:usize=256;
fn push16(v:&mut Vec<u8>,x:u16){v.extend_from_slice(&x.to_le_bytes());}
fn take<'a>(b:&mut &'a[u8],n:usize)->Option<&'a[u8]>{if b.len()<n{return None;}let (a,z)=b.split_at(n);*b=z;Some(a)}
fn u16read(b:&mut &[u8])->Option<u16>{Some(u16::from_le_bytes(take(b,2)?.try_into().ok()?))}
fn room_wire(a:&[u16],prev:&[u16])->Vec<u8>{
 let mut best=vec![0];for &x in a{push16(&mut best,x);}
 let mut choose=|x:Vec<u8>|{if x.len()<best.len(){best=x;}};
 let min=*a.iter().min().unwrap();let max=*a.iter().max().unwrap();
 if min==max{let mut v=vec![1];push16(&mut v,min);choose(v);}
 if a==prev{choose(vec![3]);}
 let width=(16-(max-min).leading_zeros()) as usize;
 if width>0&&width<16{
  let mut v=vec![2,width as u8];push16(&mut v,min);let mut acc=0u32;let mut bits=0;
  for &x in a{acc|=u32::from(x-min)<<bits;bits+=width;while bits>=8{v.push(acc as u8);acc>>=8;bits-=8;}}
  assert_eq!(bits,0);choose(v);
 }
 for tag in [4u8,5]{
  let mut v=vec![tag];v.resize(33,0);
  for (i,&x) in a.iter().enumerate(){let base=if tag==4{32768}else{prev[i]};if x!=base{v[1+i/8]|=1<<(i%8);push16(&mut v,x);}}
  choose(v);
 }
 best
}
pub fn pack(raw:&[u8])->Option<Vec<u8>>{
 if raw.len()!=9+2*CELLS||&raw[..8]!=RAW_MAGIC||raw[8]>1{return None;}
 let mut out=MAGIC.to_vec();out.push(raw[8]);let mut prev=[32768u16;ROOM];
 for block in raw[9..].chunks_exact(2*ROOM){
  let a=std::array::from_fn::<_,ROOM,_>(|i|u16::from_le_bytes([block[2*i],block[2*i+1]]));
  if a.iter().any(|&x|x==0||x==65535){return None;}
  out.extend(room_wire(&a,&prev));prev=a;
 }
 Some(out)
}
pub fn expand(raw:&[u8])->Option<Vec<u8>>{
 if raw.starts_with(RAW_MAGIC){if raw.len()!=9+2*CELLS||raw[8]>1||raw[9..].chunks_exact(2).any(|x|x==[0,0]||x==[255,255]){return None;}return Some(raw.to_vec());}
 if raw.len()<9||&raw[..8]!=MAGIC||raw[8]>1{return None;}
 let mut out=RAW_MAGIC.to_vec();out.push(raw[8]);let mut input=&raw[9..];let mut prev=[32768u16;ROOM];
 for _ in 0..CELLS/ROOM{
  let tag=take(&mut input,1)?[0];let mut a=[0u16;ROOM];
  match tag{
   0=>for x in &mut a{*x=u16read(&mut input)?;},
   1=>a.fill(u16read(&mut input)?),
   2=>{let width=usize::from(take(&mut input,1)?[0]);if !(1..16).contains(&width){return None;}
       let min=u16read(&mut input)?;let mut acc=0u32;let mut bits=0;
       for x in &mut a{while bits<width{acc|=u32::from(take(&mut input,1)?[0])<<bits;bits+=8;}
        *x=min.checked_add((acc&((1<<width)-1)) as u16)?;acc>>=width;bits-=width;}
       if bits!=0{return None;}},
   3=>a=prev,
   4|5=>{a=if tag==4{[32768;ROOM]}else{prev};let mask=take(&mut input,32)?;
         for (i,x) in a.iter_mut().enumerate(){if mask[i/8]&(1<<(i%8))!=0{*x=u16read(&mut input)?;}}},
   _=>return None,
  }
  if a.iter().any(|&x|x==0||x==65535){return None;}
  for &x in &a{push16(&mut out,x);}prev=a;
 }
 if !input.is_empty(){return None;}
 // Canonical representation: reject alternate encodings and trailing bytes.
 if pack(&out)?.as_slice()!=raw{return None;}
 Some(out)
}
#[cfg(test)]
mod tests{
 use super::*;
 #[test]
 fn mixed_rooms(){
  let mut raw=RAW_MAGIC.to_vec();raw.push(1);let mut last=[32768u16;ROOM];let mut rng=19u32;
  for room in 0..CELLS/ROOM{
   let a=match room%6{
    0=>[32768;ROOM],
    1=>last,
    2=>std::array::from_fn(|i|32000+(i%9) as u16),
    3=>std::array::from_fn(|i|if i%17==0{60000}else{32768}),
    4=>{let mut a=last;a[7]=100;a},
    _=>std::array::from_fn(|_|{rng=rng.wrapping_mul(1664525).wrapping_add(1013904223);(rng%65534+1) as u16}),
   };for x in a{push16(&mut raw,x);}last=a;
  }
  let packed=pack(&raw).unwrap();assert_eq!(expand(&packed).unwrap(),raw);assert!(packed.len()<raw.len());
  let mut bad=packed.clone();bad.push(0);assert!(expand(&bad).is_none());
  assert!(expand(&packed[..packed.len()-1]).is_none());
  let mut bad=packed.clone();bad[9]=255;assert!(expand(&bad).is_none());
  println!("PRIOR_INHERITANCE|status=PASS|fixture=synthetic_mixed_rooms|cells={CELLS}|raw={}|packed={}|exact=1|invalid_rejected=3|json=0",raw.len(),packed.len());
 }
}
