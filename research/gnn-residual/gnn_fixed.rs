// Native integer adaptation of the original GSLGNN two-node, one-edge caller.
// Q16 weights come from pinned binary32 storage; no floating arithmetic.
// Scores are logit margins (same ranking as binary softmax in exact arithmetic).
use std::io;
const S:i64=65536;
fn mul(a:i64,b:i64)->i64 { ((i128::from(a)*i128::from(b))/i128::from(S)) as i64 }
fn sigmoid(x:i64)->i64 {
    let a=x.unsigned_abs().min((20*S) as u64) as i64;
    // (1+abs(x)/256)^-256 approximates exp(-abs(x)), deterministic.
    let mut e=S*S/(S+a/256);
    for _ in 0..8{e=mul(e,e);}
    let p=S*S/(S+e);
    if x>=0{p}else{S-p}
}
struct Linear { w:Vec<i64>,b:Vec<i64>,cols:usize }
impl Linear{
    fn read(v:&mut impl Iterator<Item=i64>,rows:usize,cols:usize,bias:bool)->Self{
        let w=v.take(rows*cols).collect::<Vec<_>>();
        let b=if bias{v.take(rows).collect()}else{vec![0;rows]};
        assert_eq!(w.len(),rows*cols);assert_eq!(b.len(),rows);
        Self{w,b,cols}
    }
    fn forward(&self,x:&[i64])->Vec<i64>{
        assert_eq!(x.len(),self.cols);
        self.w.chunks_exact(self.cols).zip(&self.b).map(|(w,&b)|{
            let z=w.iter().zip(x).map(|(&a,&c)|i128::from(a)*i128::from(c)).sum::<i128>();
            (z/i128::from(S)) as i64+b
        }).collect()
    }
}
fn relu(mut x:Vec<i64>)->Vec<i64>{for v in &mut x{*v=(*v).max(0);}x}
fn mix(a:&[i64],b:&[i64],x:i64,y:i64)->Vec<i64>{
    a.iter().zip(b).map(|(&a,&b)|mul(a,x)+mul(b,y)).collect()
}
pub struct Model { key:Linear,query:Linear,threshold:i64,c1:Linear,c2:Linear,o1:Linear,o2:Linear,f1:Linear,f2:Linear,f3:Linear }
impl Model {
    pub fn load(p:&str)->io::Result<Self>{
        let bytes=std::fs::read(p)?;
        assert_eq!(&bytes[..8],b"Q16L4v01");assert_eq!((bytes.len()-8)%4,0);
        let mut v=bytes[8..].chunks_exact(4).map(|b|i64::from(i32::from_le_bytes(b.try_into().unwrap())));
        let key=Linear::read(&mut v,32,6,true);let query=Linear::read(&mut v,32,6,true);
        let threshold=v.next().unwrap();
        let c1=Linear::read(&mut v,64,6,false);let c2=Linear::read(&mut v,64,64,false);
        let o1=Linear::read(&mut v,64,6,true);let o2=Linear::read(&mut v,64,64,true);
        let f1=Linear::read(&mut v,64,256,true);let f2=Linear::read(&mut v,32,64,true);let f3=Linear::read(&mut v,2,32,true);
        assert!(v.next().is_none());Ok(Self{key,query,threshold,c1,c2,o1,o2,f1,f2,f3})
    }
    pub fn score(&self,a:&[u8;32],b:&[u8;32])->i64{
        let x=[a[..6].iter().map(|&v|i64::from(v)*S/255).collect::<Vec<_>>(),b[..6].iter().map(|&v|i64::from(v)*S/255).collect::<Vec<_>>()];
        let k=[self.key.forward(&x[0]),self.key.forward(&x[1])];let q=[self.query.forward(&x[0]),self.query.forward(&x[1])];
        let mut adj=[[0i64;2];2];
        for i in 0..2{
            for j in 0..2{
                let dot=q[i].iter().zip(&k[j]).map(|(&u,&v)|i128::from(u)*i128::from(v)).sum::<i128>();
                // Q16 sqrt(32) = 370728, nearest integer.
                let logit=(dot/370728) as i64;
                if logit>self.threshold{adj[i][j]=sigmoid(logit)/2;}
                if i==0&&j==1{adj[i][j]+=S/2;}
                if i==j{adj[i][j]+=S;}
            }
            let d=adj[i][0]+adj[i][1];
            adj[i][0]=adj[i][0]*S/d;adj[i][1]=adj[i][1]*S/d;
        }
        let h=[relu(self.c1.forward(&mix(&x[0],&x[1],adj[0][0],adj[0][1]))),relu(self.c1.forward(&mix(&x[0],&x[1],adj[1][0],adj[1][1])))];
        let l=[self.c2.forward(&mix(&h[0],&h[1],adj[0][0],adj[0][1])),self.c2.forward(&mix(&h[0],&h[1],adj[1][0],adj[1][1]))];
        // PyG GCNConv on directed edge 0->1 plus both self loops.
        // in-degree (1,2); 1/sqrt(2) in Q16 is 46341.
        let h0=relu(self.o1.forward(&x[0]));
        let h1=relu(self.o1.forward(&mix(&x[0],&x[1],46341,S/2)));
        let o0=self.o2.forward(&h0);let o1=self.o2.forward(&mix(&h0,&h1,46341,S/2));
        let mut z=l[0].clone();z.extend(&l[1]);z.extend(&o0);z.extend(&o1);
        let out=self.f3.forward(&relu(self.f2.forward(&relu(self.f1.forward(&z)))));
        out[1]-out[0]
    }
}
