#pragma once
#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <map>
#include <optional>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace nc28 {
using Id=std::uint64_t;
inline constexpr std::size_t slot_cap=4, byte_cap=262144;
std::string id_hex(Id);
Id parse_id(std::string_view);
enum class Choice {HIT,KEEP,REPLACE,BYPASS};
const char* choice_name(Choice) noexcept;
struct Slot {Id id; std::size_t bytes;};
using ActorView=std::vector<Slot>;
struct Decision {Choice choice; std::vector<Id> victims; std::string reason;};
struct ReadReceipt {Id id; std::size_t bytes,reacquired; bool accepted,hit; std::string sha,reason;};
struct ApplyReceipt {bool accepted; Choice choice; std::vector<Id> evicted; std::size_t written; std::string reason;};

class SourceStore {
public:
    SourceStore(const std::filesystem::path& objects_tsv,const std::filesystem::path& source_dir);
    bool contains(Id) const noexcept;
    std::size_t size(Id) const;
    const std::string& digest(Id) const;
    // Each invocation actually opens and verifies this exact source payload.
    std::vector<std::uint8_t> read(Id) const;
private:
    struct Metadata {std::size_t bytes;std::string sha;};
    std::map<Id,Metadata> index_;
    std::filesystem::path source_dir_;
};

class Workspace {
public:
    explicit Workspace(const SourceStore&);
    ReadReceipt read(Id);
    ApplyReceipt apply(const Decision&);
    ActorView observe() const;
    std::vector<Id> lru_order() const;
    std::size_t bytes() const noexcept;
    std::size_t count() const noexcept;
    // Comparison intentionally concerns retained content and relative LRU order.
    // Formal intervention prestates have no pending miss.
    bool same_state(const Workspace&) const noexcept;
    std::vector<std::pair<Id,std::string>> digests() const;
    bool pending() const noexcept {return pending_.has_value();}
private:
    struct Entry {Id id;std::vector<std::uint8_t> data;};
    const SourceStore* source_;
    std::vector<Entry> resident_; // oldest first
    std::optional<Entry> pending_;
};
}
