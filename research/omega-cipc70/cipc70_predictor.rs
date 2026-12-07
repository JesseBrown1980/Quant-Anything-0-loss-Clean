// Source-pinned experimental wrapper. No original Crown or Q-PRISM function
// is modified. The match-address repair is an explicitly separate arm.
#![forbid(unsafe_code)]
mod trade_bridge;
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
    // CIPC70: original-byte causal case-family expert. No source-dependent
    // dictionary or transformed wire. Normalization only routes predictions.
    #[derive(Clone,Copy)]
    struct OmegaCell { tag:u64, zero:u16, one:u16 }
    struct OmegaPredictor {
        active:bool, table:Vec<OmegaCell>, weight:[u64;128], route:u64,
        slot:usize, tag:u64, group:usize, p:u64, q:u64, hit:bool,
        bits:u64, hits:u64, changes:u64, replacements:u64,
    }
    impl OmegaPredictor {
        fn new(active:bool)->Self {
            Self{active,table:if active{vec![OmegaCell{tag:0,zero:0,one:0};1<<18]}else{Vec::new()},
                weight:[256;128],route:0,slot:0,tag:0,group:0,p:32768,q:32768,hit:false,
                bits:0,hits:0,changes:0,replacements:0}
        }
        fn begin(&mut self,hist:&[u8]) {
            if !self.active{return;}
            let n=hist.len().min(5);
            // Injective packed tag for up to five normalized bytes and length.
            let mut k=n as u64;
            for &b in &hist[hist.len()-n..]{k=(k<<8)|u64::from(b.to_ascii_lowercase());}
            self.route=k;
        }
        fn predict(&mut self,p:i32,prefix:usize,j:usize,matched:bool)->i32 {
            if !self.active{return p;}
            self.bits+=1;
            self.tag=(self.route<<8)|prefix as u64;
            let mut h=self.tag;h^=h>>30;h=h.wrapping_mul(0xbf58476d1ce4e5b9);h^=h>>27;
            h=h.wrapping_mul(0x94d049bb133111eb);h^=h>>31;
            self.slot=(h as usize)&(self.table.len()-1);
            let cell=self.table[self.slot];
            self.hit=cell.tag==self.tag && u32::from(cell.zero)+u32::from(cell.one)>=8;
            self.p=p as u64;self.q=self.p;
            self.group=(j*8+(p as usize*8/65536).min(7))*2+usize::from(matched);
            if !self.hit{return p;}
            self.hits+=1;
            self.q=((u64::from(cell.one)+1)*65536/(u64::from(cell.zero)+u64::from(cell.one)+2)).clamp(1,65534);
            let w=self.weight[self.group];
            let mix=((self.p*(65536-w)+self.q*w+32768)/65536).clamp(1,65534) as i32;
            self.changes+=u64::from(mix!=p);mix
        }
        fn observe(&mut self,bit:i32) {
            if !self.active{return;}
            if self.hit{
                let w=self.weight[self.group];
                let (p,q)=if bit==1{(self.p,self.q)}else{(65536-self.p,65536-self.q)};
                let x=w*q;let y=(65536-w)*p;
                self.weight[self.group]=(1+x*65534/(x+y)).clamp(1,16384);
            }
            let cell=&mut self.table[self.slot];
            if cell.tag!=self.tag{
                self.replacements+=u64::from(cell.zero!=0||cell.one!=0);
                *cell=OmegaCell{tag:self.tag,zero:0,one:0};
            }
            if u32::from(cell.zero)+u32::from(cell.one)>=32768 {
                cell.zero/=2;cell.one/=2;
            }
            if bit==1{cell.one+=1;}else{cell.zero+=1;}
        }
        fn meter(&self,phase:&str){
            println!("OMEGA70|phase={phase}|active={}|bits={}|hits={}|changes={}|replacements={}|state_bytes={}",u8::from(self.active),self.bits,self.hits,self.changes,self.replacements,self.table.len()*std::mem::size_of::<OmegaCell>()+std::mem::size_of::<[u64;128]>());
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
    pub fn encode_stream<R:Read,W:Write>(mut source:R,mut sink:W,n:usize,prior:Option<&[u16]>,omega_enabled:bool,trade_bank:Option<&[u16]>) {
        let mut omega=OmegaPredictor::new(omega_enabled);let mut bridge=super::trade_bridge::Bridge::new(trade_bank);let mode=11;let mut m=Model::new(256,10);let mut h=Hierarchy::new(0,false);
        let mut bounded=BoundedMatch::new(20);let mut cal=Calibrated::new(mode);
        let mut collective=Collective::new(prior);let mut enc=Enc::new();let b=m.b;let mut matches=0u64;
        let mut buf=vec![0;CHUNK];let mut count=0usize;let mut emitted=0u64;
        while count<n{
            let size=(n-count).min(CHUNK);source.read_exact(&mut buf[..size]).expect("source length");
            for &byte in &buf[..size]{
                bounded.begin(&mut m);h.begin(m.hist.recent());cal.begin(m.hist.recent());omega.begin(m.hist.recent());bridge.begin();
                matches+=u64::from(m.pred_glyph>=0);let mut c=1usize;
                for j in 0..b{
                    let bit=(i32::from(byte)>>(b-1-j))&1;
                    let p=h.predict(m.predict_bit(c,j),c);
                    let p=cal.predict(&m.tb,p,c,j as usize,m.match_ptr>=0);
                    let p=collective.predict(m.hist.recent(),c,j as usize,m.match_ptr>=0,p);let p=omega.predict(p,c,j as usize,m.match_ptr>=0);let p=bridge.predict(p,c,j as usize,m.match_ptr>=0);
                    enc.encode(bit,p);m.update_bit(bit);h.observe(bit);cal.observe(bit);collective.observe(bit);omega.observe(bit);bridge.observe(bit);c=(c<<1)|bit as usize;
                }
                bounded.finish(&mut m,i32::from(byte));bridge.byte(byte);
            }
            sink.write_all(&enc.out).expect("write range bytes");emitted+=enc.out.len() as u64;enc.out.clear();count+=size;
            if count==n||count%(100*CHUNK)==0{println!("STREAM_CHECKPOINT|phase=encode|bytes={count}|emitted={emitted}|matches={matches}");}
        }
        assert_eq!(source.read(&mut buf[..1]).expect("source EOF"),0);
        let tail=enc.flush();sink.write_all(&tail).expect("range finish");sink.flush().expect("flush archive");
        m.hist.finish();report(mode,&h,matches,"encode");bounded.meter(mode,"encode");cal.meter(mode,"encode");collective.meter("encode");omega.meter("encode");bridge.meter("encode");
    }
    pub fn decode_stream<R:Read,W:Write>(source:R,mut sink:W,n:usize,prior:Option<&[u16]>,omega_enabled:bool,trade_bank:Option<&[u16]>){
        let mut omega=OmegaPredictor::new(omega_enabled);let mut bridge=super::trade_bridge::Bridge::new(trade_bank);let mode=11;let mut m=Model::new(256,10);let mut h=Hierarchy::new(0,false);
        let mut bounded=BoundedMatch::new(20);let mut cal=Calibrated::new(mode);let mut collective=Collective::new(prior);
        let mut dec=StreamDec::new(source);let b=m.b;let mut matches=0u64;let mut buf=Vec::with_capacity(CHUNK);let mut count=0;
        while count<n{
            let size=(n-count).min(CHUNK);
            for _ in 0..size{
                bounded.begin(&mut m);h.begin(m.hist.recent());cal.begin(m.hist.recent());omega.begin(m.hist.recent());bridge.begin();matches+=u64::from(m.pred_glyph>=0);let mut c=1usize;
                for j in 0..b{
                    let p=h.predict(m.predict_bit(c,j),c);let p=cal.predict(&m.tb,p,c,j as usize,m.match_ptr>=0);
                    let p=collective.predict(m.hist.recent(),c,j as usize,m.match_ptr>=0,p);let p=omega.predict(p,c,j as usize,m.match_ptr>=0);let p=bridge.predict(p,c,j as usize,m.match_ptr>=0);
                    let bit=dec.decode(p);m.update_bit(bit);h.observe(bit);cal.observe(bit);collective.observe(bit);omega.observe(bit);bridge.observe(bit);c=(c<<1)|bit as usize;
                }
                let byte=(c-(1<<b)) as u8;buf.push(byte);bounded.finish(&mut m,i32::from(byte));bridge.byte(byte);
            }
            sink.write_all(&buf).expect("write decoded bytes");buf.clear();count+=size;
            if count==n||count%(100*CHUNK)==0{println!("STREAM_CHECKPOINT|phase=decode|bytes={count}|matches={matches}");}
        }
        sink.flush().expect("flush decoded body");m.hist.finish();report(mode,&h,matches,"decode");bounded.meter(mode,"decode");cal.meter(mode,"decode");collective.meter("decode");omega.meter("decode");bridge.meter("decode");
    }
    // Serialize semantic byte-boundary state, not physical cache or transient bit scratch.
    // Dense arrays are restored against their exact initialized baseline using sparse page masks.
    trait Word: Copy+PartialEq {
        fn put(self,w:&mut impl Write);
        fn get(r:&mut impl Read)->Self;
    }
    macro_rules! word {($t:ty)=>{impl Word for $t {
        fn put(self,w:&mut impl Write){w.write_all(&self.to_le_bytes()).unwrap();}
        fn get(r:&mut impl Read)->Self{let mut b=[0;std::mem::size_of::<$t>()];r.read_exact(&mut b).unwrap();<$t>::from_le_bytes(b)}
    }};}
    word!(u8);word!(u16);word!(u32);word!(u64);word!(i32);word!(i64);
    fn usize_put(v:usize,w:&mut impl Write){(v as u64).put(w);}
    fn usize_get(r:&mut impl Read)->usize{usize::try_from(u64::get(r)).unwrap()}
    fn sparse_save<T:Word>(v:&[T],default:T,w:&mut impl Write){
        usize_put(v.len(),w);
        for page in v.chunks(256){
            let mut mask=[0u8;32];for (i,&x) in page.iter().enumerate(){if x!=default{mask[i/8]|=1<<(i%8);}}
            w.write_all(&mask).unwrap();
            for (i,&x) in page.iter().enumerate(){if mask[i/8]&(1<<(i%8))!=0{x.put(w);}}
        }
    }
    fn sparse_load<T:Word>(v:&mut [T],default:T,r:&mut impl Read){
        assert_eq!(usize_get(r),v.len());
        for page in v.chunks_mut(256){
            let mut mask=[0u8;32];r.read_exact(&mut mask).unwrap();
            for (i,x) in page.iter_mut().enumerate(){*x=if mask[i/8]&(1<<(i%8))!=0{let y=T::get(r);assert!(y!=default);y}else{default};}
            for i in page.len()..256{assert_eq!(mask[i/8]&(1<<(i%8)),0);}
        }
    }
    fn full_save<T:Word>(v:&[T],w:&mut impl Write){usize_put(v.len(),w);for &x in v{x.put(w);}}
    fn full_load<T:Word>(v:&mut [T],r:&mut impl Read){assert_eq!(usize_get(r),v.len());for x in v{*x=T::get(r);}}
    fn save_state(m:&Model,b:&BoundedMatch,c:&Calibrated,k:&Collective<'_>,e:&Enc,matches:u64,emitted:u64,path:&str){
        assert!(m.mpos.is_empty()&&e.out.is_empty());
        let mut w=std::io::BufWriter::with_capacity(1<<20,std::fs::OpenOptions::new().create_new(true).write(true).open(path).unwrap());
        w.write_all(b"CROWN29A").unwrap();usize_put(m.hist.len(),&mut w);emitted.put(&mut w);matches.put(&mut w);
        (k.key.is_some() as u8).put(&mut w);e.x1.put(&mut w);e.x2.put(&mut w);
        for v in &m.t{sparse_save(v,32768u16,&mut w);}for v in &m.tn{sparse_save(v,0u8,&mut w);}
        sparse_save(&m.t0,32768,&mut w);sparse_save(&m.t0n,0,&mut w);
        for v in &m.tw{sparse_save(v,32768u16,&mut w);}for v in &m.twn{sparse_save(v,0u8,&mut w);}
        sparse_save(&m.tu,32768,&mut w);sparse_save(&m.tun,0,&mut w);
        sparse_save(&m.w,19660,&mut w);sparse_save(&m.w2,19660,&mut w);
        full_save(&m.apm,&mut w);full_save(&m.apm2,&mut w);
        usize_put(m.seg_pos,&mut w);m.last_delim.put(&mut w);m.match_ptr.put(&mut w);usize_put(m.match_len,&mut w);m.wh.put(&mut w);m.pwh.put(&mut w);
        usize_put(b.table.len(),&mut w);for v in &b.table{v.key.put(&mut w);v.pos_plus_one.put(&mut w);}
        b.overwrites.put(&mut w);b.rejected.put(&mut w);
        for v in &c.nodes{usize_put(v.len(),&mut w);for x in v{x.offset.put(&mut w);x.observations.put(&mut w);}}
        for v in &c.weights{for &x in v{x.put(&mut w);}}
        c.changes.put(&mut w);c.bits.put(&mut w);for &x in &c.floor_mass{x.put(&mut w);}
        for &x in &k.weights{x.put(&mut w);}k.changed.put(&mut w);
        w.flush().unwrap();w.get_ref().sync_all().unwrap();
    }
    fn load_state(m:&mut Model,b:&mut BoundedMatch,c:&mut Calibrated,k:&mut Collective<'_>,e:&mut Enc,path:&str)->(usize,u64,u64){
        let mut r=std::io::BufReader::with_capacity(1<<20,std::fs::File::open(path).unwrap());
        let mut magic=[0;8];r.read_exact(&mut magic).unwrap();assert_eq!(&magic,b"CROWN29A");
        let n=usize_get(&mut r);let emitted=u64::get(&mut r);let matches=u64::get(&mut r);
        assert_eq!(u8::get(&mut r),k.key.is_some() as u8);
        e.x1=u32::get(&mut r);e.x2=u32::get(&mut r);assert!(e.x1<e.x2);
        for v in &mut m.t{sparse_load(v,32768u16,&mut r);}for v in &mut m.tn{sparse_load(v,0u8,&mut r);}
        sparse_load(&mut m.t0,32768,&mut r);sparse_load(&mut m.t0n,0,&mut r);
        for v in &mut m.tw{sparse_load(v,32768u16,&mut r);}for v in &mut m.twn{sparse_load(v,0u8,&mut r);}
        sparse_load(&mut m.tu,32768,&mut r);sparse_load(&mut m.tun,0,&mut r);
        sparse_load(&mut m.w,19660,&mut r);sparse_load(&mut m.w2,19660,&mut r);
        full_load(&mut m.apm,&mut r);full_load(&mut m.apm2,&mut r);
        m.seg_pos=usize_get(&mut r);m.last_delim=u64::get(&mut r);m.match_ptr=i64::get(&mut r);m.match_len=usize_get(&mut r);m.wh=u64::get(&mut r);m.pwh=u64::get(&mut r);
        assert!(m.match_ptr>=-1&&(m.match_ptr<0||m.match_ptr as u64<=n as u64));
        assert_eq!(usize_get(&mut r),b.table.len());for v in &mut b.table{v.key=u32::get(&mut r);v.pos_plus_one=u64::get(&mut r);assert!(v.pos_plus_one<=n as u64+1);}
        b.overwrites=u64::get(&mut r);b.rejected=u64::get(&mut r);
        for v in &mut c.nodes{assert_eq!(usize_get(&mut r),v.len());for x in v{x.offset=i32::get(&mut r);x.observations=u32::get(&mut r);}}
        for v in &mut c.weights{for x in v.iter_mut(){*x=u64::get(&mut r);}assert_eq!(v.iter().sum::<u64>(),MASS);}
        c.changes=u64::get(&mut r);c.bits=u64::get(&mut r);assert_eq!(c.bits,8*n as u64);
        for x in &mut c.floor_mass{*x=u64::get(&mut r);}
        for x in &mut k.weights{*x=u64::get(&mut r);}k.changed=u64::get(&mut r);
        let mut tail=[0];assert_eq!(r.read(&mut tail).unwrap(),0);
        (n,emitted,matches)
    }
    pub fn checkpoint_encode<R:Read,W:Write>(mut source:R,mut sink:W,part:usize,total:usize,prior:Option<&[u16]>,resume:bool,state:&str,finish:bool){
        let mode=11;
        let saved_history=std::env::var_os("CROWN_HISTORY").unwrap();
        if resume{let mut temp=saved_history.clone();temp.push(".new");std::env::set_var("CROWN_HISTORY",temp);}
        let mut m=Model::new(256,10);
        if resume{std::env::set_var("CROWN_HISTORY",&saved_history);}
        let mut h=Hierarchy::new(0,false);let mut bounded=BoundedMatch::new(20);let mut cal=Calibrated::new(mode);let mut collective=Collective::new(prior);let mut enc=Enc::new();
        let(mut count,mut emitted,mut matches)=if resume{load_state(&mut m,&mut bounded,&mut cal,&mut collective,&mut enc,state)}else{(0,0,0)};
        assert!(count<=total&&part<=total-count&&finish==(count+part==total));
        if resume{m.hist=History::resume(count);}
        let end=count+part;let mut buf=vec![0;CHUNK];let b=m.b;
        while count<end{
            let size=(end-count).min(CHUNK);source.read_exact(&mut buf[..size]).unwrap();
            for &byte in &buf[..size]{
                bounded.begin(&mut m);h.begin(m.hist.recent());cal.begin(m.hist.recent());matches+=u64::from(m.pred_glyph>=0);let mut c=1usize;
                for j in 0..b{
                    let bit=(i32::from(byte)>>(b-1-j))&1;
                    let p=h.predict(m.predict_bit(c,j),c);
                    let p=cal.predict(&m.tb,p,c,j as usize,m.match_ptr>=0);
                    let p=collective.predict(m.hist.recent(),c,j as usize,m.match_ptr>=0,p);
                    enc.encode(bit,p);m.update_bit(bit);h.observe(bit);cal.observe(bit);collective.observe(bit);c=(c<<1)|bit as usize;
                }
                bounded.finish(&mut m,i32::from(byte));
            }
            sink.write_all(&enc.out).unwrap();emitted+=enc.out.len() as u64;enc.out.clear();count+=size;
        }
        assert_eq!(source.read(&mut buf[..1]).unwrap(),0);
        if finish{
            let tail=enc.flush();sink.write_all(&tail).unwrap();sink.flush().unwrap();
            m.hist.finish();report(mode,&h,matches,"encode");bounded.meter(mode,"encode");cal.meter(mode,"encode");collective.meter("encode");
            println!("RESUME_COMPLETE|bytes={count}|emitted={}|status=PASS",emitted+tail.len() as u64);
        }else{
            sink.flush().unwrap();m.hist.retain();save_state(&m,&bounded,&cal,&collective,&enc,matches,emitted,state);
            println!("CHECKPOINT_SAVED|bytes={count}|emitted={emitted}|status=PASS");
        }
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
#[path="../../upstream-pnp/native/src/prism.rs"]
mod prism;

#[path="cipc29_history.rs"] mod history;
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
    if a[1]=="freeze"||a[1]=="resume"{
        use std::io::{Write,BufReader,BufWriter};
        assert_eq!(a.len(),8);
        let part:usize=a[5].parse().unwrap();let total:usize=a[6].parse().unwrap();
        let resume=a[1]=="resume";
        let prior=if a[4]=="cold"{None}else{let raw=std::fs::read(&a[4]).unwrap();assert_eq!(raw.len(),33554432);
            let v:Vec<u16>=raw.chunks_exact(2).map(|b|u16::from_le_bytes([b[0],b[1]])).collect();
            assert!(v.iter().all(|&x|(1..=4095).contains(&x)));Some(v)};
        let src=BufReader::with_capacity(1<<20,std::fs::File::open(&a[2]).unwrap());
        let mut dst=BufWriter::with_capacity(1<<20,std::fs::OpenOptions::new().write(true).create_new(true).open(&a[3]).unwrap());
        if !resume{dst.write_all(&(total as u64).to_le_bytes()).unwrap();dst.write_all(&[11]).unwrap();}
        original::checkpoint_encode(src,dst,part,total,prior.as_deref(),resume,&a[7],resume);return;
    }
    use std::io::{Read,Write,BufReader,BufWriter};
    assert_eq!(a.len(),6);let n:usize=a[5].parse().expect("explicit source length");
    assert!(n>0&&n<=20_000_000_000usize);
    let raw=if a[4]=="cold"{None}else{Some(std::fs::read(&a[4]).unwrap())};
    let (prior,trade_bank)=match raw.as_deref(){
        None=>(None,None),
        Some(b) if b.starts_with(b"TRIDST01")=>(None,Some(trade_bridge::load(b).expect("validated trade bank"))),
        Some(b)=>{assert_eq!(b.len(),33554432);let v:Vec<u16>=b.chunks_exact(2).map(|p|u16::from_le_bytes([p[0],p[1]])).collect();assert!(v.iter().all(|&x|(1..=4095).contains(&x)));(Some(v),None)}
    };
    let mut src=BufReader::with_capacity(1<<20,std::fs::File::open(&a[2]).unwrap());
    let mut dst=BufWriter::with_capacity(1<<20,std::fs::File::create(&a[3]).unwrap());
    if matches!(a[1].as_str(),"encode"|"encode-omega"|"encode-trade"|"encode-combined"){
        let mode=match a[1].as_str(){"encode"=>11,"encode-omega"=>70,"encode-trade"=>72,_=>73};
        assert_eq!(trade_bank.is_some(),mode==72||mode==73);
        dst.write_all(&(n as u64).to_le_bytes()).unwrap();dst.write_all(&[mode]).unwrap();
        original::encode_stream(src,dst,n,prior.as_deref(),mode==70||mode==73,trade_bank.as_deref());
    }else{assert_eq!(a[1],"decode");let mut header=[0;9];src.read_exact(&mut header).unwrap();
        assert_eq!(u64::from_le_bytes(header[..8].try_into().unwrap()),n as u64);assert!(matches!(header[8],11|70|72|73));
        assert_eq!(trade_bank.is_some(),header[8]==72||header[8]==73);
        original::decode_stream(src,dst,n,prior.as_deref(),header[8]==70||header[8]==73,trade_bank.as_deref());
    }
}
