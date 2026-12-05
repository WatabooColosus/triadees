//! Pure lease transitions, before durable transactional storage.
//! All time values come from a trusted caller in the same clock domain.
//! Expired ownership is denied; uncertain effects are never retried blindly.

use crate::task::State;

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Token {
    worker: String,
    generation: u64,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Lease {
    state: State,
    attempt: u32,
    max_attempts: u32,
    generation: u64,
    owner: Option<Token>,
    expires_at: Option<u64>,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Error {
    InvalidInput,
    NotEligible,
    NotOwner,
    Expired,
    Overflow,
    ReconciliationRequired,
}

impl Lease {
    pub fn new(max_attempts: u32) -> Result<Self, Error> {
        if max_attempts == 0 {
            return Err(Error::InvalidInput);
        }
        Ok(Self {
            state: State::Pending,
            attempt: 0,
            max_attempts,
            generation: 0,
            owner: None,
            expires_at: None,
        })
    }

    pub fn state(&self) -> State {
        self.state
    }

    pub fn claim(&mut self, worker: &str, now: u64, ttl: u64) -> Result<Token, Error> {
        if worker.trim().is_empty() || ttl == 0 {
            return Err(Error::InvalidInput);
        }
        if !matches!(self.state, State::Pending | State::Recovered)
            || self.attempt >= self.max_attempts
        {
            return Err(Error::NotEligible);
        }
        let expires = now.checked_add(ttl).ok_or(Error::Overflow)?;
        let generation = self.generation.checked_add(1).ok_or(Error::Overflow)?;
        let token = Token {
            worker: worker.to_owned(),
            generation,
        };
        self.attempt += 1;
        self.generation = generation;
        self.owner = Some(token.clone());
        self.expires_at = Some(expires);
        self.state = State::Leased;
        Ok(token)
    }

    fn check_owner(&self, token: &Token, now: u64) -> Result<(), Error> {
        if self.owner.as_ref() != Some(token) {
            return Err(Error::NotOwner);
        }
        if self.expires_at.is_none_or(|expires| now >= expires) {
            return Err(Error::Expired);
        }
        Ok(())
    }

    pub fn start(&mut self, token: &Token, now: u64) -> Result<(), Error> {
        self.check_owner(token, now)?;
        if self.state != State::Leased {
            return Err(Error::NotEligible);
        }
        self.state = State::Running;
        Ok(())
    }

    pub fn renew(&mut self, token: &Token, now: u64, ttl: u64) -> Result<(), Error> {
        self.check_owner(token, now)?;
        if !matches!(self.state, State::Leased | State::Running) || ttl == 0 {
            return Err(Error::NotEligible);
        }
        self.expires_at = Some(now.checked_add(ttl).ok_or(Error::Overflow)?);
        Ok(())
    }

    pub fn cancel_unstarted(&mut self, token: &Token, now: u64) -> Result<(), Error> {
        self.check_owner(token, now)?;
        if self.state != State::Leased {
            return Err(Error::ReconciliationRequired);
        }
        self.state = State::Cancelled;
        self.clear_owner();
        Ok(())
    }

    fn clear_owner(&mut self) {
        self.owner = None;
        self.expires_at = None;
    }

    pub fn recover_expired(&mut self, now: u64) -> bool {
        if !matches!(self.state, State::Leased | State::Running)
            || self.expires_at.is_none_or(|expires| now < expires)
        {
            return false;
        }
        // Deliberate stricter policy than the legacy queue: a running task
        // might already have applied an effect. No automatic redispatch until
        // a future reconciliation layer proves what occurred.
        self.state = if self.state == State::Running {
            State::CompletionUncertain
        } else if self.attempt >= self.max_attempts {
            State::DeadLetter
        } else {
            State::Recovered
        };
        self.clear_owner();
        true
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rejects_second_claim_and_expired_owner() {
        let mut lease = Lease::new(2).unwrap();
        let first = lease.claim("worker", 10, 5).unwrap();
        assert_eq!(lease.claim("other", 11, 5), Err(Error::NotEligible));
        assert_eq!(lease.start(&first, 15), Err(Error::Expired));
        assert!(lease.recover_expired(15));
        let second = lease.claim("worker", 15, 5).unwrap();
        assert_ne!(first, second);
        assert_eq!(lease.start(&first, 16), Err(Error::NotOwner));
        assert!(lease.recover_expired(20));
        assert_eq!(lease.state(), State::DeadLetter);
    }

    #[test]
    fn uncertain_running_work_cannot_be_replayed() {
        let mut lease = Lease::new(3).unwrap();
        let token = lease.claim("worker", 10, 5).unwrap();
        lease.start(&token, 11).unwrap();
        assert_eq!(
            lease.cancel_unstarted(&token, 12),
            Err(Error::ReconciliationRequired)
        );
        lease.renew(&token, 12, 10).unwrap();
        assert!(!lease.recover_expired(15));
        assert!(lease.recover_expired(22));
        assert_eq!(lease.state(), State::CompletionUncertain);
        assert_eq!(lease.claim("other", 23, 5), Err(Error::NotEligible));
    }

    #[test]
    fn cancellation_and_overflow_do_not_create_effects() {
        let mut lease = Lease::new(1).unwrap();
        assert_eq!(lease.claim("worker", u64::MAX, 1), Err(Error::Overflow));
        assert_eq!(lease.state(), State::Pending);
        let token = lease.claim("worker", 1, 5).unwrap();
        lease.cancel_unstarted(&token, 2).unwrap();
        assert_eq!(lease.state(), State::Cancelled);
        assert_eq!(lease.claim("worker", 3, 5), Err(Error::NotEligible));
    }
}
