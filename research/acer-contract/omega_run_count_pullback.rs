// Pull back run-boundary constraints through the original 40 byte views.
// Only score selection changes. Archive syntax and selected operator remain exact.
// Included in a copy of the pinned original joined-quant main.rs.
type EdgePlan = Vec<(u8, Vec<(usize,usize)>)>;
fn omega_plan(n:usize)->EdgePlan {
    use std::collections::BTreeSet;
    assert!((1..=240).contains(&n));
    let labels:Vec<u8>=(0..n).map(|i|i as u8).collect();
    let mut seen=BTreeSet::new();
    let mut plans=Vec::new();
    for id in 0..40u8 {
        // RNQ N/Q are bijections on each byte, preserving all byte equalities.
        // R reverses the byte order. The remaining operators only permute bytes.
        let p=apply_operator(if id<8 {id&1}else{id},&labels).expect("original operator");
        let mut edges:Vec<_>=p.windows(2).map(|v|{
            let a=usize::from(v[0]);let b=usize::from(v[1]);(a.min(b),a.max(b))
        }).collect();
        edges.sort_unstable();
        if seen.insert(edges.clone()){plans.push((id,edges));}
    }
    plans
}
fn omega_select(sample:&[u8],plans:&EdgePlan)->(u8,usize,usize){
    let mut best=(usize::MAX,0u8);
    let mut checks=0;
    let mut stopped=0;
    for (id,edges) in plans{
        let mut score=0;
        for &(a,b) in edges{
            checks+=1;
            score+=usize::from(sample[a]!=sample[b]);
            // IDs ascend: equal scores cannot displace the current winner.
            if score>=best.0{stopped+=1;break;}
        }
        if (score,*id)<best{best=(score,*id);}
    }
    (best.1,checks,stopped)
}
fn choose_operator(x:&[u8])->u8 {
    use std::{cell::RefCell,collections::BTreeMap};
    thread_local!{static PLANS:RefCell<BTreeMap<usize,EdgePlan>>=RefCell::new(BTreeMap::new());}
    let sample=&x[..x.len().min(240)];
    if sample.is_empty(){return 0;}
    PLANS.with(|p|omega_select(sample,p.borrow_mut().entry(sample.len()).or_insert_with(||omega_plan(sample.len()))).0)
}
fn omega_verify(){
    let mut count=0u64;let mut score_checks=0u64;let mut early=0u64;
    let mut seed=123456789u64;
    for n in 1..=240{
        let p=omega_plan(n);
        for k in 0..16{
            let mut x=Vec::with_capacity(n);
            for j in 0..n{
                seed^=seed<<13;seed^=seed>>7;seed^=seed<<17;
                x.push(match k{0=>0,1=>(j%3) as u8,2=>(j/7) as u8,_=>(seed>>(k%8)) as u8});
            }
            let want=(0..40u8).min_by_key(|&id|(run_count(&apply_operator(id,&x).unwrap()),id)).unwrap();
            let (got,c,e)=omega_select(&x,&p);
            assert_eq!(want,got);score_checks+=c as u64;early+=e as u64;count+=1;
        }
    }
    println!("OMEGA_SELECTOR|status=PASS|cases={count}|comparison_checks={score_checks}|early_stops={early}|plans_240={}|original_plans=40|json=0",omega_plan(240).len());
}
