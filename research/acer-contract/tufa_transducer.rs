// Independent integer port of Tufazip v2's word_load/word_decode state
// contract, from MIT-licensed NNCP preprocessing (Fabrice Bellard, 2018-2019).
// Upstream: Tufalabs/tufazip commit 51e3f68b2df4977fdb61d08af129899f49f1153e.
// Preserve original token IDs; a token is a state transition, not a raw glyph.
fn tufa_words(raw:&[u8])->Vec<Vec<u8>>{
 assert_eq!(raw.last(),Some(&10));
 let mut words=Vec::new();
 for line in raw.split(|&x|x==10){
  if line.is_empty(){continue;}
  let mut word=Vec::new();let mut i=0;
  while i<line.len(){
   let b=line[i];i+=1;
   if b==92{assert!(i<line.len());let e=line[i];i+=1;word.push(match e{110=>10,92=>92,_=>panic!("escape")});}
   else{word.push(b);}
  }
  assert!(!word.is_empty()&&word.len()<=4096);words.push(word);
 }
 words
}
#[derive(Clone,Copy,Default)]
struct TufaState{pending:u8,active:u8,space:bool}
impl TufaState{
 fn play(&mut self,word:&[u8],out:&mut Vec<u8>){
  for &b in word{
   match b{
    2|3=>self.pending=b,
    1=>self.space=false,
    32=>{self.active=self.pending;self.pending=0;if self.space{out.push(32);}self.space=true;}
    _=>{out.push(if self.active!=0&&b.is_ascii_lowercase(){b.to_ascii_uppercase()}else{b});if self.active==3{self.active=0;}}
   }
  }
 }
}
fn tufa_expansions(words:&[Vec<u8>])->Vec<Vec<u8>>{
 let mut v=(0..256).map(|b|vec![b as u8]).collect::<std::collections::BTreeSet<_>>();
 for word in words{
  for pending in [0,2,3]{for active in [0,2,3]{for space in [false,true]{
   let mut s=TufaState{pending,active,space};let mut out=Vec::new();s.play(word,&mut out);
   if !out.is_empty(){v.insert(out);}
  }}}
 }
 v.into_iter().collect()
}
fn tufa_oracle_cli(voc:&str,input:&str,output:&str)->io::Result<()>{
 let words=tufa_words(&std::fs::read(voc)?);
 let bytes=std::fs::read(input)?;assert_eq!(bytes.len()%2,0);
 let mut s=TufaState::default();let mut out=Vec::new();
 for v in bytes.chunks_exact(2){let id=usize::from(u16::from_be_bytes([v[0],v[1]]));s.play(&words[id],&mut out);}
 std::fs::write(output,&out)?;
 println!("TUFA_TRANSLATOR|tokens={}|vocabulary_rows={}|unique_expansions={}|output_bytes={}|json=0",bytes.len()/2,words.len(),tufa_expansions(&words).len(),out.len());
 Ok(())
}
