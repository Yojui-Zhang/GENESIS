#pragma once
#include <array>
#include <cstdint>
#include <string>
#include <vector>

namespace gnle9teacher {
struct Point { int x, y; };
// A projection of an already committed, eligible current own observation. Owner is
// only a private dedup key. No native object ID, goal, mask, or later scene here.
struct Cue {
    int owner;
    std::uint64_t token;
    std::string convention;  // public curriculum: exactly "near" or "far"
    int reference;           // public reference-station handle (1 or 2)
    Point ref, object1, object2;
};
struct Request { int strategy; Cue cue; };  // 0 = shared initial; then 1,2,3
struct Reply { int public_id, point; };     // 0 abstain; 1/2 public object handle
struct Stats {
    std::array<int,2> distinct_published{}, distinct_answered{}, abstentions{};
    std::array<int,4> charges{}; // common initial charged to all four strategies
    double wait_seconds=0, wall_seconds=0, cpu_seconds=0;
};
class Session {
public:
    explicit Session(const std::string& directory);
    Session(const std::string& initial_public, const std::string& initial_reply,
            const std::string& clarification_public, const std::string& clarification_reply);
    Session(const Session&)=delete;
    Session& operator=(const Session&)=delete;
    ~Session();
    // Exactly once each, in order. One reply per committed input in original order.
    // A protocol error is terminal; there is no fallback or repeat exchange.
    std::vector<Reply> exchange(int phase, const std::vector<Request>& committed);
    const Stats& stats() const noexcept { return stats_; }
private:
    int dir_=-1, next_=1;
    bool failed_=false;
    std::array<std::string,4> name_{};
    std::int64_t wait_ns_=0;
    Stats stats_{};
};
} // namespace gnle9teacher
