// Appended to authenticated five-Crown source after renaming main.
// Teacher: four original Crown predictions and joint Tufa/Asolaria
// vocabulary-derived probabilities. No Tufa transformer inference.
mod student;
fn joint_glyph()->CausalGlyphExpert{
 let glyph=include_bytes!("glyph.bin");let bank=include_bytes!("g2.bank");
 let mut exp=(0..256).map(|x|vec![x as u8]).collect::<Vec<_>>();
 let append=|exp:&mut Vec<Vec<u8>>,row:&[u8],bound:usize|{
  let a=usize::from(u16::from_le_bytes([row[0],row[1]]));let b=usize::from(u16::from_le_bytes([row[2],row[3]]));
  assert!(a<bound&&b<bound);let mut v=exp[a].clone();v.extend_from_slice(&exp[b]);exp.push(v);
 };
 for row in glyph[8..].chunks_exact(4){let bound=exp.len();append(&mut exp,row,bound);}
 let depth=usize::from(u16::from_le_bytes([bank[40],bank[41]]));let mut off=42+depth*2;
 for c in bank[42..off].chunks_exact(2){let count=usize::from(u16::from_le_bytes([c[0],c[1]]));let bound=exp.len();
  for _ in 0..count{append(&mut exp,&bank[off..off+4],bound);off+=4;}}
 assert_eq!(off,bank.len());assert_eq!(exp.len(),1040);
 exp.extend(tufa_expansions(&tufa_words(include_bytes!("tufa.voc"))));exp.sort();exp.dedup();
 println!("DISTILL_TEACHER|joint_expansions={}|transformer=0|json=0",exp.len());
 CausalGlyphExpert::new(&exp,true)
}
fn main(){
 let a=std::env::args().collect::<Vec<_>>();assert_eq!(a.len(),2);
 let mut model=Collective::new();let mut glyph=joint_glyph();
 let mut g=Gate::<4>::new(1);let mut mix=Gate::<2>::new(1);
 let mut fit=[student::Fit::new(false),student::Fit::new(true)];
 let mut reference=Enc::new();let mut rf=BufWriter::new(File::create("teacher-four.arc").unwrap());
 rf.write_all(b"COLCRN02").unwrap();rf.write_all(&[1]).unwrap();rf.write_all(&N.to_le_bytes()).unwrap();
 let mut r=BufReader::new(File::open(&a[1]).unwrap());let mut buffer=[0u8;65536];let mut n=0u64;let mut previous=0u8;
 loop{
  let size=r.read(&mut buffer).unwrap();if size==0{break;}
  for &x in &buffer[..size]{
   model.begin();let mut node=1;
   for j in 0..8u32{
    let p=model.predict(node,j);let row=g.row(previous,j);let q=g.predict(row,p);
    let p2=[q,glyph.predict(node)];let target=mix.predict(row,p2);
    let bit=i32::from((x>>(7-j))&1);
    reference.encode(bit,q);g.update(row,p,bit);mix.update(row,p2,bit);
    for f in &mut fit{f.observe(node,target,bit);}
    glyph.observe(node,bit as u8);model.bit(bit);node=(node<<1)|bit as usize;
   }
   model.symbol(i32::from(x));glyph.symbol(x);for f in &mut fit{f.state.byte(x);}previous=x;
  }
  n+=size as u64;reference.drain(&mut rf);
  if n/10_000_000!=(n-size as u64)/10_000_000{eprintln!("DISTILL_PROGRESS|bytes={n}|json=0");}
 }
 assert_eq!(n,N);rf.write_all(&reference.flush()).unwrap();rf.flush().unwrap();
 fit[0].freeze("absolute.prior");fit[1].freeze("triadic.prior");
 println!("DISTILL_TRAIN|status=PASS|raw={n}|teachers=5|teacher_reference=1|heldout=0|json=0");
}
