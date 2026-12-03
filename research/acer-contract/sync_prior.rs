// Appended to glyph_rank.rs after its main is renamed. All neural priors
// are source-independent; actual source is only seen by the causal coder.
fn prior_main()->io::Result<()>{
 let g=glyphs();let raw=std::fs::read("work/glyphs.bin")?;
 let groups=raw[8..].chunks_exact(65).map(|x|usize::from(x[0])).collect::<Vec<_>>();
 let mut ps=std::fs::read_dir("work/weights")?.map(|x|x.unwrap().path()).collect::<Vec<_>>();ps.sort();
 ps.retain(|p|!p.to_string_lossy().contains("_run3"));
 assert_eq!(ps.len(),7);
 let mut o=std::fs::File::create("work/NEURAL-PRIOR.bin")?;
 o.write_all(b"ACERPR01")?;
 for n in [256usize,1024]{
  let ng=groups[..n].iter().copied().max().unwrap()+1;
  let mut weights=vec![vec![0u64;n];ng];
  for p in &ps{
   let name=p.file_name().unwrap().to_str().unwrap();
   let l4=if name.starts_with("gslgnn"){Some(gnn_fixed::Model::load(p.to_str().unwrap())?)}else{None};
   let other=if l4.is_none(){Some(Other::load(p))}else{None};
   for (group,w) in weights.iter_mut().enumerate(){
    let i=groups[..n].iter().position(|&x|x==group).unwrap();
    let mut order=(0..n).map(|j|{
     let score=if let Some(m)=&l4{m.score(&g[i].pid,&g[j].content)}else{other.as_ref().unwrap().score(&g[i].pid,&g[j].content,false)};
     (score,j)
    }).collect::<Vec<_>>();
    order.sort_unstable();
    let mut start=0;
    while start<n{
     let mut end=start+1;while end<n&&order[end].0==order[start].0{end+=1;}
     // Tied scores share exactly the same average rank.
     for &(_,j) in &order[start..end]{w[j]+=(start+end-1) as u64;}
     start=end;
    }
   }
  }
  o.write_all(&(n as u16).to_le_bytes())?;o.write_all(&(ng as u16).to_le_bytes())?;
  for &group in &groups[..n]{o.write_all(&[group as u8])?;}
  for w in weights{
   let mut tree=vec![0u64;2*n];
   for (i,&v) in w.iter().enumerate(){tree[n+i]=1+v*16/(14*n as u64);}
   for j in (1..n).rev(){tree[j]=tree[2*j]+tree[2*j+1];}
   for j in 0..n{
    let p=if j==0{2048}else{(4096*tree[2*j+1]/tree[j]).clamp(1,4095) as u16};
    o.write_all(&p.to_le_bytes())?;
   }
  }
  println!("NEURAL_PRIOR|alphabet={n}|groups={ng}|distinct_models=7|source_bytes_seen=0|score_binding=SHA6|ties=AVERAGE_RANK");
 }
 Ok(())
}
fn main()->io::Result<()>{prior_main()}
