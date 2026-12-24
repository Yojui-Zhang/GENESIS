// Compile-only interface regression; no main, link, evaluated Db, or SQL.
#include "private_observation_broker.hpp"
#include <type_traits>
using D=axial_contact::Db;
using T=axial_contact::Tx;
using W=axial_contact::World;
using C=axial_contact::Config;
using R=axial_contact::Row;
using Q=axial_contact::Request;
static_assert(std::is_same_v<decltype(std::declval<const W&>().verify()),std::vector<R>>);
static_assert(std::is_same_v<decltype(std::declval<W&>().submit(std::declval<const Q&>())),R>);
static_assert(noexcept(std::declval<const D&>().rollbackNoThrow()));
static_assert(std::is_same_v<decltype(std::declval<const D&>().rollbackNoThrow()),int>);
static_assert(noexcept(std::declval<const D&>().poison()));
static_assert(std::is_nothrow_destructible_v<T>);
static_assert(std::is_same_v<decltype(W::createFresh(std::declval<const QString&>(),std::declval<C>())),W::Fresh>);
static_assert(!std::is_copy_constructible_v<W::Fresh>);
