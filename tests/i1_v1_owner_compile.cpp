// Compile-only: no entry point and no SQLite calls.
#include "private_observation_broker.hpp"
#include <type_traits>

using namespace axial_contact;
using F=World::Fresh;
using B=private_delivery::Broker;
using A=private_delivery::AxialSource;

template<class T,class=void> struct HasTake:std::false_type {};
template<class T> struct HasTake<T,std::void_t<decltype(std::declval<T&&>().take())>>:std::true_type {};

static_assert(!std::is_default_constructible_v<F> && !std::is_copy_constructible_v<F>);
static_assert(std::is_move_constructible_v<F> && !std::is_move_assignable_v<F>);
static_assert(!std::is_constructible_v<F,std::unique_ptr<World>> && !HasTake<F>::value);
static_assert(std::is_same_v<decltype(World::createFresh(QString{},Config{})),F>);
static_assert(!std::is_constructible_v<A,F&&>);
static_assert(!std::is_constructible_v<B,F&&,QByteArray,std::set<int>,QString,private_delivery::Recorder&>);
static_assert(!std::is_copy_constructible_v<Tx> && !std::is_move_constructible_v<Tx>);
static_assert(std::is_nothrow_destructible_v<Tx>);
static_assert(noexcept(std::declval<const Db&>().rollbackNoThrow()));
static_assert(std::is_same_v<decltype(std::declval<const World&>().verify()),std::vector<Row>>);
