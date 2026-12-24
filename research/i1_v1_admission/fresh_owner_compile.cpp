// Compile-only contract. No main, no functions evaluated, no link/DB invocation.
#include "private_observation_broker.hpp"
#include <type_traits>
using W = axial_contact::World;
using F = W::Fresh;
using C = axial_contact::Config;
using A = private_delivery::AxialSource;
using B = private_delivery::Broker;
using R = private_delivery::Recorder;
static_assert(!std::is_default_constructible_v<F>);
static_assert(!std::is_copy_constructible_v<F> && !std::is_copy_assignable_v<F>);
static_assert(std::is_move_constructible_v<F> && !std::is_move_assignable_v<F>);
static_assert(!std::is_constructible_v<F,QString,std::unique_ptr<W>>);
static_assert(!std::is_constructible_v<F,QString> && !std::is_constructible_v<F,W*>);
static_assert(std::is_same_v<decltype(W::createFresh(std::declval<const QString&>(),std::declval<C>())),F>);
static_assert(std::is_same_v<decltype(W::create(std::declval<const QString&>(),std::declval<C>())),void>);
static_assert(std::is_constructible_v<A,F&&> && !std::is_constructible_v<A,F&>);
static_assert(std::is_constructible_v<A,const QString&>);
static_assert(std::is_constructible_v<B,F&&,QByteArray,std::set<int>,const QString&,R&>);
static_assert(!std::is_constructible_v<B,F&,QByteArray,std::set<int>,const QString&,R&>);
static_assert(std::is_constructible_v<B,QString,QByteArray,std::set<int>,const QString&,R&>);
