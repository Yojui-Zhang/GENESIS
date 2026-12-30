#pragma once
#include <array>
#include <string>
#include <vector>
namespace nc15 {
struct Evidence {
 std::string source_reference, source_revision, source_digest, effective_scope, claim_key, claim_value, evidence_location, authority_basis;
 std::string version, supersedes_version, original_line;
 unsigned observed_order=0;
 bool eligible=false;
};
struct Bundle { std::string id; std::vector<Evidence> records; };
// Only called on explicit acquisition of an allowlisted bundle. Throws on malformed/unverified input.
Bundle acquire(const std::string& directory, const std::string& id, unsigned observed_order);
struct BeliefView { std::string status, value, reason; std::vector<Evidence> support; };
class Actor {
 std::vector<Evidence> records_;
 unsigned order_=0;
 // Record index+1 by first-encounter scope/key. B1 arrival order is
 // intentionally independent of immutable first-observed source custody.
 std::array<std::size_t,8> latest_{};
public:
 void learn(const Bundle& bundle);
 BeliefView believe(const std::string& scope,const std::string& key) const;
 BeliefView historical(const std::string& scope,const std::string& key,const std::string& version) const;
 std::vector<Evidence> history(const std::string& scope,const std::string& key) const;
 std::vector<Evidence> inspected() const;
 std::vector<std::string> baselines(const std::string& scope,const std::string& key) const;
 std::size_t logical_bytes() const;
};
}
