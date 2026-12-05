//! Bounded provenance and curriculum selection laboratory.
//! Source groups and expected digests must be supplied by a trusted catalog.
//! Matching a digest establishes byte identity, not truth or independence.

use sha2::{Digest, Sha256};
use std::collections::BTreeSet;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Error {
    Invalid,
    DigestMismatch,
    InsufficientMaterial,
    Conflict,
}

#[derive(Debug)]
pub struct Material {
    id: String,
    domain: String,
    origin_group: String,
    source_ref: String,
    digest: String,
    content: String,
}

fn id(s: &str) -> bool {
    !s.is_empty() && s.len() <= 128 && s.bytes().all(|c| c.is_ascii_alphanumeric() || matches!(c,b'_'|b'-'|b'.'|b':'))
}

impl Material {
    /// The catalog metadata is not taken from model output or remote page text.
    pub fn verify(
        candidate_id: &str,
        domain: &str,
        origin_group: &str,
        source_ref: &str,
        expected_sha256: &str,
        bytes: &[u8],
    ) -> Result<Self, Error> {
        if !id(candidate_id) || !id(domain) || !id(origin_group)
            || source_ref.trim().is_empty() || source_ref.len() > 512
            || source_ref.contains('\0') || bytes.is_empty() || bytes.len() > 65536
            || expected_sha256.len() != 64
            || !expected_sha256.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
        {
            return Err(Error::Invalid);
        }
        let digest = format!("{:x}", Sha256::digest(bytes));
        if digest != expected_sha256 {
            return Err(Error::DigestMismatch);
        }
        let content = std::str::from_utf8(bytes).map_err(|_| Error::Invalid)?;
        if content.trim().is_empty() || content.contains('\0') {
            return Err(Error::Invalid);
        }
        Ok(Self {
            id: candidate_id.into(), domain: domain.into(), origin_group: origin_group.into(),
            source_ref: source_ref.into(), digest, content: content.into(),
        })
    }
}

#[derive(Debug, PartialEq, Eq)]
pub struct CandidateReference {
    pub id: String,
    pub source_ref: String,
    pub origin_group: String,
    pub sha256: String,
    pub overlap: usize,
}

#[derive(Debug, PartialEq, Eq)]
pub struct LessonCandidate {
    pub domain: String,
    pub objective: String,
    pub material: Vec<CandidateReference>,
    pub independent_groups: usize,
}

/// Same vocabulary as the original curriculum for supported domains.
/// Unknown domains are not automatically granted a curriculum.
pub fn domain_query(domain: &str) -> Option<&'static str> {
    match domain {
        "live_pulse" => Some("software observability service monitoring health checks heartbeat incident detection"),
        "vision_image_understanding" => Some("visión artificial procesamiento de imágenes OpenCV Pillow"),
        "code_repair" => Some("ingeniería de software depuración pruebas reproducibles"),
        "code_repair_build_tests" => Some("ingeniería de software código depuración pruebas testing pytest unittest"),
        "system_governance" => Some("gobernanza de sistemas software auditoría trazabilidad"),
        "learning" => Some("learning curriculum evidence evaluation competence aprendizaje evaluación"),
        _ => None,
    }
}

fn terms(s: &str) -> BTreeSet<String> {
    const STOP: [&str; 11] = ["para","como","que","una","con","por","del","the","and","mission","neurona"];
    s.to_lowercase().split(|c: char| !(c.is_ascii_alphanumeric() || "áéíóúñ".contains(c)))
        .filter(|w| w.chars().count() >= 3 && !STOP.contains(w))
        .map(str::to_owned).collect()
}

/// Only candidate references leave this selector, never trusted facts or raw
/// instructions. Distinct groups are catalog assertions, not inferred from URLs.
pub fn prepare(domain: &str, objective: &str, materials: &[Material]) -> Result<LessonCandidate, Error> {
    if objective.trim().is_empty() || objective.len() > 512 || objective.contains('\0')
        || materials.len() > 32 {
        return Err(Error::Invalid);
    }
    let vocab = domain_query(domain).ok_or(Error::Invalid)?;
    let wanted = terms(&format!("{objective} {vocab}"));
    let mut ids = BTreeSet::new();
    let mut ranked = Vec::new();
    for m in materials {
        if !ids.insert(m.id.as_str()) {
            return Err(Error::Conflict);
        }
        if m.domain != domain { continue; }
        let overlap = terms(&m.content).intersection(&wanted).count();
        // Conservative new threshold, rather than automatic trust by host.
        if overlap > 0 && overlap * 10 >= wanted.len() {
            ranked.push((overlap, m));
        }
    }
    ranked.sort_by(|a,b| b.0.cmp(&a.0).then_with(|| a.1.id.cmp(&b.1.id)));
    let mut groups = BTreeSet::new();
    let mut digests = BTreeSet::new();
    let mut refs = Vec::new();
    for (overlap,m) in ranked {
        if groups.contains(m.origin_group.as_str()) || digests.contains(m.digest.as_str()) { continue; }
        groups.insert(m.origin_group.as_str());
        digests.insert(m.digest.as_str());
        refs.push(CandidateReference {
            id:m.id.clone(), source_ref:m.source_ref.clone(), origin_group:m.origin_group.clone(),
            sha256:m.digest.clone(), overlap,
        });
        if refs.len() == 5 { break; }
    }
    if groups.len() < 2 {
        return Err(Error::InsufficientMaterial);
    }
    Ok(LessonCandidate {domain:domain.into(),objective:objective.into(),material:refs,independent_groups:groups.len()})
}

#[cfg(test)]
mod tests {
    use super::*;

    fn material(id: &str, group: &str, domain: &str, text: &str) -> Material {
        let digest = format!("{:x}", Sha256::digest(text.as_bytes()));
        Material::verify(id,domain,group,"fixture:document",&digest,text.as_bytes()).unwrap()
    }

    const A: &str = "software auditoría trazabilidad de sistemas";
    const B: &str = "gobernanza software auditoría de registros";

    #[test]
    fn separate_groups_and_distinct_content_required() {
        let a = material("a","group-a","system_governance",A);
        let b = material("b","group-a","system_governance",B);
        assert_eq!(prepare("system_governance","auditoría",&[a,b]),Err(Error::InsufficientMaterial));
        let a = material("a","group-a","system_governance",A);
        let b = material("b","group-b","system_governance",A);
        assert_eq!(prepare("system_governance","auditoría",&[a,b]),Err(Error::InsufficientMaterial));
    }

    #[test]
    fn rejects_wrong_domain_and_irrelevant_material() {
        let a = material("a","group-a","system_governance",A);
        let b = material("b","group-b","learning",B);
        let c = material("c","group-c","system_governance","astronomy galaxy planets");
        assert_eq!(prepare("system_governance","auditoría",&[a,b,c]),Err(Error::InsufficientMaterial));
    }

    #[test]
    fn returns_only_referenced_candidates_and_deterministic_order() {
        let a = material("a","group-a","system_governance",A);
        let b = material("b","group-b","system_governance",B);
        let result = prepare("system_governance","auditoría",&[b,a]).unwrap();
        assert_eq!(result.independent_groups,2);
        assert_eq!(result.material.len(),2);
        assert_eq!(result.material[0].id,"a");
        assert_eq!(result.material[0].sha256.len(),64);
    }

    #[test]
    fn wrong_bytes_never_create_material() {
        let digest = format!("{:x}",Sha256::digest(A.as_bytes()));
        assert!(matches!(Material::verify("a","system_governance","g","fixture:a",&digest,B.as_bytes()),Err(Error::DigestMismatch)));
    }

    #[test]
    fn duplicated_candidate_identity_is_conflict() {
        let a = material("a","group-a","system_governance",A);
        let b = material("a","group-b","system_governance",B);
        assert_eq!(prepare("system_governance","auditoría",&[a,b]),Err(Error::Conflict));
        assert_eq!(prepare("unknown","test",&[]),Err(Error::Invalid));
    }
}
