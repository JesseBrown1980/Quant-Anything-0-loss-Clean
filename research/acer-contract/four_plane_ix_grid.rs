#![forbid(unsafe_code)]
use std::io::{self,BufRead};
#[allow(dead_code)]
mod g3 {
    include!("g3_jl_grid.rs");
    pub fn magnitude(fields:[i128;8])->i64{
        score(fields,false).expect("bounded fields") as i64
    }
    pub fn zero_projection(fields:[i128;8])->bool{
        MATRIX.iter().all(|row|row.iter().zip(fields).map(|(&a,b)|a*b).sum::<i128>()==0)
    }
}
#[allow(dead_code)]
mod planes {
    include!("g1_g2_glsm_grid.rs");
    pub fn scores(fp:u64,seed:u64,jl_q:i64)->(i64,i64){
        // No source authority bits are available for an IX candidate.
        let edge=edge_weight(0,jl_q,false).unwrap();
        let (n,s)=best_prefix(&[(fp,0)],seed).unwrap();
        assert_eq!(n,1);
        (edge,(s*10_000/640) as i64)
    }
    pub fn walk(edge:i64,path:i64,gain:i64)->&'static str{
        let mut state=State::Described;
        for _ in 0..3{state=transition(state,Some((edge,path,gain)));}
        match state{
            State::Described=>"DESCRIBED",State::EdgeMined=>"EDGE_MINED",
            State::PathFound=>"PATH_FOUND",State::MistakeFlagged=>"MISTAKE_FLAGGED",
            State::Converged=>"CONVERGED"
        }
    }
}
// G1 uses 1-exp(-d/sqrt(6)). This fixed-point approximation consumes
// the ideal G3 magnitude on Q10000, not the legacy packed JL float array.
// Scale 1e9, 20 alternating Taylor terms, integer truncation each step.
fn squash(d:i64)->i64{
    let scale=1_000_000_000_i128;
    let x=i128::from(d)*408_248_290/10_000;
    assert!((0..=2*scale).contains(&x));
    let mut term=scale;
    let mut exp=scale;
    for k in 1..=20_i128{term=-term*x/(scale*k);exp+=term;}
    ((scale-exp).clamp(0,scale)*10_000/scale) as i64
}
fn main()->io::Result<()>{
    assert_eq!(squash(0),0);
    for line in io::stdin().lock().lines(){
        let line=line?;
        let items:Vec<&str>=line.split_whitespace().collect();
        assert_eq!(items.len(),10);
        let fields:[i128;8]=std::array::from_fn(|i|items[i].parse().expect("integer fields"));
        let fp=u64::from_str_radix(items[8],16).expect("fingerprint");
        let seed=u64::from_str_radix(items[9],16).expect("seed");
        let gain=g3::magnitude(fields);
        let jl=if g3::zero_projection(fields){0}else{squash(gain)};
        let (edge,path)=planes::scores(fp,seed,jl);
        // A negative mask is used only as an experimental proxy for an
        // observed nonpositive byte gain, not an original private mask.
        println!("{edge} {path} {gain} {} {}",planes::walk(edge,path,gain),planes::walk(edge,path,-gain));
    }
    Ok(())
}
