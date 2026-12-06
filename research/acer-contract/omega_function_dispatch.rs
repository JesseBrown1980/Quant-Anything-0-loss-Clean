// Exact classical interface sharing for the original append-only IxBank.
// Phase is trivial (zero) here. Do NOT merge distinct IDs or predictor states.
// The CIPC47 principle is used only as motivation for canonical dispatch.
// Original loader rejects duplicate expansions; every level's outputs are
// strictly newer than all its inputs. Therefore a replacement at level L
// can create new eligible pairs only at levels strictly greater than L.
// Stable original positions preserve the greedy left-to-right tie order.
struct OmegaDispatch {
    left:Vec<Vec<(u16,usize,u16)>>,
    depth:usize,
}
impl OmegaDispatch {
    fn from_levels(levels:&[std::collections::HashMap<(u16,u16),u16>],cap:usize)->Self{
        let mut left=vec![Vec::new();cap];
        let mut bound=1024usize;
        for (l,rules) in levels.iter().enumerate(){
            let mut ids=Vec::new();
            for (&(a,b),&id) in rules{
                assert!(usize::from(a)<bound&&usize::from(b)<bound&&usize::from(id)>=bound&&usize::from(id)<cap);
                assert!(!left[usize::from(a)].iter().any(|&(r,_,_)|r==b));
                left[usize::from(a)].push((b,l,id));
                ids.push(usize::from(id));
            }
            ids.sort_unstable();assert_eq!(ids,(bound..bound+rules.len()).collect::<Vec<_>>());
            bound+=rules.len();
        }
        for r in &mut left{r.sort_unstable_by_key(|&(b,_,_)|b);}
        Self{left,depth:levels.len()}
    }
    fn new(bank:&IxBank)->Self{Self::from_levels(&bank.levels,bank.exp.len())}
    fn find(&self,a:u16,b:u16)->Option<(usize,u16)>{
        self.left[usize::from(a)].iter().find(|&&(r,_,_)|r==b).map(|&(_,l,id)|(l,id))
    }
    fn apply(&self,mut ids:Vec<u16>)->(Vec<u16>,u64,u64){
        let n=ids.len();if n<2||self.depth==0{return(ids,0,0);}
        let mut events=vec![Vec::<usize>::new();self.depth];
        let mut probes=(n-1) as u64;let mut merges=0;
        for (i,p) in ids.windows(2).enumerate(){if let Some((l,_))=self.find(p[0],p[1]){events[l].push(i);}}
        if events.iter().all(Vec::is_empty){return(ids,probes,0);}
        let mut next=(1..=n).collect::<Vec<_>>();
        let mut prev=(0..n).map(|i|if i==0{n}else{i-1}).collect::<Vec<_>>();
        let mut alive=vec![true;n];
        for l in 0..self.depth{
            let mut e=std::mem::take(&mut events[l]);e.sort_unstable();e.dedup();
            for i in e{
                if !alive[i]||next[i]==n{continue;}
                let j=next[i];probes+=1;
                let Some((level,id))=self.find(ids[i],ids[j]) else{continue;};
                if level!=l{continue;}
                ids[i]=id;alive[j]=false;next[i]=next[j];merges+=1;
                if next[i]<n{prev[next[i]]=i;}
                for k in [prev[i],i]{
                    if k<n&&next[k]<n{
                        probes+=1;
                        if let Some((future,_))=self.find(ids[k],ids[next[k]]){
                            assert!(future>l);
                            events[future].push(k);
                        }
                    }
                }
            }
        }
        (ids.into_iter().zip(alive).filter_map(|(x,a)|a.then_some(x)).collect(),probes,merges)
    }
}
fn omega_dispatch_audit(glyph:&str,bank_path:&str,input:&str)->io::Result<()>{
    use std::time::Instant;
    use std::collections::HashMap;
    let mut dict=GlyphDict::load(glyph)?;let bank=IxBank::load(&dict,bank_path)?;
    let plan=OmegaDispatch::new(&bank);
    let rules:usize=bank.levels.iter().map(HashMap::len).sum();
    let active=plan.left.iter().filter(|v|!v.is_empty()).count();
    // Synthetic controls include overlapping repeated symbols, cross-level
    // newly eligible neighbors and same-level non-overlapping pairs.
    let synthetic=vec![HashMap::from([((0,0),1024),((0,1),1025)]),HashMap::from([((1024,1),1026),((1025,1024),1027)]),HashMap::from([((1026,1025),1028)])];
    let synth=OmegaDispatch::from_levels(&synthetic,1029);
    let mut cases=0u64;
    for n in 0..=12{
        for v in 0..(1usize<<n){
            let x=(0..n).map(|i|((v>>i)&1) as u16).collect::<Vec<_>>();
            let mut expected=x.clone();for l in &synthetic{expected=IxBank::replace(&expected,l);}
            assert_eq!(synth.apply(x).0,expected);cases+=1;
        }
    }
    let mut reader=std::io::BufReader::new(std::fs::File::open(input)?);
    let mut b=vec![0u8;W];let mut raw=0u64;let mut frames=0u64;
    let(mut scans,mut probes,mut merges,mut tokens)=(0u64,0u64,0u64,0u64);
    let(mut direct_ns,mut event_ns)=(0u128,0u128);
    loop{
        let n=read_block(&mut reader,&mut b)?;if n==0{break;}
        let base=dict.tokenize(&b[..n]);
        let expected=|mut x:Vec<u16>|{
            let mut visits=0u64;
            for l in &bank.levels{visits+=x.len() as u64;x=IxBank::replace(&x,l);}
            (x,visits)
        };
        let (a,v,z,p,m);
        if frames%2==0{
            let copy=base.clone();let t=Instant::now();(a,v)=expected(copy);direct_ns+=t.elapsed().as_nanos();
            let t=Instant::now();(z,p,m)=plan.apply(base);event_ns+=t.elapsed().as_nanos();
        }else{
            let copy=base.clone();let t=Instant::now();(z,p,m)=plan.apply(copy);event_ns+=t.elapsed().as_nanos();
            let t=Instant::now();(a,v)=expected(base);direct_ns+=t.elapsed().as_nanos();
        }
        assert_eq!(a,z);
        let mut back=Vec::with_capacity(n);for &id in &z{back.extend_from_slice(&bank.exp[usize::from(id)]);}
        assert_eq!(back,&b[..n]);raw+=n as u64;frames+=1;scans+=v;probes+=p;merges+=m;tokens+=z.len() as u64;
    }
    assert_eq!(raw,1_000_000_000);
    println!("OMEGA_FUNCTION_DISPATCH|status=PASS|raw={raw}|frames={frames}|levels={}|rules={rules}|left_interfaces={active}|synthetic_cases={cases}|original_level_visits={scans}|event_pair_probes={probes}|merges={merges}|output_tokens={tokens}|direct_ns={direct_ns}|event_ns={event_ns}|token_sequences_exact=1|phase=TRIVIAL|predictor_merge=0|json=0",bank.levels.len());
    Ok(())
}
