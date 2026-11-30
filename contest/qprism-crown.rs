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
    fn settings(mode:u8)->(bool,usize,bool){
        match mode{
            0=>(false,0,false),1=>(true,0,false),
            2..=5=>(true,usize::from(mode-1),true),
            6=>(true,4,false),7=>(false,4,true),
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
        let mut m=Model::new(256,10);let mut h=Hierarchy::new(depth,route);
        let mut enc=Enc::new();let b=m.b;let mut matches=0u64;
        for &byte in data{
            begin(&mut m,repair);h.begin(&m.hist);
            matches+=u64::from(m.pred_glyph>=0);
            let mut c=1usize;
            for j in 0..b{
                let bit=(i32::from(byte)>>(b-1-j))&1;
                let p=h.predict(m.predict_bit(c,j),c);
                enc.encode(bit,p);m.update_bit(bit);h.observe(bit);
                c=(c<<1)|bit as usize;
            }
            finish_symbol(&mut m,i32::from(byte),repair);
        }
        report(mode,&h,matches,"encode");
        enc.flush()
    }
    pub fn decode(data:&[u8],n:usize,mode:u8)->Vec<u8>{
        let(repair,depth,route)=settings(mode);
        let mut m=Model::new(256,10);let mut h=Hierarchy::new(depth,route);
        let mut dec=Dec::new(data);let b=m.b;let mut matches=0u64;
        let mut out=Vec::with_capacity(n);
        for _ in 0..n{
            begin(&mut m,repair);h.begin(&m.hist);
            matches+=u64::from(m.pred_glyph>=0);
            let mut c=1usize;
            for j in 0..b{
                let p=h.predict(m.predict_bit(c,j),c);
                let bit=dec.decode(p);m.update_bit(bit);h.observe(bit);
                c=(c<<1)|bit as usize;
            }
            let byte=(c-(1<<b)) as u8;out.push(byte);
            finish_symbol(&mut m,i32::from(byte),repair);
        }
        report(mode,&h,matches,"decode");out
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
        assert!(n<=100_000_000);assert_eq!(input[8],mode);
        let out=original::decode(&input[9..],n,mode);
        std::fs::write(&a[3],out).unwrap();
    }
}
