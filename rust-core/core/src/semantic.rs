//! Bounded Spanish lexical interpretation of structured yes/no questions.
//! Dynamic graph labels, not a catalog of questions. This is not general NLU.
//! Conservative fallback; never turns an ambiguous parse into a fact.
use crate::ontology::{Answer, Error as GraphError, Matrix, Relation, Triple};
use std::collections::BTreeSet;

const MAX_BYTES: usize=2048;
const MAX_TOKENS: usize=64;
const MAX_MATCHES: usize=128;
const MAX_LABEL_TOKENS: usize=12;

#[derive(Clone,Debug,PartialEq,Eq)]
pub struct Mention {
    pub start:usize,
    pub end:usize,
    pub concepts:Vec<String>,
}

#[derive(Clone,Debug,PartialEq,Eq)]
pub enum Interpretation {
    Resolved { query:Triple, answer:Answer },
    Ambiguous { mentions:Vec<Mention> },
    NeedsInterpretation { mentions:Vec<Mention> },
    Invalid,
    BudgetExceeded,
}

fn tokens(input:&str)->Vec<String>{
    let mut normalized=String::with_capacity(input.len());
    for ch in input.chars().flat_map(char::to_lowercase) {
        normalized.push(match ch {
            'á' => 'a', 'é' => 'e', 'í' => 'i', 'ó' => 'o', 'ú' | 'ü' => 'u',
            c if c.is_alphanumeric()=>c,
            _=>' ',
        });
    }
    normalized.split_whitespace().map(str::to_owned).collect()
}

fn eq(tokens:&[String], words:&[&str])->bool{
    tokens.len()==words.len() && tokens.iter().zip(words).all(|(a,b)|a==b)
}
fn article(tokens:&[String])->bool{
    tokens.is_empty() || (tokens.len()==1 &&
        matches!(tokens[0].as_str(),"un"|"una"|"el"|"la"|"los"|"las"))
}

/// Only the narrow ambiguous copula is eligible for a bounded model choice.
pub(crate) fn copula_candidates(matrix:&Matrix,scope:&str,input:&str)->Result<Option<[Triple;2]>,GraphError>{
    let Interpretation::Ambiguous{mentions}=interpret(matrix,scope,input)? else{return Ok(None);};
    if mentions.len()!=2 || mentions.iter().any(|m|m.concepts.len()!=1) || mentions[0].end>mentions[1].start {
        return Ok(None);
    }
    let words=tokens(input);
    let a=&mentions[0];let b=&mentions[1];
    let trimmed=input.trim();
    let body=trimmed.strip_prefix('¿').unwrap_or(trimmed);
    if !body.strip_suffix('?').is_some_and(|x|x.chars().all(|c|c.is_alphanumeric()||c==' '||c=='-'))
        || !article(&words[..a.start]) || b.end!=words.len() || a.concepts==b.concepts
        || words.iter().any(|t|matches!(t.as_str(),"no"|"nunca"|"excepto"|"si"|"o"|"y")) {
        return Ok(None);
    }
    let middle=&words[a.end..b.start];
    if !(eq(middle,&["es"])||eq(middle,&["es","un"])||eq(middle,&["es","una"])){return Ok(None);}
    let t=|relation|Triple{subject:a.concepts[0].clone(),relation,object:b.concepts[0].clone()};
    Ok(Some([t(Relation::IsA),t(Relation::InstanceOf)]))
}

pub fn interpret(matrix:&Matrix,scope:&str,input:&str)->Result<Interpretation,GraphError>{
    let vocabulary=matrix.vocabulary(scope)?;
    if input.len()>MAX_BYTES {return Ok(Interpretation::BudgetExceeded);}
    if input.trim().is_empty()||input.chars().any(char::is_control)||input.contains("<|"){
        return Ok(Interpretation::Invalid);
    }
    let words=tokens(input);
    if words.is_empty(){return Ok(Interpretation::Invalid);}
    if words.len()>MAX_TOKENS{return Ok(Interpretation::BudgetExceeded);}
    let mut spans:std::collections::BTreeMap<(usize,usize),BTreeSet<String>>=std::collections::BTreeMap::new();
    let mut count=0;
    for (key,label) in vocabulary{
        let label=tokens(label);
        if label.is_empty()||label.len()>MAX_LABEL_TOKENS||label.len()>words.len(){continue;}
        for (start,window) in words.windows(label.len()).enumerate(){
            if window==label.as_slice(){
                count+=1;
                if count>MAX_MATCHES{return Ok(Interpretation::BudgetExceeded);}
                spans.entry((start,start+label.len())).or_default().insert(key.into());
            }
        }
    }
    // A nested shorter name may refer to another concept. Do not silently
    // select a longer label if overlapping distinct concept IDs exist.
    let mentions:Vec<Mention>=spans.into_iter().map(|((start,end),ids)|Mention{start,end,concepts:ids.into_iter().collect()}).collect();
    let overlapping=mentions.windows(2).any(|p|p[0].end>p[1].start);
    if overlapping||mentions.iter().any(|m|m.concepts.len()!=1){
        return Ok(Interpretation::Ambiguous{mentions});
    }
    // No automatic resolution of assertions, negation, conjunctions,
    // hypotheticals, punctuation-separated clauses or arbitrary free text.
    let trimmed=input.trim();
    let body=trimmed.strip_prefix('¿').unwrap_or(trimmed);
    let simple_question=body.strip_suffix('?').is_some_and(|b|
        b.chars().all(|c|c.is_alphanumeric()||c==' '||c=='-'));
    if !simple_question||mentions.len()!=2||
        words.iter().any(|t|matches!(t.as_str(),"no"|"nunca"|"excepto"|"si"|"o"|"y")){
        return Ok(Interpretation::NeedsInterpretation{mentions});
    }
    let a=&mentions[0];let b=&mentions[1];
    // Spanish also permits an explicit initial copula: "¿Es el perro
    // un tipo de animal?". Only accept this order with an explicit relation.
    let prefix=&words[..a.start];
    let inverted=prefix.first().is_some_and(|w|w=="es")&&article(&prefix[1..]);
    if a.concepts==b.concepts || b.end!=words.len() || (!article(prefix)&&!inverted){
        return Ok(Interpretation::NeedsInterpretation{mentions});
    }
    let middle=&words[a.end..b.start];
    let relation=if inverted{
        if [&["una","clase","de"][..],&["un","tipo","de"][..],
            &["una","subclase","de"][..],&["un","subtipo","de"][..]].iter().any(|r|eq(middle,r)){
            Relation::IsA
        }else if [&["una","instancia","de"][..],&["un","ejemplar","de"][..]].iter().any(|r|eq(middle,r)){
            Relation::InstanceOf
        }else{return Ok(Interpretation::NeedsInterpretation{mentions});}
    }else if [
        &["es","una","clase","de"][..],&["es","un","tipo","de"][..],
        &["es","una","subclase","de"][..],&["es","un","subtipo","de"][..]
    ].iter().any(|r|eq(middle,r)){
        Relation::IsA
    }else if [
        &["es","una","instancia","de"][..],&["pertenece","a","la","clase"][..],
        &["es","un","ejemplar","de"][..]
    ].iter().any(|r|eq(middle,r)){
        Relation::InstanceOf
    }else if [
        &["se","relaciona","con"][..],&["esta","relacionado","con"][..],
        &["esta","relacionada","con"][..]
    ].iter().any(|r|eq(middle,r)){
        Relation::RelatedTo
    }else{
        // Bare copula is ambiguous between class membership and subtype.
        if eq(middle,&["es"])||eq(middle,&["es","un"])||eq(middle,&["es","una"]){
            return Ok(Interpretation::Ambiguous{mentions});
        }
        return Ok(Interpretation::NeedsInterpretation{mentions});
    };
    let query=Triple{subject:a.concepts[0].clone(),relation,object:b.concepts[0].clone()};
    let answer=matrix.query(scope,&query)?;
    Ok(Interpretation::Resolved{query,answer})
}

#[cfg(test)]
mod tests{
    use super::*;
    use crate::ontology::Polarity;
    fn graph()->Matrix{
        let mut m=Matrix::new("lab").unwrap();
        for (id,label) in [("x","Perro"),("y","Mamífero"),("z","Animal"),("p","Luna")]{
            m.concept("lab",id,label).unwrap();
        }
        for (id,a,r,b) in [("1","x",Relation::IsA,"y"),("2","y",Relation::IsA,"z"),("3","p",Relation::InstanceOf,"x")]{
            m.propose("lab",id,Triple{subject:a.into(),relation:r,object:b.into()},Polarity::Supports,&format!("source:{id}")).unwrap();
            m.review_from_trusted_adapter("lab",id,&format!("review:{id}")).unwrap();
        }
        m
    }
    #[test]
    fn dynamic_labels_and_variants_use_same_proof(){
        let m=graph();
        for q in ["¿Perro es un tipo de animal?","¿El PERRO es una subclase de animal?","¿Perro es una clase de animal?"]{
            assert!(matches!(interpret(&m,"lab",q).unwrap(),Interpretation::Resolved{query:Triple{relation:Relation::IsA,..},answer:Answer::Supported(p)} if p.len()==2));
        }
        assert!(matches!(interpret(&m,"lab","¿Luna pertenece a la clase mamifero?").unwrap(),
            Interpretation::Resolved{query:Triple{relation:Relation::InstanceOf,..},answer:Answer::Supported(p)} if p.len()==2));
    }
    #[test]
    fn pv62_explicit_inverted_questions_use_reviewed_graph(){
        let m=graph();
        for q in ["¿Es el perro un tipo de animal?","¿Es perro una clase de animal?","¿Es el perro una subclase de mamífero?"]{
            assert!(matches!(interpret(&m,"lab",q).unwrap(),Interpretation::Resolved{query:Triple{relation:Relation::IsA,..},answer:Answer::Supported(_)}));
        }
        assert!(matches!(interpret(&m,"lab","¿Es Luna una instancia de mamífero?").unwrap(),
            Interpretation::Resolved{query:Triple{relation:Relation::InstanceOf,..},answer:Answer::Supported(p)} if p.len()==2));
        assert!(matches!(interpret(&m,"lab","¿Es animal un tipo de perro?").unwrap(),
            Interpretation::Resolved{answer:Answer::Unknown,..}));
        for q in ["¿Es perro un animal?","¿No es perro un tipo de animal?","Es perro un tipo de animal","¿Es perro un tipo de animal y mamífero?"]{
            assert!(!matches!(interpret(&m,"lab",q).unwrap(),Interpretation::Resolved{..}));
        }
    }
    #[test]
    fn uncertain_and_compound_inputs_never_become_direct_facts(){
        let m=graph();
        assert!(matches!(interpret(&m,"lab","¿Perro es un animal?").unwrap(),Interpretation::Ambiguous{..}));
        for q in ["¿Perro no es un tipo de animal?","Perro es un tipo de animal","¿Si perro es un tipo de animal?","¿Perro es un tipo de animal y mamífero?","¿Perro, es un tipo de animal?","¿Qué es un perro?"]{
            assert!(matches!(interpret(&m,"lab",q).unwrap(),Interpretation::NeedsInterpretation{..}));
        }
        assert!(matches!(interpret(&m,"lab","¿Animal es un tipo de perro?").unwrap(),Interpretation::Resolved{answer:Answer::Unknown,..}));
        assert!(interpret(&m,"other","¿Perro es un tipo de animal?").is_err());
    }
    #[test]
    fn identical_or_overlapping_labels_are_ambiguous(){
        let mut m=graph();
        m.concept("lab","another","Perro").unwrap();
        assert!(matches!(interpret(&m,"lab","¿Perro es un tipo de animal?").unwrap(),Interpretation::Ambiguous{..}));
        m.concept("lab","compound","Perro de agua").unwrap();
        assert!(matches!(interpret(&m,"lab","¿Perro de agua es un tipo de animal?").unwrap(),Interpretation::Ambiguous{..}));
    }
    #[test]
    fn vocabulary_is_not_hardcoded(){
        let mut m=Matrix::new("lab").unwrap();
        m.concept("lab","a","Motor eléctrico").unwrap();
        m.concept("lab","b","Máquina").unwrap();
        m.propose("lab","new",Triple{subject:"a".into(),relation:Relation::IsA,object:"b".into()},Polarity::Supports,"s").unwrap();
        m.review_from_trusted_adapter("lab","new","r").unwrap();
        assert!(matches!(interpret(&m,"lab","¿Motor electrico es un tipo de maquina?").unwrap(),Interpretation::Resolved{answer:Answer::Supported(_),..}));
        assert_eq!(interpret(&m,"lab",&"a".repeat(2049)).unwrap(),Interpretation::BudgetExceeded);
    }
}
