//! Scratch history: exact old bytes on disk, recent ring, and cached older page.
//! No memory mapping or unsafe. Each process owns a new scratch file.
#![forbid(unsafe_code)]
use std::fs::{File,OpenOptions};
use std::io::{BufWriter,Write};
use std::os::unix::fs::FileExt;
use std::path::PathBuf;
const PAGE:usize=65536;
pub struct History{
    path:PathBuf,reader:File,writer:BufWriter<File>,ring:Vec<u8>,
    tail:[u8;16],n:usize,page:Vec<u8>,page_start:usize,page_len:usize,
    pub old_reads:u64,pub page_loads:u64,keep:bool,
}
impl History{
    pub fn new()->Self{
        assert!(usize::BITS>=64);
        let path=PathBuf::from(std::env::var_os("CROWN_HISTORY").expect("scratch path"));
        let size:usize=std::env::var("CROWN_HISTORY_RING").map_or(16*1024*1024,|s|s.parse().expect("ring size"));
        assert!(size>=4096&&size.is_power_of_two());
        let f=OpenOptions::new().read(true).write(true).create_new(true).open(&path).expect("new history file");
        let reader=f.try_clone().expect("history reader");
        Self{path,reader,writer:BufWriter::with_capacity(size.min(1<<20)/2,f),ring:vec![0;size],tail:[0;16],n:0,page:vec![0;PAGE],page_start:0,page_len:0,old_reads:0,page_loads:0,keep:false}
    }
    pub fn retain(&mut self){
        self.writer.flush().expect("publish history");self.writer.get_ref().sync_all().expect("sync history");self.keep=true;
    }
    pub fn resume(n:usize)->Self{
        assert!(usize::BITS>=64);
        let path=PathBuf::from(std::env::var_os("CROWN_HISTORY").expect("scratch path"));
        let size:usize=std::env::var("CROWN_HISTORY_RING").map_or(16*1024*1024,|s|s.parse().expect("ring size"));
        assert!(size>=4096&&size.is_power_of_two());
        let reader=File::open(&path).expect("existing history");
        assert_eq!(reader.metadata().unwrap().len(),n as u64);
        let f=OpenOptions::new().append(true).open(&path).expect("append history");
        let mut ring=vec![0;size];let take=n.min(size);let start=n-take;let mut recent=vec![0;take];
        if take>0{reader.read_exact_at(&mut recent,start as u64).unwrap();}
        for (i,&x) in recent.iter().enumerate(){ring[(start+i)&(size-1)]=x;}
        let mut tail=[0;16];let k=n.min(16);tail[16-k..].copy_from_slice(&recent[take-k..]);
        Self{path,reader,writer:BufWriter::with_capacity(size.min(1<<20)/2,f),ring,tail,n,page:vec![0;PAGE],page_start:0,page_len:0,old_reads:0,page_loads:0,keep:false}
    }
    pub fn len(&self)->usize{self.n}
    pub fn recent(&self)->&[u8]{&self.tail[16-self.n.min(16)..]}
    pub fn push(&mut self,x:u8){
        self.writer.write_all(&[x]).expect("history append");
        let i=self.n&(self.ring.len()-1);self.ring[i]=x;
        self.tail.copy_within(1..16,0);self.tail[15]=x;
        self.n=self.n.checked_add(1).expect("history length");
    }
    pub fn get(&mut self,i:usize)->u8{
        assert!(i<self.n);
        if self.n-i<=self.ring.len(){return self.ring[i&(self.ring.len()-1)];}
        self.old_reads+=1;
        if i<self.page_start||i-self.page_start>=self.page_len{
            self.writer.flush().expect("publish history");
            self.page_start=i/PAGE*PAGE;self.page_len=(self.n-self.page_start).min(PAGE);
            self.reader.read_exact_at(&mut self.page[..self.page_len],self.page_start as u64).expect("read exact history");
            self.page_loads+=1;
        }
        self.page[i-self.page_start]
    }
    pub fn matches_recent(&mut self,end:usize,len:usize)->bool{
        assert!(len<=16&&len<=end&&end<=self.n&&len<=self.n);
        for i in 0..len{let expected=self.tail[16-len+i];if self.get(end-len+i)!=expected{return false;}}true
    }
    pub fn finish(&mut self){
        self.writer.flush().expect("flush history");
        assert_eq!(self.reader.metadata().expect("history metadata").len(),self.n as u64);
        println!("DISK_HISTORY|bytes={}|ring_bytes={}|page_bytes={PAGE}|old_reads={}|page_loads={}",self.n,self.ring.len(),self.old_reads,self.page_loads);
    }
}
impl Drop for History{
    fn drop(&mut self){let _=self.writer.flush();if !self.keep{let _=std::fs::remove_file(&self.path);}}
}
