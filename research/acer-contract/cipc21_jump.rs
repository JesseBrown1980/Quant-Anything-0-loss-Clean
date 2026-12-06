//! Exact powers of accepted Brown coordinate permutations.
//! Freeze disjoint cycles once; replay new exponents without rebuilding them.
#![forbid(unsafe_code)]
use std::{fs,io,path::Path};
fn bad()->io::Error{io::Error::new(io::ErrorKind::InvalidData,"invalid jump plan")}
fn need(ok:bool)->io::Result<()>{if ok{Ok(())}else{Err(bad())}}
struct Reader<'a>{b:&'a[u8],p:usize}
impl<'a> Reader<'a>{
 fn take(&mut self,n:usize)->io::Result<&'a[u8]>{let q=self.p.checked_add(n).ok_or_else(bad)?;let v=self.b.get(self.p..q).ok_or_else(bad)?;self.p=q;Ok(v)}
 fn word(&mut self)->io::Result<usize>{Ok(usize::from(u16::from_le_bytes(self.take(2)?.try_into().map_err(|_|bad())?)))}
 fn done(&self)->io::Result<()>{need(self.p==self.b.len())}
}
fn put(b:&mut Vec<u8>,v:usize)->io::Result<()>{b.extend(u16::try_from(v).map_err(|_|bad())?.to_le_bytes());Ok(())}
fn header(r:&mut Reader<'_>,magic:&[u8],w:usize,n:usize)->io::Result<usize>{
 need(r.take(8)?==magic&&usize::from(r.take(1)?[0])==w&&r.word()?==n)?;
 let count=r.word()?;need(count>0&&count<=1600)?;Ok(count)
}
fn start(magic:&[u8],w:usize,n:usize,centers:usize)->io::Result<Vec<u8>>{
 let mut b=magic.to_vec();b.push(u8::try_from(w).map_err(|_|bad())?);put(&mut b,n)?;put(&mut b,centers)?;Ok(b)
}
fn selectors(r:&mut Reader<'_>,centers:usize)->io::Result<Vec<u8>>{
 let mut b=Vec::with_capacity(4800);
 for _ in 0..1600{let j=r.word()?;let s=r.take(1)?[0];need(j<centers&&s<6)?;put(&mut b,j)?;b.push(s);}
 r.done()?;Ok(b)
}
fn freeze(src:&[u8],w:usize,n:usize)->io::Result<(Vec<u8>,usize,usize)>{
 let mut r=Reader{b:src,p:0};let centers=header(&mut r,b"BROWN020",w,n)?;let d=w*n;
 let mut out=start(b"CYCLE021",w,n,centers)?;let mut cycle_count=0;
 for _ in 0..centers{
  let p=(0..d).map(|_|r.word()).collect::<io::Result<Vec<_>>>()?;
  let mut seen=vec![false;d];let mut cycles=Vec::new();
  for i in 0..d{
   if seen[i]{continue;}
   let mut c=Vec::new();let mut j=i;
   loop{need(j<d)?;if seen[j]{need(j==i)?;break;}seen[j]=true;c.push(j);j=p[j];}
   cycles.push(c);
  }
  put(&mut out,cycles.len())?;cycle_count+=cycles.len();
  for c in cycles{put(&mut out,c.len())?;for j in c{put(&mut out,j)?;}}
 }
 out.extend(selectors(&mut r,centers)?);Ok((out,centers,cycle_count))
}
fn power_mod(k:usize,m:usize)->usize{
 let mut a=1%m;for _ in 0..k{a=(a*3)%m;}a
}
fn jump(src:&[u8],w:usize,n:usize,k:usize)->io::Result<(Vec<u8>,usize,usize)>{
 let mut r=Reader{b:src,p:0};let centers=header(&mut r,b"CYCLE021",w,n)?;let d=w*n;
 let mut out=start(b"JUMP0021",w,n,centers)?;let mut mod_cache=vec![None;d+1];let mut cycles_total=0;let mut modulo_steps=0;
 for _ in 0..centers{
  let count=r.word()?;need(count>0&&count<=d)?;
  cycles_total+=count;let mut seen=vec![false;d];let mut p=vec![0;d];let mut prior=None;
  for _ in 0..count{
   let len=r.word()?;need(len>0&&len<=d)?;
   let c=(0..len).map(|_|r.word()).collect::<io::Result<Vec<_>>>()?;
   need(c.iter().min()==c.first()&&prior.map_or(true,|v|v<c[0]))?;prior=Some(c[0]);
   for &j in &c{need(j<d&&!seen[j])?;seen[j]=true;}
   let step=*mod_cache[len].get_or_insert_with(||{modulo_steps+=k;power_mod(k,len)});
   for (i,&j) in c.iter().enumerate(){p[j]=c[(i+step)%len];}
  }
  need(seen.iter().all(|&x|x))?;for j in p{put(&mut out,j)?;}
 }
 out.extend(selectors(&mut r,centers)?);
 Ok((out,cycles_total,modulo_steps))
}
fn main()->io::Result<()>{
 let a:Vec<_>=std::env::args().collect();need(a.len()==4)?;
 let src=Path::new(&a[2]);let out=Path::new(&a[3]);fs::create_dir(out)?;
 let mut centers=0;let mut cycles=0;let mut coords=0;let mut retained=0;let mut bytes=0;let mut mod_steps=0;
 for w in [6,8,10,12]{for n in [3,6,12,21,60,63]{
  let stem=format!("{w}-{n}");let data=fs::read(src.join(format!("{stem}.{}",if a[1]=="freeze"{"bin"}else{"plan"})))?;
  let (plan,ct,cy)=if a[1]=="freeze"{
   let (p,c,y)=freeze(&data,w,n)?;fs::write(out.join(format!("{stem}.plan")), &p)?;(p,c,y)
  }else{need(a[1]=="play")?;let mut r=Reader{b:&data,p:0};let c=header(&mut r,b"CYCLE021",w,n)?;(data,c,0)};
  let k=if a[1]=="freeze"{80}else{81};
  let (j,c,steps)=jump(&plan,w,n,k)?;
  if a[1]=="freeze"{need(c==cy)?;}
  fs::write(out.join(format!("{stem}.jump")), &j)?;
  centers+=ct;cycles+=c;coords+=ct*w*n;retained+=plan.len();bytes+=j.len();mod_steps+=steps;
 }}
 println!("ROUND_JUMP|mode={}|centers={centers}|cycles={cycles}|coordinates={coords}|retained_plan_bytes={retained}|output_bytes={bytes}|modulo_steps={mod_steps}|plan_builds={}|status=PASS",a[1],if a[1]=="freeze"{centers}else{0});
 Ok(())
}
