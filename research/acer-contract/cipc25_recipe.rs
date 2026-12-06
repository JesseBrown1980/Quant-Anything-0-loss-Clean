//! CIPC22 native port of Matrix Law Essentials radix-three formulas.
//! Exact finite-field calculations, not arbitrary nonlinear acceleration.
#![forbid(unsafe_code)]
use std::{fs,io,path::Path};
const P:u64=1_299_079;
const AP:u64=1_687_604_949_162;
const NP:u64=843_803_124_120;
fn power(mut a:u64,mut n:u64,m:u64)->u64{
 let mut r=1;while n>0{if n&1!=0{r=((r as u128*a as u128)%m as u128) as u64;}a=((a as u128*a as u128)%m as u128) as u64;n>>=1;}r
}
fn root(n:usize)->u64{assert!(n>=3&&(P-1)%n as u64==0);let w=power(3,(P-1)/n as u64,P);assert_eq!(power(w,n as u64,P),1);assert_ne!(power(w,n as u64/3,P),1);w}
fn ntt(x:&[u64],inverse:bool)->Vec<u64>{
 let n=x.len();let mut w=root(n);let mut a=x.to_vec();let mut m=n;let mut k=0;
 while m>1{assert_eq!(m%3,0);m/=3;k+=1;}
 for i in 0..n{let mut z=i;let mut rev=0;for _ in 0..k{rev=rev*3+z%3;z/=3;}if i<rev{a.swap(i,rev);}}
 if inverse{w=power(w,P-2,P);}
 let mut len=3;
 while len<=n{let step=len/3;let wm=power(w,(n/len) as u64,P);let omega=power(wm,step as u64,P);let o2=omega*omega%P;let mut tw=1;let mut tw2=1;
  for j in 0..step{for base in (0..n).step_by(len){let i=base+j;let u=a[i];let v=a[i+step]*tw%P;let z=a[i+2*step]*tw2%P;
   a[i]=(u+v+z)%P;a[i+step]=(u+omega*v+o2*z)%P;a[i+2*step]=(u+o2*v+omega*z)%P;
  }tw=tw*wm%P;tw2=tw2*wm%P*wm%P;}len*=3;
 }
 if inverse{let q=power(n as u64,P-2,P);for v in &mut a{*v=*v*q%P;}}
 a
}
type Mat=[u64;4];
fn mul(a:Mat,b:Mat)->Mat{[(a[0]*b[0]+a[1]*b[2])%P,(a[0]*b[1]+a[1]*b[3])%P,(a[2]*b[0]+a[3]*b[2])%P,(a[2]*b[1]+a[3]*b[3])%P]}
fn mpow(mut a:Mat,mut n:u64)->Mat{let mut r=[1,0,0,1];while n>0{if n&1!=0{r=mul(r,a);}a=mul(a,a);n>>=1;}r}
fn shear(u:&[u64],v:&[u64],inv:bool)->Vec<u64>{let n=u.len();(0..n).map(|i|{let c=7*u[i]*u[(i+n-1)%n]%P;if inv{(v[i]+P-c)%P}else{(v[i]+c)%P}}).collect()}
fn aff(x:&[u64],f:&[u64])->Vec<u64>{let n=x.len();(0..n).map(|i|(x[i]+x[(i+n-1)%n]+P-x[(i+n-2)%n]+f[i])%P).collect()}
fn nonlin(u:&[u64],v:&[u64])->(Vec<u64>,Vec<u64>){let n=u.len();let b=shear(u,v,false);let bn:Vec<_>=(0..n).map(|i|(b[i]+u[(i+n-1)%n])%P).collect();let an:Vec<_>=(0..n).map(|i|(u[i]+bn[(i+n-1)%n])%P).collect();let vn=shear(&an,&bn,true);(an,vn)}
struct Kernel{w:Vec<u64>,force:Vec<u64>}
impl Kernel{
 fn new(f:&[u64])->Self{let n=f.len();let r=root(n);let mut w=vec![1;n];for i in 1..n{w[i]=w[i-1]*r%P;}Self{w,force:ntt(f,false)}}
 fn prepare_aff(&self,t:u64)->Vec<Mat>{self.w.iter().zip(&self.force).map(|(&w,&f)|mpow([(1+w+P-w*w%P)%P,f,0,1],t)).collect()}
 fn prepare_non(&self,t:u64)->Vec<Mat>{self.w.iter().map(|&w|mpow([(1+w*w)%P,w,w,1],t)).collect()}
}
fn play_aff(x:&[u64],j:&[Mat])->Vec<u64>{let a=ntt(x,false);let y:Vec<_>=a.iter().zip(j).map(|(&v,m)|(m[0]*v+m[1])%P).collect();ntt(&y,true)}
fn play_non(u:&[u64],v:&[u64],j:&[Mat])->(Vec<u64>,Vec<u64>){let a=ntt(u,false);let b=ntt(&shear(u,v,false),false);let mut x=Vec::new();let mut y=Vec::new();for ((a,b),m) in a.into_iter().zip(b).zip(j){x.push((m[0]*a+m[1]*b)%P);y.push((m[2]*a+m[3]*b)%P);}let x=ntt(&x,true);let y=shear(&x,&ntt(&y,true),true);(x,y)}

#[path="cipc23_brown_slice.rs"] mod brown;
#[path="cipc23_sha256.rs"] mod sha256;
use brown::BrownSlice;
use sha256::hash_bytes;
fn hashwords(v:&[u64])->String{hash_bytes(&v.iter().flat_map(|x|x.to_le_bytes()).collect::<Vec<_>>())}
fn pack(v:&[u64])->Vec<u8>{
 let mut acc=0u64;let mut bits=0;let mut out=Vec::new();
 for &x in v{assert!(x<P);acc|=x<<bits;bits+=21;while bits>=8{out.push(acc as u8);acc>>=8;bits-=8;}}
 if bits>0{out.push(acc as u8);}out
}
fn unpack(b:&[u8],n:usize)->Option<Vec<u64>>{
 if b.len()!=(21*n+7)/8{return None;}
 let mut acc=0u64;let mut bits=0;let mut out=Vec::new();
 for &v in b{acc|=u64::from(v)<<bits;bits+=8;if bits>=21{let x=acc&((1<<21)-1);if x>=P||out.len()>=n{return None;}out.push(x);acc>>=21;bits-=21;}}
 if acc!=0||out.len()!=n{return None;}Some(out)
}
fn context(n:usize,steps:u64,f:&[u64])->String{
 hash_bytes(format!("CIPC23|CIPC22:4cee28c883017516706041f6f7576f3af0f4d47d|p={P}|n={n}|steps={steps}|force={}",hashwords(f)).as_bytes())
}
fn plan(n:usize,steps:u64,f:&[u64],aj:&[Mat],nj:&[Mat])->Vec<u8>{
 let mut b=b"NTTPL023".to_vec();b.extend((n as u32).to_le_bytes());b.extend(steps.to_le_bytes());b.extend(context(n,steps,f).as_bytes());
 let mut words=Vec::new();for (a,m) in aj.iter().zip(nj){assert_eq!(a[2..],[0,1]);words.extend([a[0],a[1],m[0],m[1],m[2],m[3]]);}
 b.extend(pack(&words));let h=hash_bytes(&b);b.extend(h.as_bytes());b
}
fn load_plan(b:&[u8],n:usize,steps:u64,f:&[u64])->Option<(Vec<Mat>,Vec<Mat>)>{
 if b.len()<148||b.get(..8)?!=b"NTTPL023"||b.get(8..12)?!=(n as u32).to_le_bytes()||b.get(12..20)?!=steps.to_le_bytes()||b.get(20..84)?!=context(n,steps,f).as_bytes(){return None;}
 let end=b.len()-64;if b[end..]!=*hash_bytes(&b[..end]).as_bytes(){return None;}
 let words=unpack(&b[84..end],6*n)?;let mut a=Vec::new();let mut m=Vec::new();
 for v in words.chunks_exact(6){if (v[2]*v[5]+P-v[3]*v[4]%P)%P!=1{return None;}a.push([v[0],v[1],0,1]);m.push([v[2],v[3],v[4],v[5]]);}Some((a,m))
}
fn phase(x:&[u64],r:usize)->Vec<u64>{x.chunks_exact(3).flat_map(|c|(0..3).map(move|i|c[(i+3-r)%3])).collect()}
fn brown_wire(x:&[u64])->Vec<u8>{
 let mut b=b"BROW23V1".to_vec();b.extend((x.len() as u32).to_le_bytes());
 for c in x.chunks_exact(27){let a:[i64;27]=std::array::from_fn(|i|c[i] as i64);let v=BrownSlice::freeze(&a);let len=v.paid_bytes();b.extend((len as u16).to_le_bytes());b.extend(v.serialized());}b
}
fn brown_read(b:&[u8],n:usize)->Option<Vec<u64>>{
 if b.get(..8)?!=b"BROW23V1"||b.get(8..12)?!=(n as u32).to_le_bytes()||n%27!=0{return None;}
 let mut pos=12;let mut x=Vec::new();
 for _ in 0..n/27{let m=u16::from_le_bytes(b.get(pos..pos+2)?.try_into().ok()?) as usize;pos+=2;
 let a=BrownSlice::load(b.get(pos..pos+m)?.to_vec()).ok()?.play().ok()?;pos+=m;
 for v in a{if v<0||v as u64>=P{return None;}x.push(v as u64);}}
 if pos!=b.len(){return None;}Some(x)
}
fn packed_wire(x:&[u64])->Vec<u8>{
 let mut b=b"PACK23V1".to_vec();b.extend((x.len() as u32).to_le_bytes());
 for c in x.chunks_exact(27){let mut v=vec![1];v.extend(pack(c));v.extend(hashwords(c).as_bytes());b.extend((v.len() as u16).to_le_bytes());b.extend(v);}b
}
fn packed_read(b:&[u8],n:usize)->Option<Vec<u64>>{
 if b.get(..8)?!=b"PACK23V1"||b.get(8..12)?!=(n as u32).to_le_bytes()||n%27!=0{return None;}
 let mut pos=12;let mut x=Vec::new();
 for _ in 0..n/27{let m=u16::from_le_bytes(b.get(pos..pos+2)?.try_into().ok()?) as usize;pos+=2;let v=b.get(pos..pos+m)?;pos+=m;
 if v.first()!=Some(&1)||m!=1+71+64{return None;}let c=unpack(&v[1..72],27)?;if v[72..]!=*hashwords(&c).as_bytes(){return None;}x.extend(c);}
 if pos!=b.len(){return None;}Some(x)
}
fn outputs(x:&[u64],u:&[u64],v:&[u64])->Vec<u64>{
 let mut out=Vec::new();for r in 0..3{out.extend(phase(x,r));out.extend(phase(u,r));out.extend(phase(v,r));}out
}
fn encode(x:&[u64])->(Vec<u8>,Vec<u8>){let b=brown_wire(x);let p=packed_wire(x);assert_eq!(brown_read(&b,x.len()).as_deref(),Some(x));assert_eq!(packed_read(&p,x.len()).as_deref(),Some(x));(b,p)}

fn binhash(hex:&str)->Vec<u8>{(0..32).map(|i|u8::from_str_radix(&hex[2*i..2*i+2],16).unwrap()).collect()}
fn seal(b:&mut Vec<u8>){b.extend(binhash(&hash_bytes(b)));}
fn valid(b:&[u8])->bool{b.len()>=32&&b[b.len()-32..]==binhash(&hash_bytes(&b[..b.len()-32]))}
fn recipe(n:usize,t:u64,original:&[u8])->Vec<u8>{
 let mut b=b"RECIPE25".to_vec();b.extend((n as u32).to_le_bytes());b.extend(t.to_le_bytes());
 // Versioned formula ID: exact inherited CIPC23 implementation. Force coefficients explicit.
 b.extend(binhash("8eef350daeda8d092977fbc5ee50a5944177953e000000000000000000000000"));
 b.extend(13u64.to_le_bytes());b.extend(7u64.to_le_bytes());b.extend(binhash(&hash_bytes(original)));seal(&mut b);b
}
fn regenerate(b:&[u8],n:usize,t:u64)->Option<Vec<u8>>{
 if b.len()!=132||!valid(b)||b.get(..8)?!=b"RECIPE25"||b.get(8..12)?!=(n as u32).to_le_bytes()||b.get(12..20)?!=t.to_le_bytes()||
 b.get(20..52)?!=binhash("8eef350daeda8d092977fbc5ee50a5944177953e000000000000000000000000")||b.get(52..60)?!=13u64.to_le_bytes()||b.get(60..68)?!=7u64.to_le_bytes(){return None;}
 let f:Vec<_>=(0..n as u64).map(|i|(13*i+7)%P).collect();let k=Kernel::new(&f);
 let p=plan(n,t,&f,&k.prepare_aff(t),&k.prepare_non(t));if b[68..100]!=binhash(&hash_bytes(&p)){return None;}Some(p)
}
fn phases(x:&[u64],n:usize,r:usize)->Vec<u64>{x.chunks_exact(n).flat_map(|c|phase(c,r)).collect()}
fn compact(old:&[u8],n:usize)->Vec<u8>{
 assert_eq!(&old[..8],b"OMEG2401");let c=packed_read(&old[141..],3*n).unwrap();let mut b=b"GLOBAL25".to_vec();b.extend((n as u32).to_le_bytes());b.push(old[12]);
 for h in [&old[13..77],&old[77..141]]{b.extend(binhash(std::str::from_utf8(h).unwrap()));}
 b.extend(pack(&c));seal(&mut b);b
}
fn hex(b:&[u8])->String{b.iter().map(|v|format!("{v:02x}")).collect()}
fn restore(b:&[u8],n:usize)->Option<Vec<u8>>{
 if !valid(b)||b.get(..8)?!=b"GLOBAL25"||b.get(8..12)?!=(n as u32).to_le_bytes(){return None;}
 let r=*b.get(12)? as usize;if r>=3{return None;}let c=unpack(b.get(77..b.len()-32)?,3*n)?;
 let base=phases(&c,n,(3-r)%3);let (can,k)=(0..3).map(|s|(phases(&base,n,s),s)).min()?;
 if can!=c||k!=r{return None;}
 let mut all=Vec::new();for s in 0..3{all.extend(phases(&base,n,s));}
 if b[13..45]!=binhash(&hashwords(&all))||b[45..77]!=binhash(&hash_bytes(&packed_wire(&all))){return None;}
 let mut old=b"OMEG2401".to_vec();old.extend((n as u32).to_le_bytes());old.push(r as u8);old.extend(hex(&b[13..45]).as_bytes());old.extend(hex(&b[45..77]).as_bytes());old.extend(packed_wire(&c));Some(old)
}
fn median(mut a:Vec<u128>)->u128{a.sort_unstable();a[a.len()/2]}
fn main()->io::Result<()>{
 let a:Vec<_>=std::env::args().collect();assert_eq!(a.len(),5);let plans=Path::new(&a[1]);let states=Path::new(&a[2]);let out=Path::new(&a[3]);assert_eq!(a[4],"test");fs::create_dir(out)?;
 let mut oldp=0;let mut newp=0;let mut olds=0;let mut news=0;
 for n in [27usize,81,243,6561]{
 let t=if n==6561{243}else{6561};let f:Vec<_>=(0..n as u64).map(|i|(13*i+7)%P).collect();
 let p=fs::read(plans.join(format!("{n}.plan")))?;let r=recipe(n,t,&p);assert_eq!(regenerate(&r,n,t).as_deref(),Some(p.as_slice()));
 let mut bad=r.clone();bad[52]^=1;assert!(regenerate(&bad,n,t).is_none());assert!(regenerate(&r,n,t+1).is_none());
 let mut lt=Vec::new();let mut rt=Vec::new();for _ in 0..7{
 let start=std::time::Instant::now();let loaded=std::hint::black_box(load_plan(std::hint::black_box(&p),n,t,&f).unwrap());lt.push(start.elapsed().as_nanos());
 let start=std::time::Instant::now();let regen=regenerate(std::hint::black_box(&r),n,t).unwrap();let again=std::hint::black_box(load_plan(&regen,n,t,&f).unwrap());rt.push(start.elapsed().as_nanos());assert_eq!(loaded,again);
 }
 println!("RECIPE|sites={n}|old={}|new={}|load_median_ns={}|regenerate_load_median_ns={}",p.len(),r.len(),median(lt),median(rt));
 oldp+=p.len();newp+=r.len();fs::write(out.join(format!("{n}.recipe")),r)?;
 for seed in 1..=3{
 let stem=format!("{n}-{seed}");let old=fs::read(states.join(format!("{stem}.omega")))?;let b=compact(&old,n);assert_eq!(restore(&b,n).as_deref(),Some(old.as_slice()));
 let mut bad=b.clone();bad[77]^=1;assert!(restore(&bad,n).is_none());assert!(restore(&b[..b.len()-1],n).is_none());
 println!("GLOBAL|sites={n}|seed={seed}|old={}|new={}|source_sha256={}",old.len(),b.len(),hash_bytes(&old));olds+=old.len();news+=b.len();fs::write(out.join(format!("{stem}.global")),b)?;
 }}
 println!("RECIPE_TOTAL|old_plan_bytes={oldp}|recipe_bytes={newp}|old_state_bytes={olds}|global_bytes={news}|exact_plans=4|exact_states=12|status=PASS");Ok(())
}
