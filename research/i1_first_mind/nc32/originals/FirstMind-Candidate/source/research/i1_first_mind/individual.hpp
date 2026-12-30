#pragma once
#include "../i1_evidence_belief/evidence.hpp"
#include "../i1_evidence_belief/nc16/inquiry.hpp"
#include <functional>
#include <array>
#include <string>
#include <vector>
namespace fm17 {
enum class Op { STATUS, RECALL, EXPLAIN, VERIFY, STOP };
std::string op_name(Op);
bool parse_op(const std::string&,Op&);
struct Binding {std::string phrase; Op op=Op::STATUS; unsigned uses=0,successes=0,unresolved=0; bool protected_binding=false; unsigned last_used=0;};
enum class MemoryPolicy { K0, K1, K2 };
struct Experience {unsigned sequence=0; std::string operation,outcome,detail;};
struct Goal {std::string scope,key; unsigned budget=0; bool active=false,used=false;};
// NC18: bounded private observed needs, independent of confirmed effect sequence.
struct UnknownNeed {std::string phrase,state; unsigned seen=0,last_seen=0,first_seen=0;};
struct CuriosityState {
 bool enabled=false; unsigned remaining=0,spent=0,observation=0,serial=0;
 bool renewable=false; unsigned total_granted=0;
 std::string epoch,pending_id,pending_phrase;
 std::vector<UnknownNeed> needs;
 std::size_t logical_bytes() const;
};
enum class LearningPolicy {NEVER,FIRST,SECOND,RESERVE,SIMPLE_RESERVE};
struct LearningDecision {std::string action,reason,phrase,question_id; unsigned seen=0,budget_before=0,budget_after=0;};
struct LearningSummary {unsigned serial=0,cost=0; std::string phrase,question_id,action,response,old_op,new_op,reason;};
struct FunctionHistory {unsigned attempts=0,successes=0,unresolved=0,rejected=0; std::string last;};
struct Autobiography {
 unsigned serial=0,dropped=0;
 std::vector<LearningSummary> summaries;
 std::array<FunctionHistory,5> functions{};
 std::size_t logical_bytes() const;
};
struct Capability {bool known=false,previously_succeeded=false,previously_unresolved=false; std::string prerequisite,history,reason; std::array<std::string,4> predictions;};
enum class ActivityPolicy {FIFO,FREQUENCY,FAIR};
struct ActivityState {bool enabled=false; unsigned operations=0;};
struct ActivityDecision {std::string action,phrase,reason; ActivityPolicy policy=ActivityPolicy::FIFO; unsigned observation=0,spent=0,operations=0;};
struct IndividualSession {
 std::string identity;
 unsigned sequence=0,evidence_order=0;
 std::vector<Binding> bindings;
 std::vector<Experience> experiences;
 nc15::Actor belief;
 Goal goal;
 std::string last_reason;
 bool pending=false;
 CuriosityState curiosity;
 Autobiography autobiography;
 ActivityState activity;
 MemoryPolicy memory_policy=MemoryPolicy::K0;
 unsigned memory_clock=0;
 std::size_t logical_bytes() const;
};
constexpr std::size_t PRIVATE_LIMIT=32*1024, CHECKPOINT_LIMIT=64*1024, MAX_BINDINGS=12, MAX_EXPERIENCES=32;
std::string set_memory_policy(IndividualSession&,MemoryPolicy);
std::string set_memory_protection(IndividualSession&,const std::string& phrase,bool protect);
std::string memory_victim(const IndividualSession&);
bool memory_can_learn(const IndividualSession&,const std::string&);
std::string memory_policy_name(MemoryPolicy);
bool valid_identity(const std::string&);
IndividualSession create_individual(const std::string& id,bool renewable=false);
// Transactional ordinary local file only; no external lookup or recovery logs.
void save_checkpoint(const std::string& directory,const IndividualSession&);
IndividualSession load_checkpoint(const std::string& directory,const std::string& id);
// Called by functional lane after an actual confirmed action, never on passive recall/status.
void remember(IndividualSession&,const std::string& operation,const std::string& outcome,const std::string& detail);
struct Receipt {std::string status,operation,detail,before_status,before_value,after_status,after_value,handle,source_id; unsigned cost=0; bool confirmed=false;};
using Commit=std::function<bool(const nc16::InquiryDecision&,const nc15::BeliefView&,unsigned)>;
struct ActivityReceipt {std::string status,reason; bool progressed=false; LearningDecision learning; Receipt functional;};
std::string set_activity(IndividualSession&,bool on);
ActivityDecision decide_next(const IndividualSession&,ActivityPolicy policy=ActivityPolicy::FIFO);
// Caller commits/flushes ActivityDecision before apply. Rechecks legality and same observed state.
ActivityReceipt apply_activity(IndividualSession&,const ActivityDecision&,const std::string& source_dir,const Commit&);
// Reconsiders existing observed need; no synthetic encounter/seen increment.
LearningDecision request_existing(IndividualSession&,const std::string& phrase);
// Epoch is caller-provided unique open/session token; old pending authority expires, no auto action.
void start_curiosity_session(IndividualSession&,const std::string& epoch);
std::string curiosity_budget(IndividualSession&,unsigned n);
// Explicit operator-only resource transfer, no learned or autonomous grant.
std::string grant_curiosity(IndividualSession&,const std::string& expected_identity,unsigned amount);
std::string curiosity_enable(IndividualSession&,bool on);
LearningDecision encounter(IndividualSession&,const std::string& phrase,LearningPolicy policy);
std::string respond(IndividualSession&,const std::string& question_id,const std::string& response,Op op=Op::STATUS);
// Learning activity and actual function outcomes are distinct from confirmed world/source effects.
void record_learning(IndividualSession&,const LearningDecision&);
void record_response(IndividualSession&,const std::string& id,const std::string& response,const std::string& op);
void record_correction(IndividualSession&,const std::string& phrase,Op old_op,Op new_op);
void expire_learning_question(IndividualSession&,const std::string& id);
std::string recall_learning(const IndividualSession&);
std::string explain_learning(const IndividualSession&);
Capability predict(const IndividualSession&,Op,bool known);
void record_outcome(IndividualSession&,Op,const std::string& phrase,const Receipt&);
std::string teach(IndividualSession&,const std::string& phrase,Op,bool correction);
bool lookup(const IndividualSession&,const std::string& phrase,Op&);
Receipt learn_source(IndividualSession&,const std::string& directory,const std::string& id);
Receipt execute(IndividualSession&,Op,const std::string& directory,const Commit&);
}
