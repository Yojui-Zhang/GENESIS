// Syntax-only. No main, evaluated factory, test invocation, database or IPC.
#include "owned_intent_session.hpp"
#include <type_traits>
#include <utility>

using private_delivery::Probe;
using private_delivery::IntentWire;
using private_delivery::Recorder;
using S=i1_session_research::OwnedIntentSession;

// Strong baseline: a single existing Probe can be used to construct two
// separately initialized wires, and its legacy dispatch methods are public.
// This function is deliberately never called.
[[maybe_unused]] static void legacySurface(Probe& peer,const QByteArray& frame) {
    IntentWire first(peer);
    IntentWire second(peer);
    (void)first.pid();
    (void)second.pid();
    (void)peer.deliver(frame);
    (void)peer.intent();
}
static_assert(std::is_constructible_v<IntentWire,Probe&>);

// Actual body instantiation rather than a decltype-only positive signature
// check. No implementation of these functors, no link or execution.
struct Check {
    Check(const Check&)=delete;
    Check(Check&&)=delete;
    bool operator()();
};
struct Proposal {
    Proposal(const Proposal&)=delete;
    Proposal(Proposal&&)=delete;
    void operator()(const QByteArray&);
};
[[maybe_unused]] static void allowed(S& session,const QByteArray& frame,
                                    Check& audit,Check& witness,Proposal& proposal) {
    const IntentWire::Reply result=session.exchange(frame,audit,witness,proposal);
    const int pid=session.pid();
    (void)result;
    (void)pid;
    session.close();
}
static_assert(std::is_constructible_v<S,const QString&,Recorder&,const QByteArray&>);

#define HAS_EXPR(Name,Expr) \
    template<class T,class=void> struct Name:std::false_type {}; \
    template<class T> struct Name<T,std::void_t<decltype(Expr)>>:std::true_type {}
HAS_EXPR(HasPeerField,std::declval<T&>().peer);
HAS_EXPR(HasWireField,std::declval<T&>().wire);
HAS_EXPR(HasPeer,std::declval<T&>().peer());
HAS_EXPR(HasWire,std::declval<T&>().wire());
HAS_EXPR(HasGet,std::declval<T&>().get());
HAS_EXPR(HasTake,std::declval<T&&>().take());
HAS_EXPR(HasDeliver,std::declval<T&>().deliver(std::declval<const QByteArray&>()));
HAS_EXPR(HasIntent,std::declval<T&>().intent());
HAS_EXPR(HasSend,std::declval<T&>().send(std::declval<const QByteArray&>()));
HAS_EXPR(HasReceive,std::declval<T&>().receive(10));
HAS_EXPR(HasReset,std::declval<T&>().reset());
HAS_EXPR(HasRebuild,std::declval<T&>().rebuild());
#undef HAS_EXPR

// New ownership must be only from its construction arguments, never borrowed
// from a live peer or wire. The original legacy types intentionally still exist.
static_assert(std::is_final_v<S> && !std::is_default_constructible_v<S>);
static_assert(!std::is_copy_constructible_v<S> && !std::is_move_constructible_v<S>);
static_assert(!std::is_copy_assignable_v<S> && !std::is_move_assignable_v<S>);
static_assert(!std::is_constructible_v<S,Probe&> && !std::is_constructible_v<S,Probe&&>);
static_assert(!std::is_constructible_v<S,IntentWire&> && !std::is_constructible_v<S,IntentWire&&>);
static_assert(!std::is_constructible_v<S,Probe&,Recorder&,QByteArray>);
static_assert(!std::is_constructible_v<IntentWire,S&> && !std::is_constructible_v<Probe,S&>);
static_assert(!std::is_convertible_v<S&,Probe&> && !std::is_convertible_v<S&,IntentWire&>);
static_assert(!std::is_convertible_v<const S&,const Probe&> && !std::is_convertible_v<const S&,const IntentWire&>);
static_assert(!std::is_convertible_v<S&,Probe*> && !std::is_convertible_v<S&,IntentWire*>);
static_assert(!HasPeerField<S>::value && !HasWireField<S>::value && !HasPeer<S>::value && !HasWire<S>::value);
static_assert(!HasGet<S>::value && !HasTake<S>::value);
static_assert(!HasDeliver<S>::value && !HasIntent<S>::value);
static_assert(!HasSend<S>::value && !HasReceive<S>::value);
static_assert(!HasReset<S>::value && !HasRebuild<S>::value);
