#![forbid(unsafe_code)]
// Exact shared concatenation DAG for the accepted recursive bank format.
// No claim of arbitrary tensor-network compression or of lossless size gain.
use std::{collections::{BTreeMap,BTreeSet},env,fs,io};
type Pair=(usize,usize);
type Layers=Vec<Vec<Pair>>;
fn bad()->io::Error { io::Error::new(io::ErrorKind::InvalidData,"invalid catalog") }
fn word(b:&[u8])->usize { usize::from(u16::from_le_bytes([b[0],b[1]])) }
fn base(b:&[u8])->io::Result<Vec<Vec<u8>>> {
    if b.len()!=3080 || &b[..8]!=b"ACERGM01" {return Err(bad());}
    let mut exp=(0..=255_u8).map(|x|vec![x]).collect::<Vec<_>>();
    for p in b[8..].chunks_exact(4) {
        let (a,z)=(word(p),word(&p[2..]));
        if a>=exp.len()||z>=exp.len(){return Err(bad());}
        let mut v=exp[a].clone();v.extend_from_slice(&exp[z]);exp.push(v);
    }
    if exp.iter().collect::<BTreeSet<_>>().len()!=1024 {return Err(bad());}
    Ok(exp)
}
fn parse(b:&[u8],dict_hash:&[u8])->io::Result<Layers> {
    if b.len()<42 || &b[..8]!=b"ACERIX16" || &b[8..40]!=dict_hash{return Err(bad());}
    let depth=word(&b[40..]);
    if depth>16 || b.len()<42+2*depth{return Err(bad());}
    let counts=b[42..42+2*depth].chunks_exact(2).map(word).collect::<Vec<_>>();
    let n:usize=counts.iter().sum();
    if n>1024||counts.iter().any(|&x|x==0||x>512)||b.len()!=42+2*depth+4*n{return Err(bad());}
    let mut pos=42+2*depth;let mut bound=1024;let mut layers=Vec::new();
    for c in counts {
        let mut layer=Vec::new();
        for _ in 0..c {
            let (a,z)=(word(&b[pos..]),word(&b[pos+2..]));pos+=4;
            if a>=bound||z>=bound{return Err(bad());}
            layer.push((a,z));
        }
        bound+=c;layers.push(layer);
    }
    Ok(layers)
}
fn append(out:&mut Vec<u8>,exp:&[Vec<u8>])->io::Result<()> {
    out.extend(u16::try_from(exp.len()-1024).map_err(|_|bad())?.to_le_bytes());
    for v in &exp[1024..] {
        out.extend(u16::try_from(v.len()).map_err(|_|bad())?.to_le_bytes());
        out.extend(v);
    }
    Ok(())
}
fn direct(base:&[Vec<u8>],banks:&[Layers],copies:usize)->io::Result<(Vec<u8>,usize,usize)> {
    let mut out=Vec::new();let mut ops=0;let mut bytes=0;
    for _ in 0..copies {
        for bank in banks {
            let mut exp=base.to_vec();let mut seen=exp.iter().cloned().collect::<BTreeSet<_>>();
            for layer in bank {for &(a,b) in layer {
                let mut v=exp[a].clone();v.extend_from_slice(&exp[b]);
                if v.len()>160||!seen.insert(v.clone()){return Err(bad());}
                ops+=1;bytes+=v.len();exp.push(v);
            }}
            append(&mut out,&exp)?;
        }
    }
    Ok((out,ops,bytes))
}
struct Shared {
    exp:Vec<Vec<u8>>,
    ids:BTreeMap<Vec<u8>,usize>,
    pairs:BTreeMap<Pair,usize>,
    ops:usize,
    bytes:usize,
    hits:usize,
}
impl Shared {
    fn new(base:&[Vec<u8>])->Self{
        Self{exp:base.to_vec(),ids:base.iter().cloned().enumerate().map(|(i,b)|(b,i)).collect(),
             pairs:BTreeMap::new(),ops:0,bytes:0,hits:0}
    }
    fn intern(&mut self,a:usize,b:usize)->io::Result<usize>{
        if let Some(&id)=self.pairs.get(&(a,b)){self.hits+=1;return Ok(id);}
        let mut v=self.exp[a].clone();v.extend_from_slice(&self.exp[b]);
        if v.len()>160{return Err(bad());}
        self.ops+=1;self.bytes+=v.len();
        let id=if let Some(&id)=self.ids.get(&v){id}else{
            let id=self.exp.len();self.ids.insert(v.clone(),id);self.exp.push(v);id
        };
        self.pairs.insert((a,b),id);
        Ok(id)
    }
    fn replay(&mut self,banks:&[Layers],copies:usize)->io::Result<Vec<u8>>{
        let mut out=Vec::new();
        for _ in 0..copies {for bank in banks {
            let mut map=(0..1024).collect::<Vec<_>>();
            let mut seen=map.iter().copied().collect::<BTreeSet<_>>();
            for layer in bank {for &(a,b) in layer {
                let id=self.intern(map[a],map[b])?;
                if !seen.insert(id){return Err(bad());}
                map.push(id);
            }}
            let exp=map.iter().map(|&i|self.exp[i].clone()).collect::<Vec<_>>();
            append(&mut out,&exp)?;
        }}
        Ok(out)
    }
}
fn main()->io::Result<()>{
    let args=env::args().collect::<Vec<_>>();
    if args.len()!=11{return Err(bad());}
    let base=base(&fs::read(&args[1])?)?;
    let hash=fs::read(&args[2])?;
    if hash.len()!=32{return Err(bad());}
    let banks=args[4..].iter().map(|p|parse(&fs::read(p)?,&hash)).collect::<io::Result<Vec<_>>>()?;
    for copies in [1,3,9,27,81] {
        let (expected,ops,bytes)=direct(&base,&banks,copies)?;
        let mut shared=Shared::new(&base);
        let actual=shared.replay(&banks,copies)?;
        if actual!=expected||shared.ops+shared.hits!=ops{return Err(bad());}
        let path=format!("{}-{copies}.bin",args[3]);fs::write(path,&actual)?;
        println!("SHARED_DAG|copies={copies}|banks={}|direct_concat={ops}|shared_concat={}|cache_hits={}|direct_concat_bytes={bytes}|shared_concat_bytes={}|unique_extra_expansions={}|output_bytes={}|inverse=EXACT|scope=CATALOG_EXPANSION_ONLY",
                 banks.len(),shared.ops,shared.hits,shared.bytes,shared.exp.len()-1024,actual.len());
    }
    Ok(())
}
