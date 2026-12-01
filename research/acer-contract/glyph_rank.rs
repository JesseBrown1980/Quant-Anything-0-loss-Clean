#![forbid(unsafe_code)]
// New glyph binding test, original frozen tensors, no compression claim.
// Source classifier semantics retained; fixed point and glyph features adapted.
mod gnn_fixed;
use std::{io::{self,Read,Write},path::Path};
const S:i64=65536;
struct Linear{w:Vec<i64>,b:Vec<i64>,cols:usize}
impl Linear{
 fn load(v:&mut impl Iterator<Item=i64>,rows:usize,cols:usize)->Self{
  let w=v.take(rows*cols).collect::<Vec<_>>();let b=v.take(rows).collect::<Vec<_>>();
  assert_eq!(w.len(),rows*cols);assert_eq!(b.len(),rows);Self{w,b,cols}
 }
 fn run(&self,x:&[i64])->Vec<i64>{
  assert_eq!(x.len(),self.cols);
  self.w.chunks_exact(self.cols).zip(&self.b).map(|(w,&b)|{
   (w.iter().zip(x).map(|(&a,&c)|i128::from(a)*i128::from(c)).sum::<i128>()/i128::from(S)) as i64+b
  }).collect()
 }
}
fn relu(mut v:Vec<i64>)->Vec<i64>{for n in &mut v{*n=(*n).max(0);}v}
fn features(x:&[u8;32])->Vec<i64>{x[..6].iter().map(|&b|i64::from(b)*S/255).collect()}
fn graph_mix(a:&[i64],b:&[i64])->Vec<i64>{
 a.iter().zip(b).map(|(&x,&y)|(x*46341+y*(S/2))/S).collect()
}
enum Head{
 Baseline(Linear,Linear),
 Prototype(Linear,Linear,Vec<i64>),
 Contrastive(Linear,Linear,Linear,Linear,Linear),
}
struct Other{c1:Linear,c2:Linear,head:Head}
impl Other{
 fn load(p:&Path)->Self{
  let b=std::fs::read(p).unwrap();assert_eq!(&b[..8],b"ACERQ160");
  let mut v=b[9..].chunks_exact(4).map(|b|i64::from(i32::from_le_bytes(b.try_into().unwrap())));
  let c1=Linear::load(&mut v,64,6);let c2=Linear::load(&mut v,64,64);
  let head=match b[8]{
   0=>Head::Baseline(Linear::load(&mut v,64,128),Linear::load(&mut v,1,64)),
   1=>Head::Prototype(Linear::load(&mut v,64,128),Linear::load(&mut v,64,64),v.by_ref().take(384).collect()),
   2=>Head::Contrastive(Linear::load(&mut v,64,128),Linear::load(&mut v,64,64),Linear::load(&mut v,64,64),Linear::load(&mut v,32,64),Linear::load(&mut v,2,32)),
   _=>panic!("family")
  };assert!(v.next().is_none());Self{c1,c2,head}
 }
 // Legacy fallback GCNConv is linear-only; graph mode uses explicit
 // directed-edge+self-loop normalized aggregation with the same weights.
 fn score(&self,a:&[u8;32],b:&[u8;32],graph:bool)->i64{
  let x=features(a);let y=features(b);let h0=relu(self.c1.run(&x));
  let h1=relu(self.c1.run(&if graph{graph_mix(&x,&y)}else{y}));
  let mut z=self.c2.run(&h0);
  z.extend(self.c2.run(&if graph{graph_mix(&h0,&h1)}else{h1}));
  match &self.head{
   Head::Baseline(h,o)=>o.run(&relu(h.run(&z)))[0],
   Head::Prototype(h,o,p)=>{
    let e=o.run(&relu(h.run(&z)));assert_eq!(p.len(),384);
    let d=p.chunks_exact(64).map(|c|e.iter().zip(c).map(|(&x,&y)|{let n=i128::from(x)-i128::from(y);n*n}).sum::<i128>()).collect::<Vec<_>>();
    // Negative distance / positive temperature, binary logit ranking.
    ((d[..3].iter().min().unwrap()-d[3..].iter().min().unwrap())/i128::from(S)) as i64
   }
   Head::Contrastive(h,proj1,proj2,c1,c2)=>{
    let e=relu(h.run(&z));let projection=proj2.run(&relu(proj1.run(&e)));
    assert_eq!(projection.len(),64);
    // Projection head is training-side; classifier does not consume it.
    let o=c2.run(&relu(c1.run(&e)));o[1]-o[0]
   }
  }
 }
}
struct Glyph{pid:[u8;32],content:[u8;32]}
fn glyphs()->Vec<Glyph>{
 let b=std::fs::read("work/glyphs.bin").unwrap();assert_eq!(&b[..8],b"GLYPH102");assert_eq!(b.len(),8+65*1024);
 b[8..].chunks_exact(65).map(|c|Glyph{pid:c[1..33].try_into().unwrap(),content:c[33..65].try_into().unwrap()}).collect()
}
fn count()->io::Result<()>{
 let mut r=io::stdin().lock();let mut b=vec![0u8;1<<20];
 let mut a=vec![0u64;256*256];let mut c=vec![0u64;1024*1024];
 let(mut prev8,mut prev10)=(None,None);let(mut acc,mut bits,mut total)=(0u32,0u32,0u64);
 loop{let n=r.read(&mut b)?;if n==0{break;}total+=n as u64;
  for &v in &b[..n]{
   let x=usize::from(v);if let Some(p)=prev8{a[p*256+x]+=1;}prev8=Some(x);
   acc|=u32::from(v)<<bits;bits+=8;
   if bits>=10{let y=(acc&1023) as usize;acc>>=10;bits-=10;if let Some(p)=prev10{c[p*1024+y]+=1;}prev10=Some(y);}
  }
 }
 assert_eq!(bits,0,"partition alignment");
 assert_eq!(a.iter().sum::<u64>(),total-1);assert_eq!(c.iter().sum::<u64>(),total*8/10-1);
 let mut o=io::stdout().lock();for n in a.iter().chain(&c){o.write_all(&n.to_le_bytes())?;}
 eprintln!("GLYPH_COUNTS|bytes={total}|BEHCS256_edges={}|BEHCS1024_edges={}|cross_partition_edges=0",total-1,total*8/10-1);Ok(())
}
fn load_counts(p:&Path)->Vec<u64>{
 let b=std::fs::read(p).unwrap();assert_eq!(b.len(),8*(256*256+1024*1024));
 b.chunks_exact(8).map(|b|u64::from_le_bytes(b.try_into().unwrap())).collect()
}
fn compare(g:&[Glyph],train:&[u64],test:&[u64],n:usize,offset:usize,name:&str,mode:&str,score:impl Fn(&Glyph,&Glyph)->i64){
 let mut pairs=0u64;let(mut win,mut tie,mut lose)=(0u64,0u64,0u64);let mut agreement=0u64;
 // Frozen training counts choose frequent and rare destinations. Holdout
 // confirms which actually occurs more often; equal held-out counts excluded.
 for i in 0..n{
  let t=&train[offset+i*n..offset+(i+1)*n];let h=&test[offset+i*n..offset+(i+1)*n];
  let hi=(0..n).max_by_key(|&j|(t[j],std::cmp::Reverse(j))).unwrap();
  if t[hi]==0{continue;}
  for k in 1..=4{
   let lo=(hi+k*137)%n;
   if t[lo]>=t[hi]||h[hi]==h[lo]{continue;}
   let a=score(&g[i],&g[hi]);let b=score(&g[i],&g[lo]);
   let truth=h[hi].cmp(&h[lo]);let rank=a.cmp(&b);
   pairs+=1;agreement+=u64::from(truth==std::cmp::Ordering::Greater);
   if rank==std::cmp::Ordering::Equal{tie+=1;}
   else if rank==truth{win+=1;}else{lose+=1;}
  }
 }
 println!("GLYPH_RANK|model={name}|path={mode}|alphabet={n}|heldout_pairs={pairs}|correct={win}|ties={tie}|incorrect={lose}|frequency_control_correct={agreement}|features=SHA6|compression=NOT_MEASURED");
}
fn main()->io::Result<()>{
 let args=std::env::args().collect::<Vec<_>>();
 if args.get(1).map(String::as_str)==Some("count"){return count();}
 assert_eq!(args.get(1).map(String::as_str),Some("compare"));
 let g=glyphs();let train=load_counts(Path::new(&args[2]));let test=load_counts(Path::new(&args[3]));
 let mut ps=std::fs::read_dir("work/weights")?.map(|p|p.unwrap().path()).collect::<Vec<_>>();ps.sort();
 assert_eq!(ps.len(),9);
 for p in ps{
  let name=p.file_name().unwrap().to_str().unwrap();
  if name.starts_with("gslgnn"){
   let model=gnn_fixed::Model::load(p.to_str().unwrap())?;
   for (n,off) in [(256,0),(1024,256*256)]{
    compare(&g,&train,&test,n,off,name,"L4_GRAPH",|a,b|model.score(&a.pid,&b.content));
   }
  }else{
   let model=Other::load(&p);
   for graph in [false,true]{
    for (n,off) in [(256,0),(1024,256*256)]{
     compare(&g,&train,&test,n,off,name,if graph{"GCN_ADAPTATION"}else{"LINEAR_FALLBACK"},|a,b|model.score(&a.pid,&b.content,graph));
    }
   }
  }
 }
 Ok(())
}
