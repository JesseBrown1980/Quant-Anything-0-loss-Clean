//! CIPC47 bridge: phase-aware boundary interface quotient.
//! Original source: JesseBrown1980/P-NP, CIPC47-INTERFACE-DISCOVERY-RESULTS.md,
//! Git blob 095bf31d9b4788e0b0565bf1948702049ee0a7cd.
//! This is a native bounded verifier, NOT a port of the full CIPC47 tensor.
//! Use on Crown function interfaces, never to reorder source bytes.
//! A predictor cache additionally requires identical complete causal state,
//! emitted symbols, transition behavior and exact objective; phase equivalence
//! by itself does not establish any of those conditions.
#![forbid(unsafe_code)]
use std::collections::{BTreeMap,BTreeSet};
type Row=[i8;3];
type Eis=(i128,i128);
const PHASE:[Eis;3]=[(1,0),(0,1),(-1,-1)];
fn add((a,b):Eis,(c,d):Eis)->Eis{(a+c,b+d)}
fn mul((a,b):Eis,(c,d):Eis)->Eis{(a*c-b*d,a*d+b*c-b*d)}
fn canon(r:Row)->(Row,usize){
    assert!(r.iter().all(|v|(-1..=2).contains(v)));
    let offset=r.iter().copied().find(|v|*v>=0).unwrap_or(0);
    (r.map(|v|if v<0{-1}else{(v-offset).rem_euclid(3)}),offset as usize)
}
fn brute(a:Row,b:Row)->bool{
    (0..3).any(|d|a.iter().zip(b).all(|(&x,y)| (x==-1&&y==-1)||(x>=0&&y>=0&&(x-y).rem_euclid(3)==d)))
}
fn direct(rows:&[Row],weights:&[Eis])->[Eis;3]{
    let mut out=[(0,0);3];
    for (r,&w) in rows.iter().zip(weights){
        for (j,&p) in r.iter().enumerate(){if p>=0{out[j]=add(out[j],mul(w,PHASE[p as usize]));}}
    }
    out
}
fn grouped(rows:&[Row],weights:&[Eis])->[Eis;3]{
    let mut groups:BTreeMap<Row,Eis>=BTreeMap::new();
    for (&r,&w) in rows.iter().zip(weights){
        let (k,d)=canon(r);
        if k==[-1;3]{continue;}
        let e=groups.entry(k).or_insert((0,0));*e=add(*e,mul(w,PHASE[d]));
    }
    let mut out=[(0,0);3];
    for (r,w) in groups{
        for (j,p) in r.into_iter().enumerate(){if p>=0{out[j]=add(out[j],mul(w,PHASE[p as usize]));}}
    }
    out
}
fn main(){
    let mut rows=Vec::new();
    for a in -1..=2{for b in -1..=2{for c in -1..=2{rows.push([a,b,c]);}}}
    let mut checks=0;let mut incompatible=0;
    let mut classes=BTreeSet::new();
    for &a in &rows{
        let (k,d)=canon(a);
        if a!=[-1;3]{classes.insert(k);}
        assert_eq!(a,k.map(|p|if p<0{-1}else{(p+d as i8).rem_euclid(3)}));
        for &b in &rows{
            let eq=k==canon(b).0;assert_eq!(eq,brute(a,b));checks+=1;
            if a.map(|p|p>=0)==b.map(|p|p>=0)&&!eq{incompatible+=1;}
        }
    }
    assert_eq!((checks,classes.len(),incompatible),(4096,21,810));
    // Explicit negative control: dropping a relative phase is not legal.
    assert_ne!(canon([0,1,2]).0,canon([0,2,1]).0);
    assert_eq!(canon([0,1,2]).0,canon([2,0,1]).0);
    let mut coeffs=0;
    for seed in 0..81i128{
        let weights:Vec<Eis>=(0..64i128).map(|i|((i*17+seed*7)%19-9,(i*11+seed*13)%23-11)).collect();
        assert_eq!(direct(&rows,&weights),grouped(&rows,&weights));coeffs+=3;
    }
    assert_eq!(coeffs,243);
    println!("CIPC47_CROWN_BRIDGE|status=PASS|rows=64|nonzero_classes=21|ordered_pair_checks={checks}|incompatible_equal_masks={incompatible}|weighted_coefficients={coeffs}|native_integer=1|full_tensor_replay=0|predictor_merge=0|json=0");
}
