// Attached to original VC65 coder source (not model).
// Teacher-free common student playback for any authenticated curriculum size.
mod student;
fn main(){
 let a=std::env::args().collect::<Vec<_>>();assert_eq!(a.len(),5);
 let mut m=student::Student::load(&a[2]);let data=std::fs::read(&a[3]).unwrap();
 if a[1]=="encode"{
  let mut e=Enc::new();
  for &x in &data{let mut node=1;
   for j in (0..8).rev(){let bit=i32::from((x>>j)&1);e.encode(bit,m.predict(node));m.learn(node,bit);node=2*node+bit as usize;}
   m.state.byte(x);
  }
  let mut z=b"WOLFCOL1".to_vec();z.extend_from_slice(&(data.len() as u64).to_le_bytes());z.extend(e.flush());
  std::fs::write(&a[4],&z).unwrap();
  println!("WOLFRAM_STUDENT|raw={}|state={:016x}|teacher_free=1|json=0",data.len(),m.receipt());
 }else{
  assert_eq!(a[1],"decode");assert!(data.len()>=20);assert_eq!(&data[..8],b"WOLFCOL1");
  let n=usize::try_from(u64::from_le_bytes(data[8..16].try_into().unwrap())).unwrap();assert!(n<=100_000_000);
  let mut d=Dec::new(&data[16..]);let mut out=Vec::with_capacity(n);
  for _ in 0..n{let mut node=1;for _ in 0..8{let bit=d.decode(m.predict(node));m.learn(node,bit);node=2*node+bit as usize;}
   let x=(node-256) as u8;m.state.byte(x);out.push(x);}
  std::fs::write(&a[4],&out).unwrap();
  println!("WOLFRAM_STUDENT|raw={n}|state={:016x}|teacher_free=1|json=0",m.receipt());
 }
}
