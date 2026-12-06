package co.wataboo.triade.cognitivelab;

import java.io.File;
import java.io.IOException;
import java.io.RandomAccessFile;
import java.nio.channels.FileLock;
import java.nio.channels.OverlappingFileLockException;
import java.util.HashSet;
import java.util.Set;

/**
 * Cooperative cross-process kernel lock. Use a single private directory and
 * a stable file; never unlink or replace that file. Not authentication.
 * The process actually running a model must own this lock for the entire
 * model lifetime, including idle residency. Timeout is not ownership release.
 */
final class InferenceLease implements AutoCloseable {
    private static final Set<String> LOCAL = new HashSet<>();
    private final String key;
    private final RandomAccessFile handle;
    private final FileLock lock;
    private boolean closed;

    private InferenceLease(String key, RandomAccessFile handle, FileLock lock) {
        this.key = key;
        this.handle = handle;
        this.lock = lock;
    }

    static synchronized InferenceLease tryAcquire(File privateDirectory) throws IOException {
        if (privateDirectory == null || !privateDirectory.isDirectory())
            throw new IOException("private lock directory unavailable");
        File root = privateDirectory.getCanonicalFile();
        File file = new File(root, "inference-resource-v1.lock");
        if (!file.equals(file.getCanonicalFile()))
            throw new IOException("lock path redirected");
        String key = file.getPath();
        if (LOCAL.contains(key)) return null;
        // Do not truncate, rename or delete the shared lock file.
        RandomAccessFile handle = new RandomAccessFile(file, "rw");
        boolean transferred = false;
        try {
            FileLock lock;
            try {
                lock = handle.getChannel().tryLock();
            } catch (OverlappingFileLockException busy) {
                return null;
            }
            if (lock == null) return null;
            InferenceLease lease = new InferenceLease(key, handle, lock);
            LOCAL.add(key);
            transferred = true;
            return lease;
        } finally {
            if (!transferred) handle.close();
        }
    }

    synchronized boolean held() {
        return !closed && lock.isValid();
    }

    @Override public synchronized void close() throws IOException {
        if (closed) return;
        closed = true;
        try {
            lock.release();
        } finally {
            try {
                handle.close();
            } finally {
                synchronized (InferenceLease.class) { LOCAL.remove(key); }
            }
        }
    }
}
