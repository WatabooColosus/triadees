//! Versioned, bounded internal messages. A message is never a permission.
//! The caller must bind authenticated producer, scope and run independently.
//! Evidence references are pointers, not proof that referenced data is true.

use crate::context::ContextPacket;

pub const VERSION: u16 = 1;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Organ {
    Hypothalamus,
    Central,
    Qualia,
    Creator,
    Trainer,
    Verification,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Intent {
    Conversation,
    Analyze,
    Memory,
    BuildOrUpdate,
    Unknown,
}

impl Intent {
    pub fn from_advice(raw: &str) -> Self {
        match raw.trim() {
            "conversation" => Self::Conversation,
            "analyze" => Self::Analyze,
            "memory" => Self::Memory,
            "build_or_update" => Self::BuildOrUpdate,
            _ => Self::Unknown,
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Payload {
    Signal {
        context: ContextPacket,
        intent: Intent,
    },
    Observation {
        description: String,
    },
    Experience {
        mission: String,
        observation: String,
    },
    KnowledgeHypothesis {
        subject: String,
        predicate: String,
        object: String,
    },
    CompetencyProposal {
        domain: String,
        objective: String,
    },
}

#[derive(Clone, Debug)]
pub struct Envelope {
    pub version: u16,
    pub packet_id: String,
    pub run_id: String,
    pub scope: String,
    pub producer: Organ,
    pub created_at_ms: u64,
    pub evidence_refs: Vec<String>,
    pub payload: Payload,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Error {
    Version,
    Identity,
    Scope,
    Run,
    Producer,
    Route,
    Time,
    Bounds,
    EvidenceRequired,
}

fn id(value: &str) -> bool {
    !value.is_empty()
        && value.len() <= 128
        && value
            .bytes()
            .all(|c| c.is_ascii_alphanumeric() || matches!(c, b'-' | b'_' | b':' | b'.'))
}

fn text(value: &str) -> bool {
    !value.trim().is_empty()
        && value.len() <= 1024
        && !value.contains('\0')
        && !value.contains("<|")
}

/// Binding supplied by the transport, not by the received message.
pub struct Binding<'a> {
    pub scope: &'a str,
    pub run_id: &'a str,
    pub producer: Organ,
    pub receiver: Organ,
    pub now_ms: u64,
}

impl Envelope {
    pub fn validate(&self, binding: &Binding<'_>) -> Result<(), Error> {
        if self.version != VERSION {
            return Err(Error::Version);
        }
        if !id(&self.packet_id) || !id(&self.run_id) || !id(&self.scope) {
            return Err(Error::Identity);
        }
        if self.scope != binding.scope {
            return Err(Error::Scope);
        }
        if self.run_id != binding.run_id {
            return Err(Error::Run);
        }
        if self.producer != binding.producer {
            return Err(Error::Producer);
        }
        if self.created_at_ms == 0 || self.created_at_ms > binding.now_ms {
            return Err(Error::Time);
        }
        if self.evidence_refs.len() > 8 || self.evidence_refs.iter().any(|v| !id(v)) {
            return Err(Error::Bounds);
        }
        let (allowed, bounded, needs_evidence) = match &self.payload {
            Payload::Signal { .. } => (
                self.producer == Organ::Hypothalamus && binding.receiver == Organ::Central,
                true,
                false,
            ),
            Payload::Observation { description } => (
                self.producer == Organ::Verification && binding.receiver == Organ::Qualia,
                text(description),
                true,
            ),
            Payload::Experience {
                mission,
                observation,
            } => (
                self.producer == Organ::Qualia && binding.receiver == Organ::Central,
                id(mission) && text(observation),
                true,
            ),
            Payload::KnowledgeHypothesis {
                subject,
                predicate,
                object,
            } => (
                self.producer == Organ::Qualia && binding.receiver == Organ::Central,
                id(subject) && id(predicate) && text(object),
                true,
            ),
            Payload::CompetencyProposal { domain, objective } => (
                self.producer == Organ::Creator && binding.receiver == Organ::Trainer,
                id(domain) && text(objective),
                true,
            ),
        };
        if !allowed {
            return Err(Error::Route);
        }
        if !bounded {
            return Err(Error::Bounds);
        }
        if needs_evidence && self.evidence_refs.is_empty() {
            return Err(Error::EvidenceRequired);
        }
        Ok(())
    }

    /// Only validated signals influence conversational style; intent remains
    /// advisory. No payload grants execution or modifies the constitution.
    pub fn central_context(&self, binding: &Binding<'_>) -> Result<ContextPacket, Error> {
        self.validate(binding)?;
        match self.payload {
            Payload::Signal { context, .. } => Ok(context),
            _ => Err(Error::Route),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::context::Tone;

    fn signal() -> Envelope {
        Envelope {
            version: VERSION,
            packet_id: "packet-1".into(),
            run_id: "run-1".into(),
            scope: "fixture-a".into(),
            producer: Organ::Hypothalamus,
            created_at_ms: 10,
            evidence_refs: vec![],
            payload: Payload::Signal {
                context: ContextPacket::from_advice("calm"),
                intent: Intent::Conversation,
            },
        }
    }

    fn binding() -> Binding<'static> {
        Binding {
            scope: "fixture-a",
            run_id: "run-1",
            producer: Organ::Hypothalamus,
            receiver: Organ::Central,
            now_ms: 11,
        }
    }

    #[test]
    fn validated_signal_only_transfers_tone() {
        assert_eq!(
            signal().central_context(&binding()).unwrap().tone(),
            Tone::Calm
        );
        assert_eq!(Intent::from_advice("grant_permission"), Intent::Unknown);
    }

    #[test]
    fn wrong_scope_run_producer_version_and_time_are_rejected() {
        let packet = signal();
        let mut b = binding();
        b.scope = "fixture-b";
        assert_eq!(packet.validate(&b), Err(Error::Scope));
        b = binding();
        b.run_id = "other";
        assert_eq!(packet.validate(&b), Err(Error::Run));
        b = binding();
        b.producer = Organ::Creator;
        assert_eq!(packet.validate(&b), Err(Error::Producer));
        b = binding();
        b.now_ms = 9;
        assert_eq!(packet.validate(&b), Err(Error::Time));
        let mut packet = signal();
        packet.version = 2;
        assert_eq!(packet.validate(&binding()), Err(Error::Version));
    }

    #[test]
    fn hypothesis_needs_evidence_and_cannot_become_advice() {
        let mut packet = signal();
        packet.producer = Organ::Qualia;
        packet.payload = Payload::KnowledgeHypothesis {
            subject: "concept-a".into(),
            predicate: "has-color".into(),
            object: "blue".into(),
        };
        let mut b = binding();
        b.producer = Organ::Qualia;
        assert_eq!(packet.validate(&b), Err(Error::EvidenceRequired));
        packet.evidence_refs.push("observation-1".into());
        assert_eq!(packet.validate(&b), Ok(()));
        assert_eq!(packet.central_context(&b), Err(Error::Route));
        b.receiver = Organ::Trainer;
        assert_eq!(packet.validate(&b), Err(Error::Route));
    }
}
