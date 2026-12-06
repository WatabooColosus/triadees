//! Bounded private laboratory receipt wire format, not authentication.
use crate::diagnostic_receipt::{Backend, DiagnosticBatch};
use crate::engine_observation::LabCollector;

#[derive(Debug, PartialEq, Eq)]
pub enum Error { Wire, Slot }

/// Version, backend and reported installation label in first line.
/// C<TAB>samples<TAB>comma-separated metrics<TAB>lowercase output hex
/// T or X for timeout or lost worker, only at final slot.
/// Slots are implicit: four cases, three repetitions, in fixed order.
pub fn decode(wire: &str) -> Result<LabCollector, Error> {
    if wire.is_empty() || wire.len() > 2048 || !wire.is_ascii() || wire.ends_with('\n') {
        return Err(Error::Wire);
    }
    let mut lines = wire.split('\n');
    let header: Vec<_> = lines.next().ok_or(Error::Wire)?.split('\t').collect();
    let ["h64-v1", backend, device] = header.as_slice() else { return Err(Error::Wire); };
    if device.is_empty() || device.len() > 64 ||
        !device.bytes().all(|b| b.is_ascii_alphanumeric() || b"._:-".contains(&b)) {
        return Err(Error::Wire);
    }
    let backend = match *backend {
        "cpu" => Backend::Cpu,
        "vulkan-safe-12" => Backend::VulkanSafe12,
        _ => return Err(Error::Wire),
    };
    let mut batch = DiagnosticBatch::new(backend, (*device).into());
    let mut count = 0;
    for (i, line) in lines.enumerate() {
        if i >= 12 || line.len() > 160 { return Err(Error::Wire); }
        let case = (i / 3) as u8;
        let rep = (i % 3) as u8;
        let fields: Vec<_> = line.split('\t').collect();
        match fields.as_slice() {
            ["C", samples, metrics, output] => {
                let samples: u32 = samples.parse().map_err(|_| Error::Wire)?;
                if samples > 10000 { return Err(Error::Wire); }
                let metrics = metrics.split(',').map(|x| x.parse::<i64>().map_err(|_| Error::Wire))
                    .collect::<Result<Vec<_>, _>>()?;
                let expected = if backend == Backend::Cpu { 6 } else { 9 };
                if metrics.len() != expected || output.len() > 64 || output.len()%2 != 0 ||
                    !output.bytes().all(|b|b.is_ascii_digit()||(b'a'..=b'f').contains(&b)) {
                    return Err(Error::Wire);
                }
                let bytes = (0..output.len()).step_by(2).map(|j|
                    u8::from_str_radix(&output[j..j+2],16).map_err(|_|Error::Wire))
                    .collect::<Result<Vec<_>,_>>()?;
                batch.completed(case,rep,&metrics,&bytes,samples).map_err(|_|Error::Slot)?;
            }
            ["T"] | ["X"] => batch.worker_lost(case,rep,line=="T").map_err(|_|Error::Slot)?,
            _ => return Err(Error::Wire),
        }
        count+=1;
    }
    if count==0 {return Err(Error::Wire);}
    Ok(batch.into_collector())
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::engine_evidence::{Environment,Outcome,inference_batch_complete};
    #[test]
    fn complete_and_failure_are_lab_only() {
        let mut wire="h64-v1\tcpu\tfixture".to_string();
        for out in ["626c7565","34","61","63616c69656e7465"] {
            for _ in 0..3 {wire.push_str(&format!("\nC\t1\t0,12,1,100,512000,0\t{out}"));}
        }
        let batch=decode(&wire).unwrap().finish(1).unwrap();
        assert!(inference_batch_complete(&batch));
        assert_eq!(batch.key.context.environment,Environment::SoftwareLab);
        let batch=decode("h64-v1\tcpu\tfixture\nC\t1\t0,12,1,100,512000,0\t626c7565\nT").unwrap().finish(2).unwrap();
        assert_eq!(batch.trials[1].outcome,Outcome::Timeout);
        assert!(!inference_batch_complete(&batch));
    }
    #[test]
    fn malformed_and_appended_after_failure() {
        for wire in ["h64-v1\tcpu\tfixture", "h64-v1\tcpu\tfixture\nT\nT",
            "h64-v1\tcpu\tfixture\nC\t1\t0,12,1,100,512000,0\tzz",
            "h64-v1\tphysical\tfixture\nT", "h64-v1\tcpu\tfixture\nT\n"] {
            assert!(decode(wire).is_err());
        }
        let b=decode("h64-v1\tcpu\tfixture\nC\t1\t0,12,1,100,512000,0\t726564").unwrap().finish(1).unwrap();
        assert_eq!(b.trials[0].outcome,Outcome::Incorrect);
    }
}
