#![forbid(unsafe_code)]
use std::fs::{self,OpenOptions};
use std::io::Write;
use std::path::Path;
use std::collections::BTreeSet;
type Pair=(i32,i32);
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
struct Rule { a:i32,b:i32 }
impl Rule {
    fn apply(self,x:i32)->Result<i32,&'static str>{
        if !(-1000..=1000).contains(&x){return Err("input domain");}
        Ok(self.a*x+self.b)
    }
}
#[derive(Debug,PartialEq,Eq)]
struct Evidence { train:Vec<Pair>,holdout:Vec<Pair> }
fn parse_evidence(s:&str)->Result<Evidence,&'static str>{
    if s.len()>8192{return Err("size");}
    let mut e=Evidence{train:vec![],holdout:vec![]};
    let mut seen=BTreeSet::new();
    for line in s.lines(){
        let p:Vec<_>=line.split_whitespace().collect();
        if p.len()!=3{return Err("row");}
        let x=p[1].parse::<i32>().map_err(|_|"x")?;
        let y=p[2].parse::<i32>().map_err(|_|"y")?;
        if !(-1000..=1000).contains(&x)||!(-10000..=10000).contains(&y)||!seen.insert(x){return Err("domain or duplicate");}
        match p[0]{"T"=>e.train.push((x,y)),"H"=>e.holdout.push((x,y)),_=>return Err("partition")}
    }
    if e.train.len()<2||e.holdout.len()<2||seen.len()>64{return Err("sample count");}
    Ok(e)
}
// Creadora: bounded search over a declared hypothesis class.
fn propose(train:&[Pair])->Result<Rule,&'static str>{
    let mut candidate=None;
    for a in -8..=8{for b in -16..=16{
        let r=Rule{a,b};
        if train.iter().all(|&(x,y)|r.apply(x)==Ok(y)){
            if candidate.is_some(){return Err("ambiguous");}
            candidate=Some(r);
        }
    }}
    candidate.ok_or("no rule")
}
// Formativa: independent holdout check; not a model-weight update.
fn validate(r:Rule,holdout:&[Pair])->Result<(),&'static str>{
    if holdout.len()<2||!holdout.iter().all(|&(x,y)|r.apply(x)==Ok(y)){return Err("holdout failed");}
    Ok(())
}
fn certify(e:&Evidence)->Result<Rule,&'static str>{
    let r=propose(&e.train)?;validate(r,&e.holdout)?;Ok(r)
}
fn encode(r:Rule,e:&Evidence)->String{
    let mut s=format!("TRIADE_RULE_V1 {} {}\n",r.a,r.b);
    for (k,rows) in [("T",&e.train),("H",&e.holdout)]{
        for &(x,y) in rows{s.push_str(&format!("{k} {x} {y}\n"));}
    }
    s
}
fn decode(s:&str)->Result<(Rule,Evidence),&'static str>{
    let (head,body)=s.split_once('\n').ok_or("header")?;
    let p:Vec<_>=head.split_whitespace().collect();
    if p.len()!=3||p[0]!="TRIADE_RULE_V1"{return Err("header");}
    let r=Rule{a:p[1].parse().map_err(|_|"a")?,b:p[2].parse().map_err(|_|"b")?};
    let e=parse_evidence(body)?;
    if certify(&e)?!=r{return Err("rule mismatch");}
    Ok((r,e))
}
fn bounded_read(p:&Path)->Result<String,String>{
    if fs::metadata(p).map_err(|e|e.to_string())?.len()>8192{return Err("file too large".into());}
    fs::read_to_string(p).map_err(|e|e.to_string())
}
fn run()->Result<(),String>{
    let args:Vec<String>=std::env::args().collect();
    if args.len()!=4{return Err("learn EVIDENCE NEW_RULE | predict RULE UNSEEN_X".into());}
    match args[1].as_str(){
        "learn"=>{
            let e=parse_evidence(&bounded_read(Path::new(&args[2]))?).map_err(str::to_owned)?;
            let r=certify(&e).map_err(str::to_owned)?;
            let mut f=OpenOptions::new().write(true).create_new(true).open(&args[3]).map_err(|e|e.to_string())?;
            f.write_all(encode(r,&e).as_bytes()).and_then(|_|f.sync_all()).map_err(|e|e.to_string())?;
            println!("RULE_ACCEPTED train={} holdout={} production=false",e.train.len(),e.holdout.len());
        },
        "predict"=>{
            let (r,e)=decode(&bounded_read(Path::new(&args[2]))?).map_err(str::to_owned)?;
            let x=args[3].parse::<i32>().map_err(|_|"x")?;
            if e.train.iter().chain(&e.holdout).any(|&(v,_)|v==x){return Err("not unseen".into());}
            println!("{}",r.apply(x).map_err(str::to_owned)?);
        },
        _=>return Err("command".into()),
    }
    Ok(())
}
fn main()->std::process::ExitCode{match run(){Ok(())=>std::process::ExitCode::SUCCESS,Err(e)=>{eprintln!("{e}");std::process::ExitCode::FAILURE}}}
#[cfg(test)]
mod tests{
    use super::*;
    const GOOD:&str="T -2 -3\nT 1 3\nH 2 5\nH 4 9\n";
    #[test]fn learns(){assert_eq!(certify(&parse_evidence(GOOD).unwrap()),Ok(Rule{a:2,b:1}));}
    #[test]fn different_rule(){let e=parse_evidence("T 0 7\nT 1 4\nH 2 1\nH 3 -2\n").unwrap();assert_eq!(certify(&e),Ok(Rule{a:-3,b:7}));}
    #[test]fn independent_holdout(){let e=parse_evidence(&GOOD.replace("H 4 9","H 4 8")).unwrap();assert_eq!(certify(&e),Err("holdout failed"));}
    #[test]fn overlap(){assert!(parse_evidence(&GOOD.replace("H 4 9","H 1 3")).is_err());}
    #[test]fn insufficient(){assert!(parse_evidence("T 0 1\nH 2 5\nH 4 9").is_err());}
    #[test]fn unsupported(){let e=parse_evidence("T 0 0\nT 1 20\nH 2 40\nH 3 60").unwrap();assert_eq!(certify(&e),Err("no rule"));}
    #[test]fn ambiguous(){assert_eq!(propose(&[(0,0)]),Err("ambiguous"));}
    #[test]fn replay(){let e=parse_evidence(GOOD).unwrap();let r=certify(&e).unwrap();assert_eq!(decode(&encode(r,&e)),Ok((r,e)));}
    #[test]fn changed_rule(){assert!(decode(&format!("TRIADE_RULE_V1 3 1\n{GOOD}")).is_err());}
    #[test]fn range(){assert!(Rule{a:2,b:1}.apply(i32::MAX).is_err());}
}
