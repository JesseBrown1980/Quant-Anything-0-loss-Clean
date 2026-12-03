#![forbid(unsafe_code)]
// New canonical archive wrapper around unchanged original Rust primitives.
// Includes original length, complete SHA and every required stored byte.
use std::{io::{self,Read,Write},collections::BTreeMap};
use prism::{Level,ContentStore};
const MODES:[&str;7]=["binary","hex","behcs64","behcs1024","hyper60","path1","path2"];
const ROOM:usize=3200;
const MAGIC:&[u8;8]=b"ACEREX01";
fn pack(items:impl IntoIterator<Item=(u64,u32)>)->Vec<u8>{
 let mut out=Vec::new();let(mut a,mut n)=(0u64,0u32);
 for (v,w) in items{assert!(w<=26&&v<(1u64<<w));a=(a<<w)|v;n+=w;
  while n>=8{n-=8;out.push((a>>n) as u8);}
  a&=(1u64<<n)-1;
 }
 if n>0{out.push((a<<(8-n)) as u8);}out
}
fn unpack(bytes:&[u8],widths:&[u32])->Vec<u64>{
 let(mut a,mut n,mut pos)=(0u64,0u32,0usize);
 let mut out=Vec::new();
 for &w in widths{
  while n<w{a=(a<<8)|u64::from(bytes[pos]);pos+=1;n+=8;}
  n-=w;out.push(a>>n);a&=(1u64<<n)-1;
 }
 assert_eq!(pos,bytes.len());assert_eq!(a,0,"nonzero pad");out
}
fn u32out(out:&mut Vec<u8>,v:usize){out.extend(u32::try_from(v).unwrap().to_le_bytes());}
fn take<'a>(b:&mut &'a[u8],n:usize)->&'a[u8]{assert!(n<=b.len());let(x,y)=b.split_at(n);*b=y;x}
fn read32(b:&mut &[u8])->usize{u32::from_le_bytes(take(b,4).try_into().unwrap()) as usize}
fn body(mode:&str,raw:&[u8])->Vec<u8>{
 match mode{
  "binary"=>raw.to_vec(),
  "hex"=>path2::hex_lower(raw).into_bytes(),
  "behcs64"|"behcs1024"=>{
   let level=if mode=="behcs64"{Level::Behcs64}else{Level::Behcs1024};
   let glyphs=prism::to_level(raw,level);
   pack(glyphs.into_iter().map(|g|(u64::from(g),level.width())))
  }
  "hyper60"=>{
   let v=prism::to_hyperbehcs(raw);
   pack(v.into_iter().flatten().map(|g|(u64::from(g),10)))
  }
  "path1"=>{
   let mut unique=BTreeMap::<String,&[u8]>::new();let mut refs=Vec::new();
   for c in raw.chunks(ROOM){
    let a=prism::agt(c);
    if let Some(old)=unique.insert(a.clone(),c){assert_eq!(old,c,"AGT collision");}
    refs.push(a);
   }
   let mut b=Vec::new();u32out(&mut b,unique.len());
   for(a,c)in unique{assert_eq!(a.len(),20);b.extend(a.as_bytes());u32out(&mut b,c.len());b.extend(c);}
   for a in refs{b.extend(a.as_bytes());}b
  }
  "path2"=>{
   let c=path2::TwoShadow::new();assert!(c.sufficient());
   let s=c.project(raw);
   pack(s.shadow_a.into_iter().zip(s.shadow_b).flat_map(|(a,b)|[(a,26),(b,25)]))
  }
  _=>panic!("mode")
 }
}
fn inverse(mode:&str,b:&[u8],len:usize)->Vec<u8>{
 match mode{
  "binary"=>b.to_vec(),
  "hex"=>{assert_eq!(b.len(),len*2);b.chunks_exact(2).map(|c|u8::from_str_radix(std::str::from_utf8(c).unwrap(),16).unwrap()).collect()}
  "behcs64"|"behcs1024"=>{
   let level=if mode=="behcs64"{Level::Behcs64}else{Level::Behcs1024};
   let w=level.width();let count=(len*8).div_ceil(w as usize);
   let glyphs:Vec<_>=unpack(b,&vec![w;count]).into_iter().map(|v|v as u16).collect();
   prism::from_level(&glyphs,level,len)
  }
  "hyper60"=>{
   let count=(len*8).div_ceil(10);let padded=count.div_ceil(60)*60;
   let glyphs:Vec<_>=unpack(b,&vec![10;padded]).into_iter().map(|v|v as u16).collect();
   let tuples:Vec<[u16;60]>=glyphs.chunks_exact(60).map(|c|c.try_into().unwrap()).collect();
   prism::from_hyperbehcs(&tuples,count,len)
  }
  "path1"=>{
   let mut b=b;let count=read32(&mut b);let refs=len.div_ceil(ROOM);
   assert!(count<=refs);
   let mut store=ContentStore::new();
   for _ in 0..count{let a=std::str::from_utf8(take(&mut b,20)).unwrap();let n=read32(&mut b);assert!((1..=ROOM).contains(&n));
    let c=take(&mut b,n);assert_eq!(store.put(c),a);
   }
   assert_eq!(store.len(),count);assert_eq!(b.len(),20*refs);
   let mut out=Vec::with_capacity(len);
   for _ in 0..refs{let a=std::str::from_utf8(take(&mut b,20)).unwrap();out.extend(store.get(a).expect("Held: missing content"));}
   out
  }
  "path2"=>{
   let c=path2::TwoShadow::new();let n=len.div_ceil(6);
   let w:Vec<_>=(0..n).flat_map(|_|[26,25]).collect();
   let vals=unpack(b,&w);
   let mut s=path2::Shadows{shadow_a:Vec::with_capacity(n),shadow_b:Vec::with_capacity(n),orig_len:len};
   for ab in vals.chunks_exact(2){assert!(ab[0]<c.p1&&ab[1]<c.p2);s.shadow_a.push(ab[0]);s.shadow_b.push(ab[1]);}
   let out=c.recover(&s).expect("Held: CRT");assert_eq!(c.project(&out),s);out
  }
  _=>panic!("mode")
 }
}
fn encode(mode:&str,raw:&[u8])->Vec<u8>{
 let id=MODES.iter().position(|&m|m==mode).unwrap();
 let mut out=MAGIC.to_vec();out.push(id as u8);out.extend((raw.len() as u64).to_le_bytes());out.extend(prism::sha256(raw));out.extend(body(mode,raw));out
}
fn decode(archive:&[u8])->Vec<u8>{
 assert!(archive.len()>=49);assert_eq!(&archive[..8],MAGIC);
 let mode=MODES[usize::from(archive[8])];let n=usize::try_from(u64::from_le_bytes(archive[9..17].try_into().unwrap())).unwrap();
 assert!(n<=4_000_000,"bounded experiment");let raw=inverse(mode,&archive[49..],n);
 assert_eq!(raw.len(),n);assert_eq!(prism::sha256(&raw),archive[17..49]);
 assert_eq!(encode(mode,&raw),archive,"noncanonical archive");raw
}
fn selftest(){
 let levels=[Level::Behcs64,Level::Behcs256,Level::Behcs1024];
 for n in 0..=256{
  let b:Vec<_>=(0..n).map(|i|((i*197+n*31)%256) as u8).collect();
  for a in levels{for c in levels{let x=prism::to_level(&b,a);let y=prism::relate(&x,a,c,n);assert_eq!(y,prism::to_level(&b,c));assert_eq!(prism::from_level(&y,c,n),b);}}
  for mode in MODES{assert_eq!(decode(&encode(mode,&b)),b);}
 }
 let b=b"exact|HBP\nbackslash\\test";
 let row=hbp::encode_row("ROW",&[("value",std::str::from_utf8(b).unwrap())]);
 let (tag,fields)=hbp::parse_row(&row);assert_eq!(tag,"ROW");assert_eq!(fields.iter().find(|(k,_)|k=="value").unwrap().1.as_bytes(),b);
 let mut chain=hbp::ReceiptChain::new();let r=chain.append(&row);assert!(hbp::verify_chain(&[r]));
 assert_eq!(hbp::agt(b),prism::agt(b));
 let sender=prism::Pid([1;8]);let receiver=prism::Pid([2;8]);
 let cube=prism::QPrismCube::new(sender,b);
 let mut cap=prism::SessionCapsule::propose(sender,receiver,prism::ComsMode::AiToAi,b"local-test");
 assert!(prism::dbbh_send_addressed(&cube,&mut cap).is_err());cap.arm(sender);cap.arm(receiver);
 let crossing=prism::dbbh_send_addressed(&cube,&mut cap).unwrap();let mut store=ContentStore::new();
 assert!(prism::dbbh_receive_addressed(&crossing,&cap,&store).is_err());
 store.put(b);assert_eq!(prism::dbbh_receive_addressed(&crossing,&cap,&store).unwrap(),b);
 let multi=path2::MultiCylinder::default_60d();let sh=multi.project(b);
 assert!(multi.recover_from(&sh,&[0,1]).is_err());assert_eq!(multi.recover_from(&sh,&[0,1,2]).unwrap(),b);
 let mut bad=sh.clone();bad.residues[3][0]=(bad.residues[3][0]+1)%multi.primes[3];assert!(multi.recover_from(&bad,&[0,1,2,3]).is_err());
 println!("EXACT_RECOVERY_SELFTEST|lengths=257|ladder_paths=2313|archive_roundtrips=1799|path1_missing=HELD|two_cylinder_64bit=HELD|three_cylinder=EXACT|extra_tamper=HELD|hbp=EXACT|json=0");
}
fn main()->io::Result<()>{
 let args:Vec<_>=std::env::args().collect();
 if args.get(1).map(String::as_str)==Some("selftest"){selftest();return Ok(());}
 let mut bytes=Vec::new();io::stdin().take(8_000_000).read_to_end(&mut bytes)?;
 let out=match args[1].as_str(){"encode"=>{assert!(bytes.len()<=4_000_000);encode(&args[2],&bytes)},"decode"=>decode(&bytes),_=>panic!("command")};
 io::stdout().write_all(&out)
}
