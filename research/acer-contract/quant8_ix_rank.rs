// Appended to the original integer Quant8 adapter with its CLI renamed.
// All eight views contribute to Q::distance; the original 3200-byte
// benchmark serializer retains four arrays, not a reversible source body.
fn ix_unhex(s:&str)->Vec<u8>{
 assert!(s.len()%2==0);
 (0..s.len()).step_by(2).map(|i|u8::from_str_radix(&s[i..i+2],16).expect("hex")).collect()
}
fn ix_tuple(q:&Q)->Vec<u8>{
 let mut b=Vec::with_capacity(3200);
 b.extend(q.q.iter().map(|&v|v as u8));b.extend(q.signs);b.extend(q.z);
 for x in q.hist{b.extend(u32::from(x).to_le_bytes());}
 assert_eq!(b.len(),3200);b
}
fn main()->io::Result<()>{
 use std::io::BufRead;
 let pp=ppower();
 for line in io::stdin().lock().lines(){
  let line=line?;let row:Vec<_>=line.split_whitespace().collect();assert_eq!(row.len(),2);
  let a=ix_unhex(row[0]);let b=ix_unhex(row[1]);
  assert!(!a.is_empty()&&!b.is_empty()&&a.len()+b.len()<=W);
  let qa=quant(&a,&pp);let qb=quant(&b,&pp);
  let mut ab=a.clone();ab.extend(&b);let qab=quant(&ab,&pp);
  let t=ix_tuple(&qab);
  println!("{} {} {} {}",qa.distance(&qb),sha256(&t).hex(),qab.digest().iter().map(|x|format!("{x:02x}")).collect::<String>(),t.len());
 }
 Ok(())
}
