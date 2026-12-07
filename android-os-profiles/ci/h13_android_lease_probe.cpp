// Android laboratory: exact JNI lease header, independent native processes.
// No model loads, app UID, production memory or GPU claims.
#include "h13_model_lease.hpp"
#include <cerrno>
#include <cstdlib>
#include <iostream>
#include <poll.h>
#include <signal.h>
#include <sys/wait.h>

static void require(bool condition, const char* reason) {
    if (!condition) throw std::runtime_error(reason);
}

static int wait_child(pid_t pid) {
    int status = 0;
    require(waitpid(pid, &status, 0) == pid, "waitpid");
    return status;
}

static int contend(const char* executable, const std::string& path) {
    const pid_t pid = fork();
    require(pid >= 0, "fork contender");
    if (pid == 0) {
        execl(executable, executable, "try", path.c_str(), nullptr);
        _exit(126);
    }
    const int status = wait_child(pid);
    require(WIFEXITED(status), "contender exited abnormally");
    return WEXITSTATUS(status);
}

static ino_t inode(const std::string& slot) {
    struct stat info{};
    require(stat(slot.c_str(), &info) == 0, "slot stat");
    return info.st_ino;
}

int main(int argc, char** argv) {
    try {
        if (argc == 3 && std::string(argv[1]) == "try") {
            try {
                TriadeModelLease lease(argv[2]);
                return 0;
            } catch (const std::runtime_error& e) {
                return std::string(e.what()) == "model slot busy or unavailable" ? 3 : 4;
            }
        }
        if (argc == 3 && std::string(argv[1]) == "hold") {
            TriadeModelLease lease(argv[2]);
            require(write(STDOUT_FILENO, "R", 1) == 1, "holder readiness");
            for (;;) pause();
        }
        require(argc == 2, "private fixture parent required");
        std::string pattern = std::string(argv[1]) + "/lease-XXXXXX";
        require(mkdtemp(pattern.data()) != nullptr, "private directory");
        const std::string qwen = pattern + "/qwen.gguf";
        const std::string nomic = pattern + "/nomic-v2.gguf";
        const std::string slot = pattern + "/native.slot";
        ino_t original{};
        {
            TriadeModelLease lease(qwen);
            original = inode(slot);
            require(contend(argv[0], nomic) == 3, "Qwen did not exclude Nomic");
        }
        require(contend(argv[0], nomic) == 0, "normal exit did not release");
        int ready[2];
        require(pipe(ready) == 0, "pipe");
        const pid_t holder = fork();
        require(holder >= 0, "fork holder");
        if (holder == 0) {
            close(ready[0]);
            if (dup2(ready[1], STDOUT_FILENO) < 0) _exit(125);
            close(ready[1]);
            execl(argv[0], argv[0], "hold", nomic.c_str(), nullptr);
            _exit(126);
        }
        close(ready[1]);
        try {
            pollfd watch{ready[0], POLLIN, 0};
            require(poll(&watch, 1, 5000) == 1 && (watch.revents & POLLIN), "holder readiness timeout");
            char marker = 0;
            require(read(ready[0], &marker, 1) == 1 && marker == 'R', "holder readiness invalid");
            require(contend(argv[0], qwen) == 3, "Nomic did not exclude Qwen");
            require(inode(slot) == original, "slot inode changed during ownership");
        } catch (...) {
            close(ready[0]);
            kill(holder, SIGKILL);
            wait_child(holder);
            throw;
        }
        close(ready[0]);
        require(kill(holder, SIGKILL) == 0, "kill holder");
        const int killed = wait_child(holder);
        require(WIFSIGNALED(killed) && WTERMSIG(killed) == SIGKILL, "holder termination");
        require(contend(argv[0], qwen) == 0, "kernel did not recover after SIGKILL");
        require(inode(slot) == original, "slot inode replaced");
        require(contend(argv[0], pattern + "/unknown.gguf") == 4, "unknown identity admitted");
        require(chmod(pattern.c_str(), 0755) == 0, "directory mode fixture");
        require(contend(argv[0], qwen) == 4, "nonprivate directory admitted");
        require(chmod(pattern.c_str(), 0700) == 0, "restore private mode");
        std::cout << "ANDROID_KERNEL_LEASE_PASS qwen_blocks_nomic=true nomic_blocks_qwen=true normal_release=true sigkill_recovery=true same_inode=true invalid_identity_denied=true public_directory_denied=true" << std::endl;
        return 0;
    } catch (const std::exception& e) {
        std::cerr << "ANDROID_KERNEL_LEASE_FAIL " << e.what() << std::endl;
        return 1;
    }
}
