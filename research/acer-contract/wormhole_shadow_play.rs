#![forbid(unsafe_code)]
// Transport adapter only. Both mathematical inverses are original pinned crates.
// Each six-byte block uses residues from original cylinders 1 and 2, 25 bits each.
use holographic_wormhole_codec as wh;
use path2_two_shadow_recovery as p2;
use std::{env,fs::File,io::{self,BufReader,BufWriter,Read,Write},time::Instant};

const FRAME:usize=6*131072;
const SEL:[usize;2]=[1,2];
const MASK:u64=(1<<25)-1;
const MAGIC:&[u8;8]=b"WHSH2501";
fn bad()->io::Error{io::Error::new(io::ErrorKind::InvalidData,"wormhole shadow invariant")}
fn need(x:bool)->io::Result<()>{if x{Ok(())}else{Err(bad())}}
fn hex(b:&[u8])->String{b.iter().map(|x|format!("{x:02x}")).collect()}
fn read_arr<const N:usize>(r:&mut impl Read)->io::Result<[u8;N]>{let mut a=[0;N];r.read_exact(&mut a)?;Ok(a)}
fn read_block(r:&mut impl Read,b:&mut[u8])->io::Result<usize>{
 let mut n=0;while n<b.len(){let k=r.read(&mut b[n..])?;if k==0{break;}n+=k;}Ok(n)
}
fn codec()->p2::TwoShadow{p2::TwoShadow{p1:wh::CYLINDERS[1],p2:wh::CYLINDERS[2],block_bytes:6}}
fn pack(a:&[u64],b:&[u64])->io::Result<Vec<u8>>{
 need(a.len()==b.len())?;
 let mut v=Vec::with_capacity((a.len()*50+7)/8);
 let(mut acc,mut bits)=(0u64,0u32);
 for (&x,&y) in a.iter().zip(b){
  need(x<wh::CYLINDERS[1]&&y<wh::CYLINDERS[2])?;
  for z in [x,y]{acc|=z<<bits;bits+=25;while bits>=8{v.push(acc as u8);acc>>=8;bits-=8;}}
 }
 if bits!=0{v.push(acc as u8);}
 Ok(v)
}
fn unpack(v:&[u8],n:usize)->io::Result<(Vec<u64>,Vec<u64>)>{
 need(v.len()==(n*50+7)/8)?;
 let(mut acc,mut bits,mut pos)=(0u64,0u32,0usize);
 let mut a=Vec::with_capacity(n);let mut b=Vec::with_capacity(n);
 for _ in 0..n{for (k,dst) in [&mut a,&mut b].into_iter().enumerate(){
  while bits<25{acc|=u64::from(*v.get(pos).ok_or_else(bad)?)<<bits;pos+=1;bits+=8;}
  let x=acc&MASK;acc>>=25;bits-=25;need(x<wh::CYLINDERS[SEL[k]])?;dst.push(x);
 }}
 need(pos==v.len()&&acc==0)?;
 Ok((a,b))
}
fn recover(a:Vec<u64>,b:Vec<u64>,n:usize,h:[u8;32],dual:bool)->io::Result<Vec<u8>>{
 let mut c=wh::SessionCapsule::propose(b"local-black",b"local-white",b"WHSH2501");c.arm_receiver();
 let pkt=wh::WormholePacket{shadows:vec![vec![],a,b,vec![]],agt:format!("AGT-{}",hex(&h[..8])),orig_len:n,roof_bits:wh::roof_bits(&SEL),residual_bits:0,capsule:c};
 let out=match wh::white_hole_emit(&pkt,&SEL){wh::Verdict::VerifiedClone(v)=>v,_=>return Err(bad())};
 need(out.len()==n&&wh::sha256(&out)==h)?;
 if dual {
  let sh=p2::Shadows{shadow_a:pkt.shadows[1].clone(),shadow_b:pkt.shadows[2].clone(),orig_len:n};
  let other=codec().recover(&sh).map_err(|_|bad())?;need(other==out)?;
 }
 Ok(out)
}
fn freeze(src:&str,dst:&str,limit:u64)->io::Result<()>{
 let clock=Instant::now();let mut r=BufReader::new(File::open(src)?);let mut w=BufWriter::new(File::create(dst)?);
 w.write_all(MAGIC)?;w.write_all(&limit.to_le_bytes())?;
 let mut raw=vec![0;FRAME];let mut total=0u64;let mut records=0u64;let mut bytes=16u64;
 while total<limit{
  let want=(limit-total).min(FRAME as u64) as usize;
  let n=read_block(&mut r,&mut raw[..want])?;need(n==want)?;
  let raw=&raw[..n];let mut pkt=wh::black_hole_compress(raw,b"local-black",b"local-white",b"WHSH2501");
  pkt.capsule.arm_receiver();
  let h=wh::sha256(raw);need(pkt.agt==format!("AGT-{}",hex(&h[..8])))?;
  let a=&pkt.shadows[1];let b=&pkt.shadows[2];
  // Exact original Path 2 projection parity; both lanes carry sufficient information.
  let independent=codec().project(raw);need(independent.shadow_a==*a&&independent.shadow_b==*b)?;
  let wire=pack(a,b)?;
  if records==0{
   need(matches!(wh::white_hole_emit(&pkt,&[1]),wh::Verdict::Held(wh::Held::InsufficientRoof)))?;
   need(recover(a.clone(),b.clone(),n,h,true)?==raw)?;
  }
  w.write_all(&(n as u32).to_le_bytes())?;w.write_all(&h)?;w.write_all(&wire)?;
  bytes+=36+wire.len() as u64;total+=n as u64;records+=1;
 }
 w.flush()?;need(total==limit)?;
 println!("WH_FREEZE|raw_bytes={total}|shadow_file_bytes={bytes}|records={records}|roof_bits={}|elapsed_ms={}|json=0",wh::roof_bits(&SEL),clock.elapsed().as_millis());
 Ok(())
}
fn play(src:&str,dst:&str,dual:bool)->io::Result<()>{
 let clock=Instant::now();let mut r=BufReader::new(File::open(src)?);
 need(&read_arr::<8>(&mut r)?==MAGIC)?;
 let limit=u64::from_le_bytes(read_arr(&mut r)?);
 need(limit>0)?;
 let mut w=BufWriter::new(File::create(dst)?);let mut total=0u64;let mut records=0u64;
 while total<limit{
  let n=u32::from_le_bytes(read_arr(&mut r)?) as usize;
  need(n==(limit-total).min(FRAME as u64) as usize)?;
  let h=read_arr(&mut r)?;let count=(n+5)/6;let mut wire=vec![0;(count*50+7)/8];
  r.read_exact(&mut wire)?;
  let(a,b)=unpack(&wire,count)?;let raw=recover(a,b,n,h,dual)?;w.write_all(&raw)?;
  total+=n as u64;records+=1;
 }
 need(r.read(&mut [0u8;1])?==0)?;w.flush()?;
 println!("WH_PLAY|raw_bytes={total}|records={records}|dual={}|elapsed_ms={}|json=0",u8::from(dual),clock.elapsed().as_millis());
 Ok(())
}
fn main()->io::Result<()>{
 let a=env::args().collect::<Vec<_>>();
 need(codec().sufficient()&&wh::CYLINDERS[1]<=1<<25&&wh::CYLINDERS[2]<=1<<25)?;
 match a.as_slice(){
  [_,m,s,d,n] if m=="freeze"=>freeze(s,d,n.parse().map_err(|_|bad())?),
  [_,m,s,d] if m=="play"||m=="dual-play"=>play(s,d,m=="dual-play"),
  _=>Err(bad())
 }
}
