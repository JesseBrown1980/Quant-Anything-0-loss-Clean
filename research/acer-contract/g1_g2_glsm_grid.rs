#![forbid(unsafe_code)]
// Source-derived pure plane primitives. Input fingerprints and squashed JL
// signal are already prepared; the original quant bus/packing is not ported.
// G2 assumes exactly 64 valid fingerprint bits and 16 authority bits.
const Q:i64=10_000;
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
enum State { Described, EdgeMined, PathFound, MistakeFlagged, Converged }
fn edge_weight(authority:u16,jl_q:i64,empty_endpoints:bool)->Option<i64>{
    if !(0..=Q).contains(&jl_q){return None;}
    if empty_endpoints{return Some(Q/2);}
    // floor of (popcount/16 + supplied JL signal)/2 on Q grid.
    Some((i64::from(authority.count_ones())*Q+16*jl_q)/32)
}
fn score_numerator(fp:u64,seed:u64,authority:u16)->u64{
    let same=64-u64::from((fp^seed).count_ones());
    // 0.7*same/64+0.3*auth/16, exact denominator 640.
    7*same+12*u64::from(authority.count_ones())
}
fn best_prefix(path:&[(u64,u16)],seed:u64)->Option<(usize,u64)>{
    let mut sum=0;
    let mut best:Option<(usize,u64)>=None;
    for (i,&(fp,auth)) in path.iter().enumerate(){
        sum+=score_numerator(fp,seed,auth);
        let len=i+1;
        if best.map_or(true,|(n,s)| u128::from(sum)*(n as u128)>=u128::from(s)*(len as u128)){
            best=Some((len,sum));
        }
    }
    best
}
fn transition(prev:State,signals:Option<(i64,i64,i64)>)->State{
    let Some((edge,path,gain))=signals else{return prev;};
    match prev{
        State::Described if edge>0 => State::EdgeMined,
        State::EdgeMined if path>=Q/2 => State::PathFound,
        State::PathFound if gain<0 => State::MistakeFlagged,
        State::PathFound if gain>=Q/2 => State::Converged,
        State::MistakeFlagged if path>=Q/2 => State::PathFound,
        _=>prev
    }
}
fn main(){
    for count in 0..=16_u32{
        let mask=((1_u32<<count)-1) as u16;
        for jl in 0..=Q{
            let w=edge_weight(mask,jl,false).unwrap();
            assert!((0..=Q).contains(&w));
            assert_eq!(w,(i64::from(count)*Q+16*jl)/32);
        }
    }
    assert_eq!(edge_weight(0,0,true),Some(5000));
    assert!(edge_weight(0,-1,false).is_none());
    for matches in 0..=64_u32{
        let fp=if matches==64{u64::MAX}else{(1_u64<<matches)-1};
        for count in 0..=16_u32{
            let mask=((1_u32<<count)-1) as u16;
            assert_eq!(score_numerator(fp,u64::MAX,mask),7*u64::from(matches)+12*u64::from(count));
        }
    }
    assert_eq!(best_prefix(&[],0),None);
    assert_eq!(best_prefix(&[(0,0),(0,0),(u64::MAX,0)],0),Some((2,896)));
    assert_eq!(best_prefix(&[(u64::MAX,0),(0,u16::MAX)],0),Some((2,640)));
    use State::*;
    let states=[Described,EdgeMined,PathFound,MistakeFlagged,Converged];
    let values=[-1,0,1,4999,5000,5001,10000];
    let mut checks=0;
    for state in states{
        assert_eq!(transition(state,None),state);
        for e in values{for p in values{for g in values{
            let expected=match state{
                Described=>if e>0{EdgeMined}else{Described},
                EdgeMined=>if p>=5000{PathFound}else{EdgeMined},
                PathFound=>if g<0{MistakeFlagged}else if g>=5000{Converged}else{PathFound},
                MistakeFlagged=>if p>=5000{PathFound}else{MistakeFlagged},
                Converged=>Converged
            };
            assert_eq!(transition(state,Some((e,p,g))),expected);
            checks+=1;
        }}}
    }
    let mut s=Described;
    for (e,p,g,next) in [(8000,1000,0,EdgeMined),(8000,7000,0,PathFound),(8000,7000,-3000,MistakeFlagged),(9000,9000,1000,PathFound),(9000,9000,8000,Converged)]{
        s=transition(s,Some((e,p,g)));assert_eq!(s,next);
    }
    println!("ACER_PLANES|g1_grid_cases=170017|g2_grid_cases=1105|glsm_cases={checks}|missing_signals=5|canonical_walk=PASS|scope=PURE_PRIMITIVES_PREQUANTIZED_INPUT|bus_parity=NOT_RUN|neural_inference=NOT_RUN");
}
