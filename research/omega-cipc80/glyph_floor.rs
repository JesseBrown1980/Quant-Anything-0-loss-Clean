//! Integer port of the recovered first-floor candidate and 30-vantage vote rules.
#![forbid(unsafe_code)]
#[path="../acer-contract/cipc23_sha256.rs"] mod sha;
use std::{collections::{BTreeMap,BTreeSet},fs,io};
type Pair=(u16,u16);
const PRIMES:[u64;30]=[11,13,17,19,23,29,31,37,41,43,47,53,59,61,67,71,73,79,83,89,97,101,103,107,109,113,127,131,137,139];
fn base(b:&[u8])->Vec<u16>{
    let mut out=Vec::new();
    for c in b.chunks(5){let mut v=0u64;for i in 0..5{v=(v<<8)|u64::from(*c.get(i).unwrap_or(&0));}for s in [30,20,10,0]{out.push(((v>>s)&1023)as u16);}}
    out
}
fn unbase(t:&[u16],n:usize)->Vec<u8>{
    assert_eq!(t.len(),n.div_ceil(5)*4);let mut b=Vec::new();
    for c in t.chunks_exact(4){let mut v=0u64;for &x in c{assert!(x<1024);v=(v<<10)|u64::from(x);}b.extend(&v.to_be_bytes()[3..]);}
    assert!(b[n..].iter().all(|&x|x==0));b.truncate(n);b
}
fn replace(t:&[u16],p:Pair,id:u16)->Vec<u16>{
    let mut out=Vec::new();let mut i=0;
    while i<t.len(){if i+1<t.len()&&(t[i],t[i+1])==p{out.push(id);i+=2;}else{out.push(t[i]);i+=1;}}out
}
#[derive(Default)]struct Count{raw:i64,actual:i64,last:Option<usize>}
#[derive(Clone,Copy)]struct Candidate{p:Pair,actual:i64,net:i64,forward:i64,reverse:i64,tie:u64}
fn choose(t:&[u16],pass:usize,name:&str)->Option<Candidate>{
    let mut c=BTreeMap::<Pair,Count>::new();let mut left=BTreeMap::<u16,BTreeSet<u16>>::new();let mut right=left.clone();
    for(i,w)in t.windows(2).enumerate(){let p=(w[0],w[1]);let z=c.entry(p).or_default();z.raw+=1;if z.last.map_or(true,|j|i>j+1){z.actual+=1;z.last=Some(i);}left.entry(p.0).or_default().insert(p.1);right.entry(p.1).or_default().insert(p.0);}
    let mut rows:Vec<Candidate>=c.into_iter().map(|(p,z)|{let net=2*z.actual-6;let h=sha::hash_bytes(format!("{name}|{pass}|{}|{}",p.0,p.1).as_bytes());Candidate{p,actual:z.actual,net,forward:z.raw*1024-(left[&p.0].len()+right[&p.1].len())as i64,reverse:z.actual*1024+net,tie:u64::from_str_radix(&h[..8],16).unwrap()}}).collect();
    rows.sort_by_key(|r|(-r.net,-r.actual,r.p));
    if rows.is_empty(){return None;}
    let mut votes=BTreeMap::<Pair,usize>::new();
    for(i,&prime)in PRIMES.iter().enumerate(){
        let key=|r:&Candidate|{let j=((r.tie*prime)%257)as i64;match i%3{0=>(r.forward,r.net,r.actual,j),1=>(r.reverse,r.net,r.forward,j),_=>(i64::from(r.net>0),r.forward.min(r.reverse),r.net,j)}};
        // Python max preserves the first row on a tie, unlike Iterator::max_by_key.
        let mut best=&rows[0];for r in &rows[1..]{if key(r)>key(best){best=r;}}*votes.entry(best.p).or_default()+=1;
    }
    rows.into_iter().filter(|r|votes.contains_key(&r.p)).max_by_key(|r|(votes[&r.p],r.net,r.actual,-i64::from(r.p.0),-i64::from(r.p.1)))
}
fn expand(t:&[u16],rules:&[Pair],n:usize)->Vec<u8>{
    let mut stack:Vec<u16>=t.iter().rev().copied().collect();let mut out=Vec::new();
    let limit=n.div_ceil(5)*4;
    while let Some(x)=stack.pop(){if x<1024{out.push(x);assert!(out.len()<=limit);}else{let(a,b)=rules[usize::from(x-1024)];assert!(a<x&&b<x);stack.push(b);stack.push(a);}assert!(stack.len()<=limit);}
    unbase(&out,n)
}
fn packet(n:usize,rules:&[Pair],t:&[u16])->Vec<u8>{
    let mut b=b"GLYPH800".to_vec();b.extend((n as u32).to_le_bytes());b.extend((rules.len()as u16).to_le_bytes());b.extend((t.len()as u32).to_le_bytes());
    for &(a,z)in rules{b.extend(a.to_le_bytes());b.extend(z.to_le_bytes());}for &x in t{b.extend(x.to_le_bytes());}b
}
fn play(b:&[u8])->Vec<u8>{
    assert_eq!(&b[..8],b"GLYPH800");let n=u32::from_le_bytes(b[8..12].try_into().unwrap())as usize;
    let k=usize::from(u16::from_le_bytes(b[12..14].try_into().unwrap()));let m=u32::from_le_bytes(b[14..18].try_into().unwrap())as usize;
    assert!(n==3078&&k<=30&&m<=n.div_ceil(5)*4);assert_eq!(b.len(),18+4*k+2*m);
    let rules:Vec<Pair>=b[18..18+4*k].chunks_exact(4).map(|w|(u16::from_le_bytes(w[..2].try_into().unwrap()),u16::from_le_bytes(w[2..].try_into().unwrap()))).collect();
    for(i,&(a,z))in rules.iter().enumerate(){assert!(usize::from(a)<1024+i&&usize::from(z)<1024+i);}
    let t:Vec<u16>=b[18+4*k..].chunks_exact(2).map(|w|u16::from_le_bytes(w.try_into().unwrap())).collect();expand(&t,&rules,n)
}
fn main()->io::Result<()>{
    let a:Vec<String>=std::env::args().collect();
    if a[1]=="play"{assert_eq!(a.len(),4);return fs::write(&a[3],play(&fs::read(&a[2])?));}
    assert_eq!(a.len(),5);assert_eq!(a[1],"train");let b=fs::read(&a[2])?;assert_eq!(b.len(),3078);let name=&a[3];let mut t=base(&b);let mut rules=Vec::new();
    for p in 1..=30{if let Some(r)=choose(&t,p,name){if r.net>0{let next=replace(&t,r.p,1024+rules.len()as u16);assert_eq!(t.len()-next.len(),r.actual as usize);rules.push(r.p);t=next;}}assert_eq!(expand(&t,&rules,b.len()),b);}
    let w=packet(b.len(),&rules,&t);assert_eq!(play(&w),b);fs::write(&a[4],w)?;
    println!("GLYPH80|key={name}|passes=30|vantages=30|accepted={}|final_tokens={}|exact=1|scope=first_floor_port",rules.len(),t.len());
    Ok(())
}
