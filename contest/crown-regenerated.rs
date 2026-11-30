// Source-pinned experimental wrapper. No original Crown or Q-PRISM function
// is modified. The match-address repair is an explicitly separate arm.
#![forbid(unsafe_code)]
#[allow(dead_code,unused_variables)]
mod original {
    include!(env!("CROWN_SOURCE"));
    use super::prism;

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
            let n=m.hist.len();let k=key(m.hist[n-MO..].iter().copied());
            m.mpos.insert(k,n);
        }
    }
    fn finish_symbol(m:&mut Model,s:i32,repair:bool){
        if repair&&m.hist.len()+1>=MO{
            let k=key(m.hist[m.hist.len()-(MO-1)..].iter().copied().chain(std::iter::once(s as u8)));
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
    struct MatchEntry { key:u32, pos_plus_one:u32 }
    struct BoundedMatch { table:Vec<MatchEntry>, overwrites:u64, rejected:u64 }
    impl BoundedMatch {
        fn new(bits:usize)->Self{
            Self{table:if bits==0{Vec::new()}else{vec![MatchEntry{key:0,pos_plus_one:0};1usize<<bits]},overwrites:0,rejected:0}
        }
        fn begin(&mut self,m:&mut Model){
            m.begin_symbol();
            let n=m.hist.len();
            if n<MO{return;}
            let k=key(m.hist[n-MO..].iter().copied()) as u32;
            let ix=((k^(k>>16)) as usize)&(self.table.len()-1);
            let old=self.table[ix];
            if old.pos_plus_one!=0 && old.key!=k{self.overwrites+=1;}
            if m.match_ptr<0 && old.pos_plus_one!=0 && old.key==k{
                let p=(old.pos_plus_one-1) as usize;
                if p>=MO && p<n && m.hist[p-MO..p]==m.hist[n-MO..n]{
                    m.match_ptr=p as i64;m.match_len=MO;
                    m.pred_glyph=i32::from(m.hist[p]);
                }else{self.rejected+=1;}
            }
            self.table[ix]=MatchEntry{key:k,pos_plus_one:u32::try_from(n+1).unwrap()};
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
    const GULP:usize=531441; // 3^12 = 81^3 bytes, fixed and causal
    #[derive(Clone,Copy)]
    struct Correction{offset:i32,observations:u32}
    struct Calibrated {
        nodes:Vec<Vec<Correction>>, weights:Vec<[u64;5]>,
        probabilities:[i32;5], indices:[usize;4], route:usize,
        group:usize, mode:u8, changes:u64, bits:u64, floor_mass:[u64;5],
        gc_events:u64, discarded_slots:u64, discarded_live:u64, regenerated:u64, gc_chain:String,
    }
    impl Calibrated {
        fn new(mode:u8)->Self{
            let active=mode>=11;
            Self{nodes:if active{SIZES.iter().enumerate().map(|(i,&n)|if mode==17&&i>0{Vec::new()}else{vec![Correction{offset:0,observations:0};n]}).collect()}else{Vec::new()},
                weights:if active{vec![[MASS*15/16,MASS/64,MASS/64,MASS/64,MASS/64];GROUPS]}else{Vec::new()},
                probabilities:[32768;5],indices:[0;4],route:0,group:0,mode,changes:0,bits:0,floor_mass:[0;5],gc_events:0,discarded_slots:0,discarded_live:0,regenerated:0,gc_chain:if mode==17{sha256(b"CROWN-GC-256-GENESIS-v1")}else{String::new()}}
        }
        fn begin(&mut self,hist:&[u8]){
            if self.nodes.is_empty(){return;}
            if self.mode==17&&self.nodes[1].is_empty(){self.repopulate();}
            let mut b=[0u8;5];let n=hist.len().min(5);
            b[5-n..].copy_from_slice(&hist[hist.len()-n..]);
            let mut h=2166136261u32;
            if self.mode==13{for x in b{h=hash_part(h,u32::from(x));}}
            else{for g in prism::encode(&b){h=hash_part(h,u32::from(g));}}
            h^=h>>16;h=h.wrapping_mul(0x85ebca6b);h^=h>>13;
            self.route=h as usize;
        }
        // All upper tables are transient. The next gulp starts from the
        // retained 256-slot state, not from saved upper state or selectors.
        fn repopulate(&mut self){
            assert_eq!(self.mode,17);
            for (i,level) in self.nodes.iter_mut().enumerate().skip(1){
                assert!(level.is_empty());
                *level=vec![Correction{offset:0,observations:0};SIZES[i]];
            }
            if self.gc_events!=0{
                for w in &mut self.weights{
                    assert_eq!(w[2..],[0,0,0]);
                    let seed=(w[1]/64).max(1).min((w[1]-1)/3);
                    w[1]-=3*seed;
                    w[2..].fill(seed);
                    // Keep likelihood normalization defined even for
                    // extremely small retained coarse mass.
                    for i in 2..5{if w[i]==0{w[i]=1;w[0]-=1;}}
                    assert_eq!(w.iter().sum::<u64>(),MASS);
                }
            }
        }
        fn collect(&mut self){
            if self.mode!=17||self.nodes[1].is_empty(){return;}
            self.gc_events+=1;
            // Hash transient state for independent playback parity. The
            // temporary bytes are discarded; no state snapshot enters the wire.
            let mut receipt=Vec::with_capacity(180000);
            receipt.extend_from_slice(self.gc_chain.as_bytes());
            receipt.extend_from_slice(&self.gc_events.to_le_bytes());
            for level in &self.nodes{
                for state in level{
                    receipt.extend_from_slice(&state.offset.to_le_bytes());
                    receipt.extend_from_slice(&state.observations.to_le_bytes());
                }
            }
            for w in &self.weights{for v in w{receipt.extend_from_slice(&v.to_le_bytes());}}
            self.gc_chain=sha256(&receipt);
            drop(receipt);
            for level in self.nodes.iter_mut().skip(1){
                self.discarded_slots+=level.len() as u64;
                self.discarded_live+=level.iter().filter(|x|x.observations!=0).count() as u64;
                // Drop backing allocation, not just its serialized image.
                *level=Vec::new();
            }
            for w in &mut self.weights{
                w[1]+=w[2]+w[3]+w[4];w[2..].fill(0);
                assert_eq!(w.iter().sum::<u64>(),MASS);
            }
        }
        fn gulp_boundary(&mut self,bytes:usize){
            if self.mode==17&&bytes%GULP==0{self.collect();}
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
            for i in 0..self.nodes.len(){
                let k=address&(self.nodes[i].len()-1);self.indices[i]=k;
                if self.mode==17&&i>0&&self.nodes[i][k].observations==0{
                    let parent=self.nodes[i-1][address&(self.nodes[i-1].len()-1)];
                    self.nodes[i][k]=Correction{offset:parent.offset,observations:parent.observations.min(8)};
                    self.regenerated+=1;
                }
                let node=self.nodes[i][k];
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
            if self.mode==17{
                let upper_slots=self.nodes.iter().skip(1).map(Vec::len).sum::<usize>();
                println!("GC_METER|mode={mode}|phase={phase}|gulp_bytes={GULP}|collections={}|discarded_slots={}|discarded_live={}|regenerated={}|retained_floor_slots={}|upper_slots={upper_slots}|serialized_upper_bytes=0|serialized_selectors=0|state_hash={}",self.gc_events,self.discarded_slots,self.discarded_live,self.regenerated,self.nodes[0].len(),self.gc_chain);
            }
        }
    }
    fn match_bits(mode:u8)->usize{match mode{8|10..=17=>20,9=>14,_=>0}}
    fn settings(mode:u8)->(bool,usize,bool){
        match mode{
            0=>(false,0,false),1=>(true,0,false),
            2..=5=>(true,usize::from(mode-1),true),
            6=>(true,4,false),7=>(false,4,true),
            8|9=>(true,4,true),10..=17=>(true,0,false),
            _=>panic!("unknown hierarchy mode")
        }
    }
    fn report(mode:u8,h:&Hierarchy,matches:u64,phase:&str){
        let visit=h.visited().iter().map(usize::to_string).collect::<Vec<_>>().join(",");
        println!("HIERARCHY_METER|mode={mode}|phase={phase}|expert_state_bytes={}|visited={visit}|match_symbols={matches}",h.state_bytes());
    }
    pub fn encode(data:&[u8],mode:u8)->Vec<u8>{
        let(repair,depth,route)=settings(mode);
        if mode==0{
            // Exercise unchanged original function separately in the
            // control comparison; common loop below records match count.
        }
        let mut m=Model::new(256,10);let mut h=Hierarchy::new(depth,route);let bits=match_bits(mode);let mut bounded=BoundedMatch::new(bits);let mut cal=Calibrated::new(mode);
        let mut enc=Enc::new();let b=m.b;let mut matches=0u64;
        for (byte_index,&byte) in data.iter().enumerate(){
            if bits==0{begin(&mut m,repair);}else{bounded.begin(&mut m);}h.begin(&m.hist);cal.begin(&m.hist);
            matches+=u64::from(m.pred_glyph>=0);
            let mut c=1usize;
            for j in 0..b{
                let bit=(i32::from(byte)>>(b-1-j))&1;
                let p=h.predict(m.predict_bit(c,j),c);
                let p=cal.predict(&m.tb,p,c,j as usize,m.match_ptr>=0);
                enc.encode(bit,p);m.update_bit(bit);h.observe(bit);cal.observe(bit);
                c=(c<<1)|bit as usize;
            }
            if bits==0{finish_symbol(&mut m,i32::from(byte),repair);}else{bounded.finish(&mut m,i32::from(byte));}
            cal.gulp_boundary(m.hist.len());
            let count=byte_index+1;
            if data.len()==1_000_000_000 && [10_000_000,100_000_000,250_000_000,500_000_000,750_000_000,1_000_000_000].contains(&count){
                println!("ENWIK9_CHECKPOINT|mode={mode}|source_bytes={count}|range_emitted_bytes={}|match_symbols={matches}|scope=UNFLUSHED_PREFIX",enc.out.len());
                cal.meter(mode,&format!("checkpoint-{count}"));
            }
        }
        cal.collect();
        report(mode,&h,matches,"encode");bounded.meter(mode,"encode");cal.meter(mode,"encode");
        enc.flush()
    }
    pub fn decode(data:&[u8],n:usize,mode:u8)->Vec<u8>{
        let(repair,depth,route)=settings(mode);
        let mut m=Model::new(256,10);let mut h=Hierarchy::new(depth,route);let bits=match_bits(mode);let mut bounded=BoundedMatch::new(bits);let mut cal=Calibrated::new(mode);
        let mut dec=Dec::new(data);let b=m.b;let mut matches=0u64;
        let mut out=Vec::with_capacity(n);
        for _ in 0..n{
            if bits==0{begin(&mut m,repair);}else{bounded.begin(&mut m);}h.begin(&m.hist);cal.begin(&m.hist);
            matches+=u64::from(m.pred_glyph>=0);
            let mut c=1usize;
            for j in 0..b{
                let p=h.predict(m.predict_bit(c,j),c);
                let p=cal.predict(&m.tb,p,c,j as usize,m.match_ptr>=0);
                let bit=dec.decode(p);m.update_bit(bit);h.observe(bit);cal.observe(bit);
                c=(c<<1)|bit as usize;
            }
            let byte=(c-(1<<b)) as u8;out.push(byte);
            if bits==0{finish_symbol(&mut m,i32::from(byte),repair);}else{bounded.finish(&mut m,i32::from(byte));}
            cal.gulp_boundary(m.hist.len());
        }
        cal.collect();
        report(mode,&h,matches,"decode");bounded.meter(mode,"decode");cal.meter(mode,"decode");out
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
    let input=std::fs::read(&a[2]).unwrap();
    let mode:u8=a[4].parse().unwrap();
    if a[1]=="encode"{
        let body=original::encode(&input,mode);
        let mut wire=(input.len() as u64).to_le_bytes().to_vec();
        wire.push(mode);wire.extend_from_slice(&body);
        std::fs::write(&a[3],wire).unwrap();
    }else if a[1]=="baseline"{
        let body=original::baseline(&input);
        let mut wire=(input.len() as u64).to_le_bytes().to_vec();
        wire.push(0);wire.extend_from_slice(&body);
        std::fs::write(&a[3],wire).unwrap();
    }else{
        assert_eq!(a[1],"decode");
        assert!(input.len()>=13);
        let n=usize::try_from(u64::from_le_bytes(input[..8].try_into().unwrap())).unwrap();
        assert!(n<=1_000_000_000);assert_eq!(input[8],mode);
        let out=original::decode(&input[9..],n,mode);
        std::fs::write(&a[3],out).unwrap();
    }
}
