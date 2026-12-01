// Appended to original glyph observer with its main renamed.
// New six-feature binding: actual glyph relationships, not digest-only.
// No claim that these are the original anomaly-training variables.
fn stats(a:&[u64],n:usize,off:usize)->Vec<[u8;32]>{
 let a=&a[off..off+n*n];
 let totals=(0..n).map(|i|a[i*n..(i+1)*n].iter().sum::<u64>()).collect::<Vec<_>>();
 let max=totals.iter().copied().max().unwrap_or(1).max(1);
 let logmax=64-max.leading_zeros();
 let ratio=|x:u64,y:u64|->u8{((u128::from(x)*255)/u128::from(y.max(1))).min(255) as u8};
 (0..n).map(|i|{
  let row=&a[i*n..(i+1)*n];let sum=totals[i];
  let outdeg=row.iter().filter(|&&x|x>0).count();
  let indeg=(0..n).filter(|&j|a[j*n+i]>0).count();
  let peak=row.iter().copied().max().unwrap_or(0);
  let mut f=[0u8;32];
  f[0]=ratio(u64::from(64-sum.leading_zeros()),u64::from(logmax));
  f[1]=ratio(outdeg as u64,n as u64);
  f[2]=ratio(indeg as u64,n as u64);
  f[3]=ratio(peak,sum);
  f[4]=ratio(row[i],sum);
  // Stable numeric glyph position; no label or held-out count.
  f[5]=ratio(i as u64,(n-1) as u64);
  f
 }).collect()
}
#[derive(Clone,Copy)]
struct Trial{src:usize,a:usize,b:usize}
fn trials(t:&[u64],n:usize,off:usize)->Vec<Trial>{
 let mut result=Vec::new();
 for i in 0..n{
  let row=&t[off+i*n..off+(i+1)*n];
  let mut order=(0..n).filter(|&j|row[j]>0).collect::<Vec<_>>();
  order.sort_unstable_by_key(|&j|(std::cmp::Reverse(row[j]),j));
  // Include near-rank competitors, not only extremely easy frequent/rare pairs.
  for k in [0,1,3,7,15,31,63,127]{
   if k+1>=order.len(){continue;}
   let (a,b)=(order[k],order[k+1]);if row[a]==row[b]{continue;}
   // Alternate presentation direction to avoid fixed left/right convention.
   let (a,b)=if (i+k)%2==0{(a,b)}else{(b,a)};
   result.push(Trial{src:i,a,b});
  }
 }
 result
}
#[derive(Default)]
struct Meter{correct:u64,wrong:u64,ties:u64}
fn measure(p:&[Trial],labels:&[u64],scores:&[i8],n:usize,off:usize)->Meter{
 let mut m=Meter::default();
 for (v,&s) in p.iter().zip(scores){
  let x=labels[off+v.src*n+v.a];let y=labels[off+v.src*n+v.b];
  if x==y{continue;}
  if s==0{m.ties+=1;}
  else if (s>0)==(x>y){m.correct+=1;}
  else{m.wrong+=1;}
 }
 m
}
fn sign(x:i64,y:i64)->i8{match x.cmp(&y){std::cmp::Ordering::Less=>-1,std::cmp::Ordering::Equal=>0,std::cmp::Ordering::Greater=>1}}
fn evaluate(name:&str,path:&str,n:usize,off:usize,p:&[Trial],train:&[u64],validation:&[u64],test:&[u64],scores:Vec<i8>){
 let vm=measure(p,validation,&scores,n,off);
 // Select score direction on validation only; abstain if no positive signal.
 let direction=if vm.correct>=vm.wrong{1i8}else{-1i8};
 let chosen=scores.iter().map(|x|x*direction).collect::<Vec<_>>();
 let hm=measure(p,test,&chosen,n,off);
 let freq=p.iter().map(|v|sign(train[off+v.src*n+v.a] as i64,train[off+v.src*n+v.b] as i64)).collect::<Vec<_>>();
 let fm=measure(p,test,&freq,n,off);
 println!("GLYPH_FEATURE_RANK|model={name}|path={path}|alphabet={n}|candidate_pairs={}|validation_correct={}|validation_wrong={}|validation_ties={}|direction={direction}|test_correct={}|test_wrong={}|test_ties={}|frequency_correct={}|frequency_wrong={}|frequency_ties={}|new_training=0",p.len(),vm.correct,vm.wrong,vm.ties,hm.correct,hm.wrong,hm.ties,fm.correct,fm.wrong,fm.ties);
}
fn feature_main()->io::Result<()>{
 let g=glyphs();let train=load_counts(Path::new("work/train.bin"));let val=load_counts(Path::new("work/validation.bin"));let test=load_counts(Path::new("work/heldout.bin"));
 let mut ps=std::fs::read_dir("work/weights")?.map(|p|p.unwrap().path()).collect::<Vec<_>>();ps.sort();assert_eq!(ps.len(),9);
 for (n,off) in [(256,0),(1024,256*256)]{
  let p=trials(&train,n,off);let f=stats(&train,n,off);
  // Shuffle feature assignment by a fixed bijection as negative control.
  let perm=(0..n).map(|i|f[(i*137+17)%n]).collect::<Vec<_>>();
  for path in &ps{
   let name=path.file_name().unwrap().to_str().unwrap();
   let l4=if name.starts_with("gslgnn"){Some(gnn_fixed::Model::load(path.to_str().unwrap())?)}else{None};
   let other=if l4.is_none(){Some(Other::load(path))}else{None};
   for graph in [false,true]{
    if l4.is_some()&&!graph{continue;}
    let model_score=|a:&[u8;32],b:&[u8;32]|{if let Some(m)=&l4{m.score(a,b)}else{other.as_ref().unwrap().score(a,b,graph)}};
    let mode=if l4.is_some(){"L4_GRAPH"}else if graph{"GCN"}else{"LINEAR"};
    for feature in ["SHA6","GLYPH_STATS","PERMUTED_STATS"]{
     let s=p.iter().map(|v|{
      let (a,b)=match feature{
       "SHA6"=>(model_score(&g[v.src].pid,&g[v.a].content),model_score(&g[v.src].pid,&g[v.b].content)),
       "GLYPH_STATS"=>(model_score(&f[v.src],&f[v.a]),model_score(&f[v.src],&f[v.b])),
       _=>(model_score(&perm[v.src],&perm[v.a]),model_score(&perm[v.src],&perm[v.b]))
      };sign(a,b)
     }).collect();
     evaluate(name,&format!("{mode}_{feature}"),n,off,&p,&train,&val,&test,s);
    }
   }
  }
 }
 Ok(())
}
fn main()->io::Result<()>{feature_main()}
