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
fn save(path:&Path,fields:&[&[u64]])->io::Result<()>{let mut b=Vec::new();for f in fields{for x in *f{b.extend(x.to_le_bytes());}}fs::write(path,b)}
fn main()->io::Result<()>{
 let a:Vec<_>=std::env::args().collect();assert_eq!(a.len(),2);let out=Path::new(&a[1]);fs::create_dir(out)?;
 let mut hashes=0;let mut direct_checks=0;
 for n in [27usize,81,243,6561]{
  let x:Vec<_>=(0..n as u64).map(|i|(7*i*i+3*i+1)%P).collect();let f:Vec<_>=(0..n as u64).map(|i|(13*i+7)%P).collect();let v:Vec<_>=x.iter().map(|i|(19*i+4)%P).collect();
  let start=std::time::Instant::now();let kern=Kernel::new(&f);let setup=start.elapsed().as_nanos();
  assert_eq!(ntt(&ntt(&x,false),true),x);
  // The original CIPC21B fixture and horizons, with period reduction.
  for k in [9,20,40,80]{
   let aa=kern.prepare_aff(power(3,k,AP));let nn=kern.prepare_non(power(3,k,NP));
   let ax=play_aff(&x,&aa);let (u,w)=play_non(&x,&v,&nn);
   if n<=243{save(&out.join(format!("{n}-affine-{k}.bin")),&[&ax])?;save(&out.join(format!("{n}-nonlinear-{k}.bin")),&[&u,&w])?;hashes+=2;}
   // Long horizon forward leaves and exact inverse closures.
   let mut next=ax.clone();let mut nextn=(u.clone(),w.clone());for _ in 0..3{next=aff(&next,&f);nextn=nonlin(&nextn.0,&nextn.1);}
   assert_eq!(next,play_aff(&x,&kern.prepare_aff((power(3,k,AP)+3)%AP)));
   assert_eq!(nextn,play_non(&x,&v,&kern.prepare_non((power(3,k,NP)+3)%NP)));
   assert_eq!(play_aff(&ax,&kern.prepare_aff((AP-power(3,k,AP))%AP)),x);
   assert_eq!(play_non(&u,&w,&kern.prepare_non((NP-power(3,k,NP))%NP)),(x.clone(),v.clone()));
  }
  let steps=if n==6561{243}else{6561};
  let t=std::time::Instant::now();let mut ax=x.clone();let mut nn=(x.clone(),v.clone());for _ in 0..steps{ax=aff(&ax,&f);nn=nonlin(&nn.0,&nn.1);}let direct=t.elapsed().as_nanos();
  let t=std::time::Instant::now();let aj=kern.prepare_aff(steps);let nj=kern.prepare_non(steps);let prepare=t.elapsed().as_nanos();
  let t=std::time::Instant::now();let aa=play_aff(&x,&aj);let nn2=play_non(&x,&v,&nj);let play=t.elapsed().as_nanos();assert_eq!(ax,aa);assert_eq!(nn,nn2);direct_checks+=2;
  println!("NTT_BENCH|sites={n}|steps={steps}|setup_ns={setup}|prepare_ns={prepare}|play_ns={play}|direct_ns={direct}|persistent_kernel_bytes={}|prepared_matrix_bytes={}|status=PASS",16*n,64*n);
  // Source-change control: the old force plan is not valid for a new source.
  let changed:Vec<_>=f.iter().map(|i|(i+1)%P).collect();assert_ne!(play_aff(&x,&kern.prepare_aff(27)),play_aff(&x,&Kernel::new(&changed).prepare_aff(27)));
 }
 println!("NATIVE_TYPED_NTT|frozen_fingerprints={hashes}|direct_checks={direct_checks}|status=PASS");Ok(())
}
