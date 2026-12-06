#![forbid(unsafe_code)]
use std::collections::{BTreeMap,BTreeSet,VecDeque};
use std::path::Path;
type PathIds=Vec<String>;
type Result<T>=std::result::Result<T,&'static str>;
#[derive(Default,Debug)]
struct Graph{
    classes:BTreeSet<String>,
    individuals:BTreeSet<String>,
    parents:BTreeMap<String,Vec<(String,String)>>,
    types:BTreeMap<String,Vec<(String,String)>>,
    disjoint:Vec<(String,String,String)>,
    evidence:BTreeSet<String>,
}
fn ident(s:&str)->bool{!s.is_empty()&&s.len()<=64&&s.bytes().all(|b|b.is_ascii_alphanumeric()||b==b'_'||b==b'-')}
impl Graph{
    fn parse(input:&str)->Result<Self>{
        if input.len()>32768{return Err("input size");}
        let mut g=Self::default();
        for line in input.lines(){
            let p:Vec<_>=line.split_whitespace().collect();
            if p.len()!=4||!p[1..].iter().all(|x|ident(x)){return Err("invalid statement");}
            let (a,b,id)=(p[1].to_owned(),p[2].to_owned(),p[3].to_owned());
            if !g.evidence.insert(id.clone())||g.evidence.len()>128{return Err("evidence id or limit");}
            match p[0]{
                "IS_A"=>{g.classes.extend([a.clone(),b.clone()]);g.parents.entry(a).or_default().push((b,id));}
                "INSTANCE_OF"=>{g.individuals.insert(a.clone());g.classes.insert(b.clone());g.types.entry(a).or_default().push((b,id));}
                "DISJOINT"=>{g.classes.extend([a.clone(),b.clone()]);g.disjoint.push((a,b,id));}
                _=>return Err("unknown relation"),
            }
        }
        if g.classes.len()+g.individuals.len()>64||!g.classes.is_disjoint(&g.individuals){return Err("node limit or sort conflict");}
        for (a,edges) in &g.parents{
            for (b,_) in edges{
                if a==b||g.class_paths(b).contains_key(a){return Err("subclass cycle");}
            }
        }
        for a in &g.classes{g.consistent(&g.class_paths(a))?;}
        for a in &g.individuals{g.consistent(&g.instance_paths(a))?;}
        Ok(g)
    }
    fn walk(&self,seeds:Vec<(String,PathIds)>)->BTreeMap<String,PathIds>{
        let mut q:VecDeque<_>=seeds.into();
        let mut seen=BTreeMap::new();
        while let Some((node,path))=q.pop_front(){
            if seen.contains_key(&node){continue;}
            if let Some(edges)=self.parents.get(&node){
                for (parent,id) in edges{
                    let mut next=path.clone();next.push(id.clone());q.push_back((parent.clone(),next));
                }
            }
            seen.insert(node,path);
        }
        seen
    }
    fn class_paths(&self,c:&str)->BTreeMap<String,PathIds>{
        self.walk(vec![(c.to_owned(),vec![])])
    }
    fn instance_paths(&self,x:&str)->BTreeMap<String,PathIds>{
        let seeds=self.types.get(x).into_iter().flatten().map(|(c,id)|(c.clone(),vec![id.clone()])).collect();
        self.walk(seeds)
    }
    fn consistent(&self,paths:&BTreeMap<String,PathIds>)->Result<()>{
        // Conservative policy: reject even unsatisfiable named classes.
        for (a,b,_) in &self.disjoint{
            if paths.contains_key(a)&&paths.contains_key(b){return Err("disjointness conflict");}
        }
        Ok(())
    }
    fn infer(&self,x:&str,c:&str)->Result<Option<PathIds>>{
        if !ident(x)||!ident(c){return Err("invalid query");}
        if self.classes.contains(x)||self.individuals.contains(c){return Err("query sort conflict");}
        if !self.classes.contains(c){return Ok(None);}
        Ok(self.instance_paths(x).remove(c))
    }
}
fn run()->std::result::Result<(),String>{
    let a:Vec<_>=std::env::args().collect();
    if a.len()!=4{return Err("usage: ontology GRAPH INDIVIDUAL CLASS".into());}
    let p=Path::new(&a[1]);
    if std::fs::metadata(p).map_err(|e|e.to_string())?.len()>32768{return Err("file size".into());}
    let input=std::fs::read_to_string(p).map_err(|e|e.to_string())?;
    let g=Graph::parse(&input).map_err(str::to_owned)?;
    match g.infer(&a[2],&a[3]).map_err(str::to_owned)?{
        Some(ids)=>println!("ENTAILED {}",ids.join(" ")),
        None=>println!("UNKNOWN"),
    }
    Ok(())
}
fn main()->std::process::ExitCode{match run(){Ok(())=>std::process::ExitCode::SUCCESS,Err(e)=>{eprintln!("{e}");std::process::ExitCode::FAILURE}}}
#[cfg(test)]
mod tests{
    use super::*;
    const G:&str="IS_A Robot Agent e1\nIS_A Agent Entity e2\nINSTANCE_OF unit7 Robot e3\nDISJOINT Agent Mineral e4\n";
    #[test]fn transitive_proof(){let g=Graph::parse(G).unwrap();assert_eq!(g.infer("unit7","Entity").unwrap(),Some(vec!["e3".into(),"e1".into(),"e2".into()]));}
    #[test]fn direct_proof(){let g=Graph::parse(G).unwrap();assert_eq!(g.infer("unit7","Robot").unwrap(),Some(vec!["e3".into()]));}
    #[test]fn unknown_not_false(){assert_eq!(Graph::parse(G).unwrap().infer("unit7","Mineral").unwrap(),None);}
    #[test]fn absent_individual(){assert_eq!(Graph::parse(G).unwrap().infer("unknown","Agent").unwrap(),None);}
    #[test]fn cycle(){assert!(Graph::parse(&(G.to_owned()+"IS_A Entity Robot e5\n")).is_err());}
    #[test]fn self_cycle(){assert!(Graph::parse("IS_A A A e1").is_err());}
    #[test]fn inherited_conflict(){assert!(Graph::parse(&(G.to_owned()+"INSTANCE_OF unit7 Mineral e5\n")).is_err());}
    #[test]fn impossible_class(){assert!(Graph::parse(&(G.to_owned()+"IS_A Robot Mineral e5\n")).is_err());}
    #[test]fn duplicate_evidence(){assert!(Graph::parse(&(G.to_owned()+"IS_A Mineral Entity e1\n")).is_err());}
    #[test]fn sort_conflict(){assert!(Graph::parse(&(G.to_owned()+"INSTANCE_OF Agent Robot e5\n")).is_err());}
    #[test]fn unknown_relation(){assert!(Graph::parse("LIKES A B e1").is_err());}
    #[test]fn query_sort(){assert!(Graph::parse(G).unwrap().infer("Robot","Entity").is_err());}
    #[test]fn invalid_id(){assert!(Graph::parse("IS_A A B a/b").is_err());}
    #[test]fn bounded(){let input=(0..129).map(|i|format!("IS_A A B e{i}\n")).collect::<String>();assert!(Graph::parse(&input).is_err());}
}
