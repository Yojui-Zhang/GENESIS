#pragma once
#include "../i1_evidence_belief/evidence.hpp"
#include "../i1_evidence_belief/nc16/inquiry.hpp"
#include <functional>
#include <string>
#include <vector>
namespace fm17 {
enum class Op { STATUS, RECALL, EXPLAIN, VERIFY, STOP };
std::string op_name(Op);
bool parse_op(const std::string&,Op&);
struct Binding {std::string phrase; Op op=Op::STATUS;};
struct Experience {unsigned sequence=0; std::string operation,outcome,detail;};
struct Goal {std::string scope,key; unsigned budget=0; bool active=false,used=false;};
struct IndividualSession {
 std::string identity;
 unsigned sequence=0,evidence_order=0;
 std::vector<Binding> bindings;
 std::vector<Experience> experiences;
 nc15::Actor belief;
 Goal goal;
 std::string last_reason;
 bool pending=false;
 std::size_t logical_bytes() const;
};
constexpr std::size_t PRIVATE_LIMIT=32*1024, CHECKPOINT_LIMIT=64*1024, MAX_BINDINGS=12, MAX_EXPERIENCES=32;
bool valid_identity(const std::string&);
IndividualSession create_individual(const std::string& id);
// Transactional ordinary local file only; no external lookup or recovery logs.
void save_checkpoint(const std::string& directory,const IndividualSession&);
IndividualSession load_checkpoint(const std::string& directory,const std::string& id);
// Called by functional lane after an actual confirmed action, never on passive recall/status.
void remember(IndividualSession&,const std::string& operation,const std::string& outcome,const std::string& detail);
struct Receipt {std::string status,operation,detail,before_status,before_value,after_status,after_value,handle,source_id; unsigned cost=0; bool confirmed=false;};
using Commit=std::function<bool(const nc16::InquiryDecision&,const nc15::BeliefView&,unsigned)>;
std::string teach(IndividualSession&,const std::string& phrase,Op,bool correction);
bool lookup(const IndividualSession&,const std::string& phrase,Op&);
Receipt learn_source(IndividualSession&,const std::string& directory,const std::string& id);
Receipt execute(IndividualSession&,Op,const std::string& directory,const Commit&);
}
