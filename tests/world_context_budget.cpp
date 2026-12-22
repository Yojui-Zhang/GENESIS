// R5f standalone byte gate, not part of the Runtime or an OS memory limit.
#include "../native/runtime/execution.hpp"

#include <openssl/evp.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>

#include <algorithm>
#include <array>
#include <cerrno>
#include <climits>
#include <cstdint>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

namespace {
using Bytes = std::vector<unsigned char>;
static_assert(CHAR_BIT == 8, "the frame format requires octets");

struct Error : std::runtime_error { using std::runtime_error::runtime_error; };
void check(bool ok, const char* why) { if (!ok) throw Error(why); }

struct Fd {
    int n;
    explicit Fd(int value) : n(value) { check(n >= 0, "cannot access input"); }
    ~Fd() { if (n >= 0) ::close(n); }
    Fd(const Fd&) = delete;
    Fd& operator=(const Fd&) = delete;
    Fd(Fd&& f) noexcept : n(std::exchange(f.n, -1)) {}
    void swap(Fd& f) noexcept { std::swap(n, f.n); }
};

struct Input {
    Fd parent;
    std::string name;
    struct stat meta;
    size_t size;
};

bool secluded_dir(int fd) {
    struct stat st{};
    check(::fstat(fd, &st) == 0 && S_ISDIR(st.st_mode), "invalid parent directory");
    return st.st_uid == ::geteuid() && (st.st_mode & 0077) == 0;
}

// Metadata only. Parent handles disallow symlinks in any path component;
// critically, there is no content fd, read, mapping or payload buffer here.
Input describe(const std::string& path) {
    check(!path.empty() && path.back() != '/', "a plain file is required");
    const int flags = O_PATH | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC;
    Fd dir(::open(path.front() == '/' ? "/" : ".", flags));
    bool private_path = secluded_dir(dir.n);
    size_t pos = 0;
    for (;;) {
        const auto slash = path.find('/', pos);
        const auto part = path.substr(pos, slash == std::string::npos ? slash : slash - pos);
        check(part != "..", "parent traversal is not allowed");
        if (slash == std::string::npos) {
            check(!part.empty() && part != ".", "a plain file is required");
            struct stat st{};
            check(::fstatat(dir.n, part.c_str(), &st, AT_SYMLINK_NOFOLLOW) == 0 &&
                  S_ISREG(st.st_mode) && st.st_uid == ::geteuid(), "need owned regular file");
            check(private_path || (st.st_mode & 0077) == 0, "input is not private");
            check(st.st_size >= 0 && static_cast<uintmax_t>(st.st_size) <=
                  std::numeric_limits<size_t>::max(), "invalid input size");
            return {std::move(dir), part, st, static_cast<size_t>(st.st_size)};
        }
        if (!part.empty() && part != ".") {
            Fd next(::openat(dir.n, part.c_str(), flags));
            dir.swap(next);
            private_path = secluded_dir(dir.n) || private_path;
        }
        pos = slash + 1;
    }
}

bool same_file(const struct stat& a, const struct stat& b) {
    return a.st_dev == b.st_dev && a.st_ino == b.st_ino;
}
bool stable(const struct stat& a, const struct stat& b) {
    return same_file(a, b) && a.st_mode == b.st_mode && a.st_uid == b.st_uid &&
           a.st_size == b.st_size && a.st_mtim.tv_sec == b.st_mtim.tv_sec &&
           a.st_mtim.tv_nsec == b.st_mtim.tv_nsec && a.st_ctim.tv_sec == b.st_ctim.tv_sec &&
           a.st_ctim.tv_nsec == b.st_ctim.tv_nsec;
}

struct BufferRecord {
    bool reserved = false, opened = false;
    size_t read_bytes = 0, buffer_bytes = 0;
    std::string digest;
};

Bytes load_granted(const Input& src, BufferRecord& record) {
    check(record.reserved, "payload without reservation");
    Fd file(::openat(src.parent.n, src.name.c_str(), O_RDONLY | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK));
    record.opened = true;
    struct stat current{};
    check(::fstat(file.n, &current) == 0 && stable(src.meta, current), "changed input");
    Bytes bytes(src.size);
    while (record.read_bytes < bytes.size()) {
        const size_t wanted = std::min<size_t>(1024 * 1024, bytes.size() - record.read_bytes);
        const ssize_t n = ::read(file.n, bytes.data() + record.read_bytes, wanted);
        if (n < 0 && errno == EINTR) continue;
        check(n > 0, "short or failed input read");
        record.read_bytes += static_cast<size_t>(n);
    }
    check(::fstat(file.n, &current) == 0 && stable(src.meta, current), "changed input during read");
    record.buffer_bytes = bytes.size();
    return bytes;
}

// Witness of the actual owned bytes. Comparison to the producer's independent
// expected SHA, C envelope parsing and Runtime replay are downstream, not done
// on denied files and not authenticated by this helper.
std::string digest(const Bytes& data) {
    static constexpr unsigned char empty = 0;
    std::array<unsigned char, EVP_MAX_MD_SIZE> raw{};
    unsigned int count = 0;
    check(EVP_Digest(data.empty() ? &empty : data.data(), data.size(), raw.data(), &count,
                     EVP_sha256(), nullptr) == 1 && count == 32, "digest failed");
    static constexpr char hex[] = "0123456789abcdef";
    std::string out;
    out.reserve(count * 2);
    for (unsigned i = 0; i != count; ++i) {
        out.push_back(hex[raw[i] >> 4]);
        out.push_back(hex[raw[i] & 15]);
    }
    return out;
}
std::string json_digest(const std::string& value) {
    return value.empty() ? "null" : "\"" + value + "\"";
}
}  // namespace

int main(int argc, char** argv) {
    try {
        check(argc == 3, "usage: budget-helper C_FRAME O_FRAME");
        const char* threads = std::getenv("GENESIS_ORT_THREADS");
        check(threads != nullptr && std::string_view(threads) == "1" &&
              std::getenv("GENESIS_SHARED_BYTES") != nullptr, "explicit one-thread budget required");
        auto ci = describe(argv[1]);
        auto oi = describe(argv[2]);
        check(!same_file(ci.meta, oi.meta), "roles alias the same file");

        execution::Resources owner("r5f-isolated-byte-gate");
        const size_t before = owner.retained();
        size_t after_c = before, after_o = before, after_o_scope = before, peak_payload = 0;
        BufferRecord c, o;
        bool tried_o = false;
        std::string after_digest;
        {
            // Each vector is destroyed *before* the Scope that tracks it.
            execution::Resources::Scope outer(owner);
            c.reserved = owner.reserve(ci.size);
            after_c = owner.retained();
            if (c.reserved) {
                const auto causal = load_granted(ci, c);
                c.digest = digest(causal);
                peak_payload = causal.size();
                {
                    execution::Resources::Scope child(owner);
                    tried_o = true;
                    o.reserved = owner.reserve(oi.size);
                    after_o = owner.retained();
                    if (o.reserved) {
                        const auto optional = load_granted(oi, o);
                        o.digest = digest(optional);
                        peak_payload = causal.size() + optional.size();
                    }
                }
                after_o_scope = owner.retained();
                after_digest = digest(causal);
                check(after_digest == c.digest, "mandatory buffer changed");
            } else {
                after_o = after_o_scope = owner.retained();  // optional not attempted
            }
        }
        const size_t after_c_scope = owner.retained();
        const bool accounting_ok = before == 0 && after_c == c.buffer_bytes &&
            after_o == peak_payload && after_o_scope == c.buffer_bytes && after_c_scope == before;
        check(accounting_ok, "retained and payload accounting differ");
        const char* verdict = !c.reserved ? "reject_c" : o.reserved ? "full" : "c_only";
        std::cout << std::boolalpha << "{\"schema\":1,\"decision\":\"" << verdict << "\""
            << ",\"cap\":" << owner.limit << ",\"threads\":" << owner.threads
            << ",\"c_bytes\":" << ci.size << ",\"o_bytes\":" << oi.size
            << ",\"c_reserved\":" << c.reserved << ",\"o_attempted\":" << tried_o
            << ",\"o_reserved\":" << o.reserved << ",\"c_opened\":" << c.opened
            << ",\"o_opened\":" << o.opened << ",\"c_read_bytes\":" << c.read_bytes
            << ",\"o_read_bytes\":" << o.read_bytes << ",\"c_sha256\":" << json_digest(c.digest)
            << ",\"o_sha256\":" << json_digest(o.digest)
            << ",\"c_after_sha256\":" << json_digest(after_digest)
            << ",\"retained_before\":" << before << ",\"retained_after_c\":" << after_c
            << ",\"retained_after_o\":" << after_o << ",\"retained_after_o_scope\":" << after_o_scope
            << ",\"retained_after_c_scope\":" << after_c_scope << ",\"c_buffer_bytes\":" << c.buffer_bytes
            << ",\"o_buffer_bytes\":" << o.buffer_bytes << ",\"peak_buffer_payload_bytes\":" << peak_payload
            << ",\"sizeof_byte\":" << sizeof(Bytes::value_type) << "}\n";
        return 0;
    } catch (const Error& e) {
        std::cerr << "budget-helper: " << e.what() << '\n';
    } catch (const std::exception&) {
        std::cerr << "budget-helper: invalid environment or runtime failure\n";
    }
    return 2;  // no acceptance receipt on metadata/allocation/I/O errors
}
