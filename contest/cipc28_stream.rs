// Source-pinned experimental wrapper. No original Crown or Q-PRISM function
// is modified. The match-address repair is an explicitly separate arm.
#![forbid(unsafe_code)]
#[allow(dead_code,unused_variables)]
mod original {
    include!(env!("CROWN_SOURCE"));
    use super::{prism,history::History};
    use std::io::{Read,Write};
    fn position(n:usize)->u64{u64::try_from(n).unwrap().checked_add(1).unwrap()}


    const SIZES:[usize;4]=[256,1024,4096,16384];
    #[repr(C)]
    #[derive(Clone,Copy)]
    struct Node { p:u16, n:u16, weight:u16, reserved:u16 }
    impl Node {
        fn new()->Self{Self{p:32768,n:0,weight:0,reserved:0}}
        fn blend(self,parent:i32)->i32{
            (parent+((i64::from(self.weight)*(i64::from(self.p)-i64::from(parent)))/65536) as i32).clamp(1,65534)
        }
        fn observe(&mut self,bit:i32,parent:i32,mixed:i32){
            let target=i64::from(bit)*65536;
            let grad=(target-i64::from(mixed))*(i64::from(self.p)-i64::from(parent))/4194304;
            self.weight=(i64::from(self.weight)+grad).clamp(0,32768) as u16;
            let rate=if self.n<30{131072/(2*i64::from(self.n)+3)}else{2048};
            self.p=(i64::from(self.p)+(target-i64::from(self.p))*rate/65536).clamp(1,65534) as u16;
            self.n=self.n.saturating_add(1);
        }
    }
    struct Hierarchy {
        levels:Vec<Vec<Node>>,
        route:usize,
        parent:[i32;4],
        mixed:[i32;4],
        indices:[usize;4],
        prism_route:bool,
    }
    fn hash_part(h:u32,x:u32)->u32{(h^x).wrapping_mul(16777619)}
    impl Hierarchy {
        fn new(depth:usize,prism_route:bool)->Self{
            Self{levels:SIZES[..depth].iter().map(|&n|vec![Node::new();n]).collect(),
                route:0,parent:[0;4],mixed:[0;4],indices:[0;4],prism_route}
        }
        fn begin(&mut self,hist:&[u8]){
            if self.levels.is_empty(){return;}
            let mut b=[0u8;5];let n=hist.len().min(5);
            b[5-n..].copy_from_slice(&hist[hist.len()-n..]);
            let mut h=2166136261u32;
            if self.prism_route{
                // Original 5 bytes -> 4 ten-bit glyphs. This is bijective,
                // then the *new* routing hash picks nested expert addresses.
                for g in prism::encode(&b){h=hash_part(h,u32::from(g));}
            }else{
                for x in b{h=hash_part(h,u32::from(x));}
            }
            h^=h>>16;h=h.wrapping_mul(0x85ebca6b);h^=h>>13;
            self.route=(h as usize&63)<<8;
        }
        fn predict(&mut self,p0:i32,prefix:usize)->i32{
            let addr=self.route|prefix;let mut p=p0;
            for (i,level) in self.levels.iter().enumerate(){
                let index=addr&(level.len()-1);
                self.indices[i]=index;self.parent[i]=p;
                p=level[index].blend(p);self.mixed[i]=p;
            }
            p
        }
        fn observe(&mut self,bit:i32){
            for (i,level) in self.levels.iter_mut().enumerate(){
                level[self.indices[i]].observe(bit,self.parent[i],self.mixed[i]);
            }
        }
        fn state_bytes(&self)->usize{
            self.levels.iter().map(|v|v.len()*std::mem::size_of::<Node>()).sum()
        }
        fn visited(&self)->Vec<usize>{
            self.levels.iter().map(|v|v.iter().filter(|n|n.n!=0).count()).collect()
        }
    }
    fn key(xs:impl Iterator<Item=u8>)->u64{
        xs.fold(0u64,|h,x|h.wrapping_mul(0x01000193).wrapping_add(u64::from(x)+1)&0xffffffff)
    }
    fn begin(m:&mut Model,repair:bool){
        m.begin_symbol();
        // In repaired mode the prior occurrence is read *before* the
        // current context is recorded. The original predictor itself runs.
        if repair&&m.hist.len()>=MO{
            let n=m.hist.len();let k=key(m.hist.recent()[m.hist.recent().len()-MO..].iter().copied());
            m.mpos.insert(k,n);
        }
    }
    fn finish_symbol(m:&mut Model,s:i32,repair:bool){
        if repair&&m.hist.len()+1>=MO{
            let k=key(m.hist.recent()[m.hist.recent().len()-(MO-1)..].iter().copied().chain(std::iter::once(s as u8)));
            let old=m.mpos.get(&k).copied();
            m.update_symbol(s);
            // Undo only the original premature insertion, retaining other
            // original model updates and the previously stored occurrence.
            match old{Some(pos)=>{m.mpos.insert(k,pos);},None=>{m.mpos.remove(&k);}}
        }else{m.update_symbol(s);}
    }
    // Fixed allocation. A tag collision is not treated as a sequence match.
    // Entry positions use plus-one sentinel; the tested input extent fits u32.
    #[derive(Clone,Copy)]
    struct MatchEntry { key:u32, pos_plus_one:u64 }
    struct BoundedMatch { table:Vec<MatchEntry>, overwrites:u64, rejected:u64 }
    impl BoundedMatch {
        fn new(bits:usize)->Self{
            Self{table:if bits==0{Vec::new()}else{vec![MatchEntry{key:0,pos_plus_one:0};1usize<<bits]},overwrites:0,rejected:0}
        }
        fn begin(&mut self,m:&mut Model){
            m.begin_symbol();
            let n=m.hist.len();
            if n<MO{return;}
            let k=key(m.hist.recent()[m.hist.recent().len()-MO..].iter().copied()) as u32;
            let ix=((k^(k>>16)) as usize)&(self.table.len()-1);
            let old=self.table[ix];
            if old.pos_plus_one!=0 && old.key!=k{self.overwrites+=1;}
            if m.match_ptr<0 && old.pos_plus_one!=0 && old.key==k{
                let p=usize::try_from(old.pos_plus_one-1).unwrap();
                if p>=MO && p<n && m.hist.matches_recent(p,MO){
                    m.match_ptr=p as i64;m.match_len=MO;
                    m.pred_glyph=i32::from(m.hist.get(p));
                }else{self.rejected+=1;}
            }
            self.table[ix]=MatchEntry{key:k,pos_plus_one:position(n)};
        }
        fn finish(&mut self,m:&mut Model,s:i32){
            m.update_symbol(s);
            // Original method inserts the just-observed key. Retain none of
            // those entries; the bounded table is the only match dictionary.
            m.mpos.clear();
        }
        fn meter(&self,mode:u8,phase:&str){
            println!("BOUNDED_MATCH|mode={mode}|phase={phase}|slots={}|table_bytes={}|overwrites={}|rejected={}",self.table.len(),self.table.len()*std::mem::size_of::<MatchEntry>(),self.overwrites,self.rejected);
        }
    }
    // Calibrate the original Crown logit, not the marginal bit frequency.
    // Five mixture components: unchanged Crown plus four correction floors.
    // Positive finite precision weights and deterministic fixed-share posterior.
    const MASS:u64=1<<24;
    const GROUPS:usize=8*8*2;
    #[derive(Clone,Copy)]
    struct Correction{offset:i32,observations:u32}
    struct Calibrated {
        nodes:Vec<Vec<Correction>>, weights:Vec<[u64;5]>,
        probabilities:[i32;5], indices:[usize;4], route:usize,
        group:usize, mode:u8, changes:u64, bits:u64, floor_mass:[u64;5],
    }
    impl Calibrated {
        fn new(mode:u8)->Self{
            let active=mode>=11;
            Self{nodes:if active{SIZES.iter().map(|&n|vec![Correction{offset:0,observations:0};n]).collect()}else{Vec::new()},
                weights:if active{vec![[MASS*15/16,MASS/64,MASS/64,MASS/64,MASS/64];GROUPS]}else{Vec::new()},
                probabilities:[32768;5],indices:[0;4],route:0,group:0,mode,changes:0,bits:0,floor_mass:[0;5]}
        }
        fn begin(&mut self,hist:&[u8]){
            if self.nodes.is_empty(){return;}
            let mut b=[0u8;5];let n=hist.len().min(5);
            b[5-n..].copy_from_slice(&hist[hist.len()-n..]);
            let mut h=2166136261u32;
            if self.mode==13{for x in b{h=hash_part(h,u32::from(x));}}
            else{for g in prism::encode(&b){h=hash_part(h,u32::from(g));}}
            h^=h>>16;h=h.wrapping_mul(0x85ebca6b);h^=h>>13;
            self.route=h as usize;
        }
        fn predict(&mut self,tb:&Tables,p:i32,prefix:usize,j:usize,matched:bool)->i32{
            if self.nodes.is_empty(){return p;}
            let confidence=(p as usize*8/65536).min(7);
            self.group=(j*8+confidence)*2+usize::from(matched);
            self.probabilities=[p;5];
            // Context address includes baseline confidence and the match flag.
            // Fixed route folds across floors; no extra transmitted selectors.
            let address=(self.route<<8)^prefix^(confidence<<5)^((matched as usize)<<7);
            let s=tb.stretch(p);
            for (i,level) in self.nodes.iter().enumerate(){
                let k=address&(level.len()-1);self.indices[i]=k;
                let node=level[k];
                let offset=node.offset/256;
                let active_depth=match self.mode{14=>1,15=>2,16=>3,_=>4};
                let alt=if node.observations>=8 && i<active_depth{
                    tb.squash((s+offset).clamp(-2047,2047)).clamp(1,65534)
                }else{p};
                self.probabilities[i+1]=alt;
            }
            let w=self.weights[self.group];
            let mixed=if self.mode==12&&matched{p}else{
                let sum=w.iter().zip(self.probabilities).map(|(&w,p)|w*p as u64).sum::<u64>();
                ((sum+MASS/2)/MASS).clamp(1,65534) as i32
            };
            self.bits+=1;self.changes+=u64::from(mixed!=p);
            for (v,w) in self.floor_mass.iter_mut().zip(w){*v+=w;}
            mixed
        }
        fn observe(&mut self,bit:i32){
            if self.nodes.is_empty(){return;}
            let w=&mut self.weights[self.group];
            let mut products=[0u64;5];
            for i in 0..5{
                let p=self.probabilities[i] as u64;
                products[i]=w[i]*if bit==1{p}else{65536-p};
            }
            let total=products.iter().sum::<u64>();
            // Fixed share prevents permanent extinction; finite precision
            // is explicit, not an exact theoretical regret guarantee.
            let mut assigned=0;
            for i in 1..5{
                w[i]=(products[i]*(MASS-5)/total).max(1);assigned+=w[i];
            }
            w[0]=MASS-assigned;
            // Slow correction of logit in original stretch units, Q8.
            for (i,level) in self.nodes.iter_mut().enumerate(){
                let node=&mut level[self.indices[i]];
                let p=self.probabilities[i+1];
                let error=(bit*65536-p) as i64;
                let rate=if node.observations<32{16}else{4};
                node.offset=(i64::from(node.offset)+error*rate/256).clamp(-131072,131072) as i32;
                node.observations=node.observations.saturating_add(1);
            }
        }
        fn meter(&self,mode:u8,phase:&str){
            let bytes=self.nodes.iter().map(|v|v.len()*std::mem::size_of::<Correction>()).sum::<usize>()+self.weights.len()*std::mem::size_of::<[u64;5]>();
            let masses=self.floor_mass.iter().map(u64::to_string).collect::<Vec<_>>().join(",");
            println!("CALIBRATED_METER|mode={mode}|phase={phase}|state_bytes={bytes}|bits={}|changed={}|mass_sums={masses}",self.bits,self.changes);
        }
    }
    // CIPC26: frozen probability expert, calibrated causally against Crown.
    // All entries are the original 12-bit order-two probabilities.
    struct Collective<'a>{key:Option<&'a [u16]>,weights:[u64;128],group:usize,p:u64,q:u64,changed:u64}
    impl<'a> Collective<'a>{
        fn new(key:Option<&'a [u16]>)->Self{
            Self{key,weights:[4096;128],group:0,p:32768,q:32768,changed:0}
        }
        fn predict(&mut self,hist:&[u8],prefix:usize,j:usize,matched:bool,p:i32)->i32{
            let Some(key)=self.key else{return p;};
            let n=hist.len();let a=if n>=2{hist[n-2] as usize}else{0};
            let b=if n>=1{hist[n-1] as usize}else{0};
            self.group=(j*8+(p as usize*8/65536).min(7))*2+usize::from(matched);
            self.p=p as u64;self.q=16*u64::from(key[((a<<8)|b)*256+prefix]);
            let w=self.weights[self.group];
            let z=((self.p*(65536-w)+self.q*w+32768)/65536).clamp(1,65534) as i32;
            self.changed+=u64::from(z!=p);z
        }
        fn observe(&mut self,bit:i32){
            if self.key.is_none(){return;}
            let w=self.weights[self.group];let (p,q)=if bit==1{(self.p,self.q)}else{(65536-self.p,65536-self.q)};
            let x=w*q;let y=(65536-w)*p;
            // Bounded positive fixed share: base Crown never extinguished.
            self.weights[self.group]=(1+x*65534/(x+y)).clamp(1,32768);
        }
        fn meter(&self,phase:&str){
            println!("COLLECTIVE_METER|phase={phase}|enabled={}|changed={}|weight_sum={}",u8::from(self.key.is_some()),self.changed,self.weights.iter().sum::<u64>());
        }
    }
    fn match_bits(mode:u8)->usize{match mode{8|10..=16=>20,9=>14,_=>0}}
    fn settings(mode:u8)->(bool,usize,bool){
        match mode{
            0=>(false,0,false),1=>(true,0,false),
            2..=5=>(true,usize::from(mode-1),true),
            6=>(true,4,false),7=>(false,4,true),
            8|9=>(true,4,true),10..=16=>(true,0,false),
            _=>panic!("unknown hierarchy mode")
        }
    }
    fn report(mode:u8,h:&Hierarchy,matches:u64,phase:&str){
        let visit=h.visited().iter().map(usize::to_string).collect::<Vec<_>>().join(",");
        println!("HIERARCHY_METER|mode={mode}|phase={phase}|expert_state_bytes={}|visited={visit}|match_symbols={matches}",h.state_bytes());
    }
    struct StreamDec<R:Read>{x1:u32,x2:u32,x:u32,reader:R}
    impl<R:Read> StreamDec<R>{
        fn next(reader:&mut R)->u32{let mut b=[0];loop{match reader.read(&mut b){Ok(0)=>return 0,Ok(1)=>return u32::from(b[0]),Err(e) if e.kind()==std::io::ErrorKind::Interrupted=>continue,Err(e)=>panic!("range read {e}"),_=>unreachable!()}}}
        fn new(mut reader:R)->Self{let mut x=0;for _ in 0..4{x=(x<<8)|Self::next(&mut reader);}Self{x1:0,x2:0xffffffff,x,reader}}
        fn decode(&mut self,p:i32)->i32{
            let range=u64::from(self.x2-self.x1);let mut mid=self.x1+((range*p as u64)>>16) as u32;
            if mid<self.x1{mid=self.x1;}if mid>=self.x2{mid=self.x2-1;}
            let bit=if self.x<=mid{1}else{0};if bit==1{self.x2=mid;}else{self.x1=mid+1;}
            while (self.x1^self.x2)&0xff000000==0{self.x1<<=8;self.x2=(self.x2<<8)|0xff;self.x=(self.x<<8)|Self::next(&mut self.reader);}
            bit
        }
    }
    const CHUNK:usize=1<<20;
    pub fn encode_stream<R:Read,W:Write>(mut source:R,mut sink:W,n:usize,prior:Option<&[u16]>) {
        let mode=11;let mut m=Model::new(256,10);let mut h=Hierarchy::new(0,false);
        let mut bounded=BoundedMatch::new(20);let mut cal=Calibrated::new(mode);
        let mut collective=Collective::new(prior);let mut enc=Enc::new();let b=m.b;let mut matches=0u64;
        let mut buf=vec![0;CHUNK];let mut count=0usize;let mut emitted=0u64;
        while count<n{
            let size=(n-count).min(CHUNK);source.read_exact(&mut buf[..size]).expect("source length");
            for &byte in &buf[..size]{
                bounded.begin(&mut m);h.begin(m.hist.recent());cal.begin(m.hist.recent());
                matches+=u64::from(m.pred_glyph>=0);let mut c=1usize;
                for j in 0..b{
                    let bit=(i32::from(byte)>>(b-1-j))&1;
                    let p=h.predict(m.predict_bit(c,j),c);
                    let p=cal.predict(&m.tb,p,c,j as usize,m.match_ptr>=0);
                    let p=collective.predict(m.hist.recent(),c,j as usize,m.match_ptr>=0,p);
                    enc.encode(bit,p);m.update_bit(bit);h.observe(bit);cal.observe(bit);collective.observe(bit);c=(c<<1)|bit as usize;
                }
                bounded.finish(&mut m,i32::from(byte));
            }
            sink.write_all(&enc.out).expect("write range bytes");emitted+=enc.out.len() as u64;enc.out.clear();count+=size;
            if count==n||count%(100*CHUNK)==0{println!("STREAM_CHECKPOINT|phase=encode|bytes={count}|emitted={emitted}|matches={matches}");}
        }
        assert_eq!(source.read(&mut buf[..1]).expect("source EOF"),0);
        let tail=enc.flush();sink.write_all(&tail).expect("range finish");sink.flush().expect("flush archive");
        m.hist.finish();report(mode,&h,matches,"encode");bounded.meter(mode,"encode");cal.meter(mode,"encode");collective.meter("encode");
    }
    pub fn decode_stream<R:Read,W:Write>(source:R,mut sink:W,n:usize,prior:Option<&[u16]>){
        let mode=11;let mut m=Model::new(256,10);let mut h=Hierarchy::new(0,false);
        let mut bounded=BoundedMatch::new(20);let mut cal=Calibrated::new(mode);let mut collective=Collective::new(prior);
        let mut dec=StreamDec::new(source);let b=m.b;let mut matches=0u64;let mut buf=Vec::with_capacity(CHUNK);let mut count=0;
        while count<n{
            let size=(n-count).min(CHUNK);
            for _ in 0..size{
                bounded.begin(&mut m);h.begin(m.hist.recent());cal.begin(m.hist.recent());matches+=u64::from(m.pred_glyph>=0);let mut c=1usize;
                for j in 0..b{
                    let p=h.predict(m.predict_bit(c,j),c);let p=cal.predict(&m.tb,p,c,j as usize,m.match_ptr>=0);
                    let p=collective.predict(m.hist.recent(),c,j as usize,m.match_ptr>=0,p);
                    let bit=dec.decode(p);m.update_bit(bit);h.observe(bit);cal.observe(bit);collective.observe(bit);c=(c<<1)|bit as usize;
                }
                let byte=(c-(1<<b)) as u8;buf.push(byte);bounded.finish(&mut m,i32::from(byte));
            }
            sink.write_all(&buf).expect("write decoded bytes");buf.clear();count+=size;
            if count==n||count%(100*CHUNK)==0{println!("STREAM_CHECKPOINT|phase=decode|bytes={count}|matches={matches}");}
        }
        sink.flush().expect("flush decoded body");m.hist.finish();report(mode,&h,matches,"decode");bounded.meter(mode,"decode");cal.meter(mode,"decode");collective.meter("decode");
    }
    pub fn address_check(){
        assert!(usize::BITS>=64);
        for n in [0u64,4294967294,4294967295,4294967296,10000000000,15056270056]{
            let e=MatchEntry{key:17,pos_plus_one:position(usize::try_from(n).unwrap())};assert_eq!(e.pos_plus_one-1,n);
        }
        println!("ADDRESS64|cases=6|highest=15056270056|status=PASS");
    }
    pub fn digest(b:&[u8])->String{sha256(b)}
    pub fn baseline(b:&[u8])->Vec<u8>{compress(b,10)}
}
mod sha256 {
    pub fn hash_bytes(data:&[u8])->String{super::original::digest(data)}
}
#[allow(dead_code)]
#[path="../upstream-pnp/native/src/prism.rs"]
mod prism;

#[path="cipc28_history.rs"] mod history;
fn main(){
    let a=std::env::args().collect::<Vec<_>>();
    if a[1]=="prism-check"{
        assert_eq!(prism::encode(&[1,2,3,4,5]),[4,32,193,5]);
        for x in 0..=65535u16{
            let b=x.to_be_bytes();
            assert_eq!(prism::decode(&prism::encode(&b),2).unwrap(),b);
        }
        assert!(prism::decode(&[1024],1).is_err());
        assert!(prism::decode(&[1021],1).is_err());
        println!("PRISM_CHECK|roundtrips=65536|negative=2|status=PASS");return;
    }
    if a[1]=="address-check"{original::address_check();return;}
    use std::io::{Read,Write,BufReader,BufWriter};
    assert_eq!(a.len(),6);let n:usize=a[5].parse().expect("explicit source length");
    assert!(n>0&&n<=20_000_000_000usize);
    let prior=if a[4]=="cold"{None}else{let raw=std::fs::read(&a[4]).unwrap();assert_eq!(raw.len(),33554432);
        let v:Vec<u16>=raw.chunks_exact(2).map(|b|u16::from_le_bytes([b[0],b[1]])).collect();
        assert!(v.iter().all(|&x|(1..=4095).contains(&x)));Some(v)};
    let mut src=BufReader::with_capacity(1<<20,std::fs::File::open(&a[2]).unwrap());
    let mut dst=BufWriter::with_capacity(1<<20,std::fs::File::create(&a[3]).unwrap());
    if a[1]=="encode"{
        dst.write_all(&(n as u64).to_le_bytes()).unwrap();dst.write_all(&[11]).unwrap();
        original::encode_stream(src,dst,n,prior.as_deref());
    }else{assert_eq!(a[1],"decode");let mut header=[0;9];src.read_exact(&mut header).unwrap();
        assert_eq!(u64::from_le_bytes(header[..8].try_into().unwrap()),n as u64);assert_eq!(header[8],11);
        original::decode_stream(src,dst,n,prior.as_deref());
    }
}
