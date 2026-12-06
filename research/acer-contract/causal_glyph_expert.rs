// Causal bridge from the original frozen glyph catalog to byte-bit prediction.
// This is a NEW expert derived from the original expansions, not a conversion
// of the original lookahead tokenizer or its WidePredictor probabilities.
// Same decoded-prefix automaton at encode and decode. No source lookahead.
struct CausalGlyphExpert {
    go: Vec<[usize;256]>,
    context: Vec<usize>,
    prob: Vec<[u16;256]>,
    state: usize,
}
impl CausalGlyphExpert {
    fn new(exp:&[Vec<u8>],seed:bool)->Self{
        use std::collections::VecDeque;
        let mut go=vec![[usize::MAX;256]];
        let mut prior=vec![[0u32;256]];
        for bytes in exp {
            let mut u=0;
            for &byte in bytes {
                let b=usize::from(byte);
                let mut node=1;
                for j in (0..8).rev(){
                    let bit=(b>>j)&1;
                    // Counts of prefixes in the frozen expansion population.
                    prior[u][node]+=1;
                    node=2*node+bit;
                }
                if go[u][b]==usize::MAX{
                    go[u][b]=go.len();go.push([usize::MAX;256]);prior.push([0;256]);
                }
                u=go[u][b];
            }
        }
        // Branch counts for each internal byte-bit node, from original trie edges.
        // Track multiplicities by a separate pass; leaf index 256..511 is not stored.
        let mut ones=vec![[0u32;256];go.len()];
        for bytes in exp {
            let mut u=0;
            for &byte in bytes {
                let b=usize::from(byte);let mut node=1;
                for j in (0..8).rev(){let bit=(b>>j)&1;ones[u][node]+=bit as u32;node=2*node+bit;}
                u=go[u][b];
            }
        }
        let mut fail=vec![0;go.len()];let mut context=vec![0;go.len()];let mut q=VecDeque::new();
        for b in 0..256{let v=go[0][b];if v==usize::MAX{go[0][b]=0;}else{q.push_back(v);}}
        while let Some(u)=q.pop_front(){
            context[u]=if prior[u][1]>0{u}else{context[fail[u]]};
            for b in 0..256{
                let v=go[u][b];
                if v==usize::MAX{go[u][b]=go[fail[u]][b];}else{fail[v]=go[fail[u]][b];q.push_back(v);}
            }
        }
        let mut prob=vec![[32768;256];go.len()];
        if seed{
            for u in 0..go.len(){for j in 1..256{
                let n=u64::from(prior[u][j]);let k=u64::from(ones[u][j]);
                prob[u][j]=(((k+1)*65536/(n+2)).clamp(1,65534)) as u16;
            }}
        }
        Self{go,context,prob,state:0}
    }
    fn nodes(&self)->usize{self.go.len()}
    fn predict(&self,node:usize)->i32{
        i32::from(self.prob[self.context[self.state]][node])
    }
    fn observe(&mut self,node:usize,bit:u8){
        let p=&mut self.prob[self.context[self.state]][node];
        let old=i32::from(*p);let err=i32::from(bit)*65536-old;
        let d=err/32;
        *p=(old+if d==0{err.signum()}else{d}).clamp(1,65534) as u16;
    }
    fn symbol(&mut self,b:u8){self.state=self.go[self.state][usize::from(b)];}
    fn state_bytes(&self)->Vec<u8>{
        let mut out=(self.state as u64).to_le_bytes().to_vec();
        for r in &self.prob{for p in r{out.extend(p.to_le_bytes());}}
        out
    }
}
const CAUSAL_GLYPH_MAGIC:&[u8;8]=b"TRIGLY01";
fn causal_glyph_cli(mode:&str,glyph:&str,bank_path:&str,input:&str,output:&str)->io::Result<()>{
 let dict=GlyphDict::load(glyph)?;let bank=IxBank::load(&dict,bank_path)?;
 let binding=real_binding(&dict,&bank);
 let mut r=std::io::BufReader::new(std::fs::File::open(input)?);
 let mut out=std::io::BufWriter::new(std::fs::OpenOptions::new().create_new(true).write(true).open(output)?);
 let enc=mode=="glyph-causal-seeded"||mode=="glyph-causal-cold";
 let (seed,n,target)=if enc{
  let (n,h)=cont_hash(input)?;if n!=1_000_000_000{return Err(bad());}
  let seed=mode=="glyph-causal-seeded";let target=cont_unhex(&h)?;
  out.write_all(CAUSAL_GLYPH_MAGIC)?;out.write_all(&[u8::from(seed)])?;out.write_all(&binding)?;out.write_all(&n.to_le_bytes())?;out.write_all(&target)?;
  (seed,n,target)
 }else if mode=="glyph-causal-decode"{
  if &cont_take::<8>(&mut r)?!=CAUSAL_GLYPH_MAGIC{return Err(bad());}
  let s=cont_take::<1>(&mut r)?[0];if s>1||cont_take::<32>(&mut r)?!=binding{return Err(bad());}
  let n=u64::from_le_bytes(cont_take::<8>(&mut r)?);if n!=1_000_000_000{return Err(bad());}
  (s==1,n,cont_take::<32>(&mut r)?)
 }else{return Err(bad());};
 let mut m=CausalGlyphExpert::new(&bank.exp,seed);
 let mut hash=room_core::Sha256::new();let mut left=n;let mut frames=0u64;
 let mut b=vec![0u8;W];
 while left>0{
  let len=left.min(W as u64) as usize;
  if enc{
   let raw=&mut b[..len];r.read_exact(raw)?;
   let mut e=OnlineEnc::new();
   for &x in raw.iter(){
    let mut node=1;
    for j in (0..8).rev(){
     let bit=(x>>j)&1;let p=(m.predict(node)>>4).clamp(1,4095) as u16;
     e.bit(p,bit);m.observe(node,bit);node=2*node+usize::from(bit);
    }
    m.symbol(x);
   }
   let z=e.finish();out.write_all(&(z.len() as u32).to_le_bytes())?;out.write_all(&sha256(raw).0)?;out.write_all(&z)?;hash.update(raw);
  }else{
   let size=cont_u32(&mut r)?;if size<4||size>12*len+16{return Err(bad());}
   let expected=cont_take::<32>(&mut r)?;let mut z=vec![0;size];r.read_exact(&mut z)?;
   let mut d=OnlineDec::new(&z);let raw=&mut b[..len];
   for x in raw.iter_mut(){
    let mut node=1;
    for _ in 0..8{
     let p=(m.predict(node)>>4).clamp(1,4095) as u16;let bit=d.bit(p);m.observe(node,bit);node=2*node+usize::from(bit);
    }
    *x=(node-256) as u8;m.symbol(*x);
   }
   if sha256(raw).0!=expected{return Err(bad());}
   out.write_all(raw)?;hash.update(raw);
  }
  left-=len as u64;frames+=1;
 }
 if r.read(&mut [0;1])?!=0||cont_unhex(&hash.hex())?!=target{return Err(bad());}
 out.flush()?;
 println!("CAUSAL_GLYPH|status=PASS|raw={n}|frames={frames}|seeded={}|trie_nodes={}|state_sha256={}|catalog_bound=1|lookahead=0|original_predictor_equivalence=0|json=0",u8::from(seed),m.nodes(),sha256(&m.state_bytes()).hex());
 Ok(())
}
