// Native integer-only collective bootstrap. Linux x86-64, host xz/sha256sum.
// No Python, training sources, old archive or external model in PLAY.
#![forbid(unsafe_code)]
use std::{env,fs::{self,File,OpenOptions},io::{self,Read,Write},path::{Path,PathBuf},process::{Command,Stdio}};
use std::os::unix::fs::PermissionsExt;
const RAW:u64=1_000_000_000;
const HASH:&str="159b85351e5f76e60cbe32e04c677847a9ecba3adc79addab6f4c6c7aa3744bc";
fn bad()->io::Error{io::Error::new(io::ErrorKind::InvalidData,"collective bootstrap invariant")}
fn need(b:bool)->io::Result<()>{if b{Ok(())}else{Err(bad())}}
fn exact<const N:usize>(f:&mut impl Read)->io::Result<[u8;N]>{let mut b=[0;N];f.read_exact(&mut b)?;Ok(b)}
fn num(f:&mut impl Read)->io::Result<u64>{Ok(u64::from_le_bytes(exact(f)?))}
fn hash(p:&Path)->io::Result<String>{let x=Command::new("sha256sum").arg(p).output()?;need(x.status.success())?;let s=String::from_utf8(x.stdout).map_err(|_|bad())?;let h=s.split_whitespace().next().ok_or_else(bad)?;need(h.len()==64)?;Ok(h.to_owned())}
fn same(p:&Path,n:u64,h:&[u8;64])->io::Result<()>{need(fs::metadata(p)?.len()==n&&hash(p)?.as_bytes()==h)}
fn fresh(p:&Path)->io::Result<File>{OpenOptions::new().write(true).create_new(true).open(p)}
fn take(f:&mut impl Read,p:&Path,n:u64,h:&[u8;64])->io::Result<()>{need(n<=32_000_000)?;let mut o=fresh(p)?;need(io::copy(&mut f.take(n),&mut o)?==n)?;drop(o);same(p,n,h)}
fn chmod(p:&Path)->io::Result<()>{fs::set_permissions(p,fs::Permissions::from_mode(0o700))}
fn xz(src:&Path,dst:&Path)->io::Result<()>{need(Command::new("xz").args(["-d","-c"]).arg(src).stdout(Stdio::from(fresh(dst)?)).status()?.success())}
struct Scratch(PathBuf);
impl Drop for Scratch{fn drop(&mut self){let _=fs::remove_dir_all(&self.0);}}
fn machine(f:&mut impl Read,w:&Path)->io::Result<()>{
 need(&exact::<8>(f)?==b"COLMCH01")?;
 let mode=exact::<1>(f)?[0];need(mode<=2)?;
 let n=num(f)?;let h=exact::<64>(f)?;let z=num(f)?;let zh=exact::<64>(f)?;let en=num(f)?;let eh=exact::<64>(f)?;
 need(n<2_000_000&&n>0&&z>0)?;
 let packed=w.join("machine.packed");take(f,&packed,z,&zh)?;
 let raw=w.join("machine.raw");
 match mode{
  0=>{need(en==0)?;fs::rename(&packed,&raw)?;},
  1=>{need(en==0)?;xz(&packed,&raw)?;},
  2=>{need(en>0)?;let ez=w.join("engine.xz");take(f,&ez,en,&eh)?;let e=w.join("engine");xz(&ez,&e)?;chmod(&e)?;
   need(Command::new(&e).arg("decode").arg(&packed).arg(&raw).arg("cold").arg(n.to_string()).env("CROWN_HISTORY",w.join("history.tmp")).env("CROWN_HISTORY_RING","16777216").status()?.success())?;
   need(!w.join("history.tmp").exists())?;},
  _=>return Err(bad())
 }
 same(&raw,n,&h)?;
 let mut r=File::open(raw)?;need(&exact::<8>(&mut r)?==b"COLTOOL1")?;
 for name in ["ix","glyph.bin","g2.bank"]{let size=num(&mut r)?;let digest=exact::<64>(&mut r)?;take(&mut r,&w.join(name),size,&digest)?;}
 need(r.read(&mut [0;1])?==0)?;chmod(&w.join("ix"))?;
 println!("COLLECTIVE_MACHINE_PLAY|status=PASS|machine_sha256={}",hash(&w.join("machine.raw"))?);
 Ok(())
}
fn play()->io::Result<()>{
 let a:Vec<String>=env::args().collect();need(a.len()==4&&(a[1]=="play"||a[1]=="machine"))?;
 let mut f=File::open(&a[2])?;let w=env::temp_dir().join(format!("collective-play-{}",std::process::id()));fs::create_dir(&w)?;let _guard=Scratch(w.clone());
 machine(&mut f,&w)?;
 if a[1]=="machine"{need(f.read(&mut [0;1])?==0)?;let dst=Path::new(&a[3]);fs::create_dir(dst)?;for n in ["ix","glyph.bin","g2.bank"]{fs::copy(w.join(n),dst.join(n))?;}chmod(&dst.join("ix"))?;return Ok(())}
 need(&exact::<8>(&mut f)?==b"COLBODY1")?;need(num(&mut f)?==RAW&&exact::<64>(&mut f)?==HASH.as_bytes())?;let count=num(&mut f)?;need(count==100)?;
 let dst=Path::new(&a[3]);let mut out=fresh(dst)?;let mut total=0;
 for i in 0..count{
  let n=num(&mut f)?;let h=exact::<64>(&mut f)?;let z=num(&mut f)?;let zh=exact::<64>(&mut f)?;
  need(n==10_000_000&&z>0&&z<=16_000_000)?;
  let arc=w.join("arc");let raw=w.join("decoded");take(&mut f,&arc,z,&zh)?;
  let s=Command::new(w.join("ix")).arg("real-decode").arg(w.join("glyph.bin")).arg(w.join("g2.bank")).arg("cold").env_remove("WARM_INITIAL_STATE").env_remove("WARM_FINAL_STATE").env_remove("WIDE_PREFIX").stdin(Stdio::from(File::open(&arc)?)).stdout(Stdio::from(fresh(&raw)?)).status()?;
  need(s.success())?;same(&raw,n,&h)?;need(io::copy(&mut File::open(&raw)?,&mut out)?==n)?;total+=n;fs::remove_file(raw)?;fs::remove_file(arc)?;
  println!("COLLECTIVE_BODY_PLAY|record={i}|bytes={n}|exact=1");
 }
 need(f.read(&mut [0;1])?==0&&total==RAW)?;drop(out);need(hash(dst)?==HASH)?;
 println!("COLLECTIVE_FULL_PLAY|status=PASS|bytes={RAW}|sha256={HASH}");Ok(())
}
fn main(){if let Err(e)=play(){eprintln!("COLLECTIVE_REFUSE|{e}");std::process::exit(1)}}
