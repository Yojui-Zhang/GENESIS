#pragma once
// Isolated type candidate. No new transport, C/R binding or authority grant.
#include "intent_wire.hpp"
#include <functional>

namespace i1_session_research {
class OwnedIntentSession final {
    // Order matters: wire borrows only this peer, and dies before it. The
    // caller can never borrow either. No reset, reseat or replacement path.
    private_delivery::Probe peer;
    private_delivery::IntentWire wire;
public:
    OwnedIntentSession(const QString& exe, private_delivery::Recorder& recorder,
                       const QByteArray& session)
        : peer(exe,recorder,session), wire(peer) {}
    OwnedIntentSession(const OwnedIntentSession&)=delete;
    OwnedIntentSession& operator=(const OwnedIntentSession&)=delete;
    OwnedIntentSession(OwnedIntentSession&&)=delete;
    OwnedIntentSession& operator=(OwnedIntentSession&&)=delete;

    template<class Audit,class Witness,class OnProposal>
    private_delivery::IntentWire::Reply exchange(const QByteArray& frame,
                                                  Audit& audit,Witness& witness,
                                                  OnProposal& onProposal) {
        // Synchronous trusted callbacks; no extra functor copy on wire entry.
        // Reentry is handled by the original wire seal, never by destroying
        // members while an outer call is on the stack. Failed entered rounds
        // can only be abandoned/destroyed, not reset via this interface.
        return wire.exchange(frame,std::ref(audit),std::ref(witness),std::ref(onProposal));
    }
    int pid() const { return wire.pid(); }
    void close() { wire.close(); }
};
} // namespace i1_session_research
