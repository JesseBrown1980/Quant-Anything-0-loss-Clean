# Build a teacher from its ORIGINAL authenticated source, preserving
# prediction and update paths. Strip only old benchmark main, normalize
# the two historical Q16 initializers, append a common observation tap.
import pathlib,re,sys
P=pathlib.Path
src=P(sys.argv[1]);s=src.read_text()
i=s.rfind('fn main(');assert i>=0
s=s[:i]
s=re.sub(r'\(0\.3\s*\*\s*65536\.0\)\s*as\s*i32','19660i32',s)
s=re.sub(r'\(0\.2\s*\*\s*65536\.0\)\s*as\s*i32','13107i32',s)
assert 'fn predict_bit' in s and 'fn update_bit' in s
# The floating-point historical cm3t is an explicit HOLD, not an
# invented integer port. Other float arithmetic is refused by Clippy.
if re.search(r'\b(?:f64|f32)\b',s):
    raise SystemExit('HOLD: original predictor contains floating-point types')
s+='''\nmod student;
fn main(){
 let a=std::env::args().collect::<Vec<_>>();assert_eq!(a.len(),4);
 let train=std::fs::read(&a[1]).unwrap();
 let test=std::fs::read(&a[2]).unwrap();
 let mut model=Model::new(256,10);
 let mut fit=student::Fit::new(true);
 for &x in &train{
  model.begin_symbol();let mut c=1usize;
  for j in 0..8u32{
   let p=model.predict_bit(c,j);assert!((1..65536).contains(&p));
   let bit=i32::from((x>>(7-j))&1);
   fit.observe(c,p,bit);model.update_bit(bit);c=(c<<1)|bit as usize;
  }
  model.update_symbol(i32::from(x));fit.state.byte(x);
 }
 fit.freeze(&a[3]);drop(fit);
 // Continue the original live state on disjoint held-out trajectories.
 let mut e=Enc::new();
 for &x in &test{
  model.begin_symbol();let mut c=1usize;
  for j in 0..8u32{
   let p=model.predict_bit(c,j);assert!((1..65536).contains(&p));
   let bit=i32::from((x>>(7-j))&1);
   e.encode(bit,p);model.update_bit(bit);c=(c<<1)|bit as usize;
  }
  model.update_symbol(i32::from(x));
 }
 let z=e.flush();
 println!("WOLFRAM_TEACHER|status=PASS|train={}|heldout={}|heldout_live_payload={}|frozen_prior={}|json=0",train.len(),test.len(),z.len(),std::fs::metadata(&a[3]).unwrap().len());
}
'''
P('work/teacher.rs').write_text(s)
