#![forbid(unsafe_code)]
//! Isolated verified model import. The caller must provide an app-private root.
//! No network, production authorization, deletion, or model execution.

pub mod curriculum;

use sha2::{Digest, Sha256};
use std::fs::{self, File, OpenOptions};
use std::io::{self, Read, Write};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};

#[derive(Clone, Copy, Debug)]
pub struct Manifest {
    sha256: &'static str,
    limit: u64,
}

pub const QWEN: Manifest = Manifest {
    sha256: "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db",
    limit: 600 * 1048576,
};
pub const NOMIC: Manifest = Manifest {
    sha256: "b5fb2811647b8ef461519a68a3bf67014a84a66a130c8a2af9413ff9f06d3f22",
    limit: 400 * 1048576,
};

static SEQUENCE: AtomicU64 = AtomicU64::new(0);

#[derive(Debug)]
pub enum Error {
    Io(io::Error),
    InvalidRoot,
    Size,
    Digest,
    NotRegular,
    Busy,
}

impl From<io::Error> for Error {
    fn from(value: io::Error) -> Self {
        Self::Io(value)
    }
}

type Result<T> = std::result::Result<T, Error>;

pub struct Store {
    root: PathBuf,
}

struct Partial(PathBuf);

impl Drop for Partial {
    fn drop(&mut self) {
        let _ = fs::remove_file(&self.0);
    }
}

// A private per-model directory lock serializes cooperating processes.
// A crash can leave the lock behind; fail closed until explicitly reconciled.
struct ImportLock(PathBuf);

impl Drop for ImportLock {
    fn drop(&mut self) {
        let _ = fs::remove_dir(&self.0);
    }
}

fn stream<R: Read, W: Write>(mut input: R, mut output: W, manifest: Manifest) -> Result<u64> {
    let mut buf = vec![0_u8; 128 * 1024];
    let mut digest = Sha256::new();
    let mut total = 0_u64;
    loop {
        let n = input.read(&mut buf)?;
        if n == 0 {
            break;
        }
        total = total.checked_add(n as u64).ok_or(Error::Size)?;
        if total > manifest.limit {
            return Err(Error::Size);
        }
        output.write_all(&buf[..n])?;
        digest.update(&buf[..n]);
    }
    if total == 0 {
        return Err(Error::Size);
    }
    if format!("{:x}", digest.finalize()) != manifest.sha256 {
        return Err(Error::Digest);
    }
    Ok(total)
}

impl Store {
    /// Existing private directory only; no directory creation outside the caller.
    pub fn open(root: &Path) -> Result<Self> {
        let meta = fs::symlink_metadata(root)?;
        if !meta.is_dir() || meta.file_type().is_symlink() {
            return Err(Error::InvalidRoot);
        }
        Ok(Self {
            root: root.canonicalize()?,
        })
    }

    fn target(&self, manifest: Manifest) -> PathBuf {
        self.root.join(format!("{}.gguf", manifest.sha256))
    }

    /// Rehash on each acquisition; the caller must own the directory and
    /// prevent concurrent untrusted mutation while inference opens the path.
    pub fn acquire(&self, manifest: Manifest) -> Result<PathBuf> {
        let target = self.target(manifest);
        let meta = fs::symlink_metadata(&target)?;
        if !meta.is_file() || meta.file_type().is_symlink() {
            return Err(Error::NotRegular);
        }
        if meta.len() == 0 || meta.len() > manifest.limit {
            return Err(Error::Size);
        }
        stream(File::open(&target)?, io::sink(), manifest)?;
        Ok(target)
    }

    /// Content-addressed publication via same-directory atomic rename.
    /// A per-model lock serializes cooperating writers, not hostile processes.
    /// Existing valid content is reused; corrupted content fails closed.
    pub fn install<R: Read>(&self, manifest: Manifest, source: R) -> Result<PathBuf> {
        let target = self.target(manifest);
        match self.acquire(manifest) {
            Ok(path) => return Ok(path),
            Err(Error::Io(e)) if e.kind() == io::ErrorKind::NotFound => {}
            Err(e) => return Err(e),
        }
        let lock_path = self.root.join(format!(".{}.lock", manifest.sha256));
        let mut lock = None;
        for _ in 0..100 {
            match fs::create_dir(&lock_path) {
                Ok(()) => {
                    lock = Some(ImportLock(lock_path.clone()));
                    break;
                }
                Err(e) if e.kind() == io::ErrorKind::AlreadyExists => {
                    if let Ok(path) = self.acquire(manifest) {
                        return Ok(path);
                    }
                    std::thread::sleep(std::time::Duration::from_millis(50));
                }
                Err(e) => return Err(e.into()),
            }
        }
        let _lock = lock.ok_or(Error::Busy)?;
        match self.acquire(manifest) {
            Ok(path) => return Ok(path),
            Err(Error::Io(e)) if e.kind() == io::ErrorKind::NotFound => {}
            Err(e) => return Err(e),
        }
        let (partial, mut out) = loop {
            let seq = SEQUENCE.fetch_add(1, Ordering::Relaxed);
            let path = self
                .root
                .join(format!(".import-{}-{seq}.part", std::process::id()));
            match OpenOptions::new().write(true).create_new(true).open(&path) {
                Ok(file) => break (Partial(path), file),
                Err(e) if e.kind() == io::ErrorKind::AlreadyExists => continue,
                Err(e) => return Err(e.into()),
            }
        };
        stream(source, &mut out, manifest)?;
        out.sync_all()?;
        drop(out);
        // All cooperating writers hold the lock. Do not rename over an
        // existing target, including a corrupted file.
        match self.acquire(manifest) {
            Ok(path) => return Ok(path),
            Err(Error::Io(e)) if e.kind() == io::ErrorKind::NotFound => {}
            Err(e) => return Err(e),
        }
        fs::rename(&partial.0, &target)?;
        drop(partial);
        #[cfg(unix)]
        File::open(&self.root)?.sync_all()?;
        self.acquire(manifest)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Cursor;

    const GOOD: &[u8] = b"abc";
    const TEST: Manifest = Manifest {
        sha256: "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
        limit: 3,
    };
    struct Lab(PathBuf);

    impl Lab {
        fn new() -> Self {
            let path = std::env::temp_dir().join(format!(
                "triade-model-lab-{}-{}",
                std::process::id(),
                SEQUENCE.fetch_add(1, Ordering::Relaxed)
            ));
            fs::create_dir(&path).unwrap();
            Self(path)
        }
    }

    impl Drop for Lab {
        fn drop(&mut self) {
            let _ = fs::remove_dir_all(&self.0);
        }
    }

    #[test]
    fn verified_install_reopen_and_reuse() {
        let lab = Lab::new();
        let store = Store::open(&lab.0).unwrap();
        let installed = store.install(TEST, GOOD).unwrap();
        drop(store);
        let store = Store::open(&lab.0).unwrap();
        assert_eq!(store.acquire(TEST).unwrap(), installed);
        assert_eq!(store.install(TEST, &b"wrong"[..]).unwrap(), installed);
        assert_eq!(fs::read(installed).unwrap(), GOOD);
        assert_eq!(fs::read_dir(&lab.0).unwrap().count(), 1);
    }

    #[test]
    fn corrupt_oversize_and_empty_imports_never_publish() {
        let lab = Lab::new();
        let store = Store::open(&lab.0).unwrap();
        for bytes in [&b"bad"[..], &b"abcd"[..], &b""[..]] {
            assert!(store.install(TEST, bytes).is_err());
            assert!(store.acquire(TEST).is_err());
            assert_eq!(fs::read_dir(&lab.0).unwrap().count(), 0);
        }
    }

    struct Interrupted(bool);

    impl Read for Interrupted {
        fn read(&mut self, buf: &mut [u8]) -> io::Result<usize> {
            if self.0 {
                return Err(io::Error::new(io::ErrorKind::ConnectionReset, "fixture"));
            }
            self.0 = true;
            Cursor::new(b"a").read(buf)
        }
    }

    #[test]
    fn interrupted_stream_can_be_retried() {
        let lab = Lab::new();
        let store = Store::open(&lab.0).unwrap();
        assert!(store.install(TEST, Interrupted(false)).is_err());
        assert_eq!(fs::read_dir(&lab.0).unwrap().count(), 0);
        assert!(store.install(TEST, GOOD).is_ok());
    }

    #[test]
    fn tampered_published_content_is_not_returned_or_overwritten() {
        let lab = Lab::new();
        let store = Store::open(&lab.0).unwrap();
        let installed = store.install(TEST, GOOD).unwrap();
        fs::write(&installed, b"bad").unwrap();
        assert!(matches!(store.acquire(TEST), Err(Error::Digest)));
        assert!(matches!(store.install(TEST, GOOD), Err(Error::Digest)));
        assert_eq!(fs::read(installed).unwrap(), b"bad");
    }

    #[test]
    fn simultaneous_imports_publish_one_verified_object() {
        let lab = Lab::new();
        std::thread::scope(|scope| {
            let root = &lab.0;
            let first = scope.spawn(|| Store::open(root).unwrap().install(TEST, GOOD).unwrap());
            let second = scope.spawn(|| Store::open(root).unwrap().install(TEST, GOOD).unwrap());
            assert_eq!(first.join().unwrap(), second.join().unwrap());
        });
        assert_eq!(fs::read_dir(&lab.0).unwrap().count(), 1);
    }
}
