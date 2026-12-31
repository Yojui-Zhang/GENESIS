#pragma once
#include "../compose_01/native_adapter.hpp"
#include <functional>
#include <string>
#include <string_view>
#include <vector>
namespace bridge_01 {
struct SetupSpec {
    std::string owner,epoch,recall_phrase,explain_phrase,status_phrase,unknown_phrase;
};
// All pointers are borrowed only during synchronous sink invocation. A sink
// can serialize actual public state and receipt values; never retain pointers.
struct SetupEvent {
    std::string_view stage,kind,phrase,qid,status;
    fm17::Op op=fm17::Op::STATUS;
    unsigned slot=0,arrival=0,part=0;
    const nc31::ObservationReceipt* observation=nullptr;
    const nc31::View* view=nullptr;
    const nc31::StepReceipt* receipt=nullptr;
    const std::vector<nc31::Work>* expired=nullptr;
};
using SetupSink=std::function<void(const nc32::Owner&,const SetupEvent&)>;
// One fresh independent ordinary NC32 owner; genuine native paid teaching,
// future known work, retained unknown need; no cloned/spent resource returned
// as a new usable owner. Harness controls any in-memory counterfactual copies.
nc32::Owner setup(const SetupSpec&,const SetupSink&);
// B1 normal manual native work path; independent of adapter execute/can_execute.
// Both exact current RECALL/EXPLAIN refs required; full prospective commit and
// actual native receipts through the existing controller, no replay or rollback.
compose_01::Execution direct(nc32::Owner&,const compose_01::RefSeq&,const compose_01::NativeHooks&);
}
