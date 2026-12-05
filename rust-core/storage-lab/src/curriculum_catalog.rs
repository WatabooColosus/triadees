//! Compiled, reviewed catalog. Untrusted user input cannot supply evidence.
pub(crate) struct Curriculum {
    pub run: &'static str,
    pub source: &'static str,
    pub concepts: [&'static str;4],
    pub evidence: [&'static str;2],
}
pub(crate) fn get(id:&str)->Option<Curriculum>{
    match id{
        "geometry-v1"=>Some(Curriculum{
            run:"catalog:geometry-v1",source:"openstax:contemporary-math:10.4",
            concepts:["cuadrado","rectangulo","cuadrilatero","triangulo"],
            evidence:["mathworld:Quadrilateral:inclusive","mathworld:Rectangle:definition"]}),
        "numbers-v1"=>Some(Curriculum{
            run:"catalog:numbers-v1",source:"openstax:contemporary-math:3.6",
            concepts:["entero","racional","real","irracional"],
            evidence:["mathworld:RationalNumber:ratio","mathworld:RationalNumber:real-line"]}),
        _=>None,
    }
}
