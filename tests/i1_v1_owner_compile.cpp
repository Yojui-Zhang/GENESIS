// Compile-only: no entry point, evaluated factory, SQLite calls, or IPC.
#include "private_observation_broker.hpp"
#include <type_traits>

using namespace axial_contact;
using F=World::Fresh;
using P=World::ManagementPermit;
using B=private_delivery::Broker;
using A=private_delivery::AxialSource;

#define CAN_EXPR(Name,Expression) \
    template<class T,class=void> struct Name:std::false_type {}; \
    template<class T> struct Name<T,std::void_t<decltype(Expression)>>:std::true_type {}
CAN_EXPR(HasTake,std::declval<T&&>().take());
CAN_EXPR(HasPath,std::declval<T&>().path());
CAN_EXPR(HasOwned,std::declval<T&>().owned);
CAN_EXPR(HasGet,std::declval<T&>().get());
CAN_EXPR(HasSubmit,std::declval<T&>().submit(std::declval<const Request&>()));
CAN_EXPR(HasObserve,std::declval<T&>().observe(actor,1,1));
CAN_EXPR(HasAudit,std::declval<T&>().audit());
CAN_EXPR(HasVerify,std::declval<T&>().verify());
CAN_EXPR(HasCommand,std::declval<T&>().command(QByteArray{},'J',1,1));
CAN_EXPR(HasVerifyBound,std::declval<T&>().verifyBound(nullptr));
CAN_EXPR(HasSubmitImpl,std::declval<T&>().submitImpl(std::declval<const Request&>(),false,nullptr));
CAN_EXPR(HasCreateOwned,T::createOwned(QString{},Config{},nullptr));
CAN_EXPR(HasPermitPath,std::declval<T&>().path);
CAN_EXPR(HasPermitQuery,std::declval<T&>().query);
CAN_EXPR(HasRawClose,std::declval<T&>().closeOriginalOnce(true));
CAN_EXPR(HasAdmissionWitness,std::declval<T&>().admissionWitness(std::declval<const T&>(),std::initializer_list<const char*>{}));
#undef CAN_EXPR

static_assert(!std::is_default_constructible_v<F> && !std::is_copy_constructible_v<F>);
static_assert(std::is_move_constructible_v<F> && !std::is_move_assignable_v<F> && !std::is_copy_assignable_v<F>);
static_assert(!std::is_constructible_v<F,std::unique_ptr<World>> && !std::is_constructible_v<F,std::unique_ptr<World>,QByteArray,bool>);
static_assert(!std::is_default_constructible_v<P> && !std::is_constructible_v<P,QString,const Config&,bool>);
static_assert(std::is_move_constructible_v<P> && !std::is_copy_constructible_v<P> && !std::is_move_assignable_v<P> && !std::is_copy_assignable_v<P>);
static_assert(!HasPermitPath<P>::value && !HasPermitQuery<P>::value);
static_assert(std::is_same_v<decltype(World::createFresh(QString{},Config{})),F>); // no-permit signature; body refuses before open
static_assert(std::is_same_v<decltype(World::createFresh(QString{},Config{},std::declval<P&&>())),F>);
static_assert(!std::is_invocable_v<decltype(&World::createFresh),QString,Config,bool>);
static_assert(std::is_same_v<decltype(std::declval<F&>().advance(QByteArray{},1,3)),F::Receipt>);
static_assert(std::is_same_v<decltype(std::declval<F&>().revokeSensor(QByteArray{},1)),F::Receipt>);
static_assert(std::is_same_v<decltype(std::declval<F&>().inquireOriginal()),F::Receipt>);
static_assert(std::is_same_v<decltype(std::declval<F&>().disableManagementRead()),void>);
static_assert(std::is_same_v<decltype(std::declval<F&>().seal()),void>);
static_assert(!std::is_invocable_v<decltype(&F::advance),F&,QByteArray,int,int,bool>);
static_assert(!std::is_invocable_v<decltype(&F::advance),F&,Request>);
static_assert(!std::is_invocable_v<decltype(&F::revokeSensor),F&,QByteArray,int,int>);
static_assert(!std::is_invocable_v<decltype(&F::inquireOriginal),F&,QByteArray>);
static_assert(!HasTake<F>::value && !HasPath<F>::value && !HasOwned<F>::value && !HasGet<F>::value);
static_assert(!HasSubmit<F>::value && !HasObserve<F>::value && !HasAudit<F>::value && !HasVerify<F>::value && !HasCommand<F>::value);
static_assert(!HasVerifyBound<World>::value && !HasSubmitImpl<World>::value && !HasCreateOwned<World>::value);
static_assert(!std::is_constructible_v<World,F&&> && !std::is_convertible_v<F&&,World&> && !std::is_convertible_v<F&&,Db&>);
static_assert(!std::is_constructible_v<A,F&&>);
static_assert(!std::is_constructible_v<B,F&&,QByteArray,std::set<int>,QString,private_delivery::Recorder&>);
static_assert(!std::is_copy_constructible_v<Tx> && !std::is_move_constructible_v<Tx>);
static_assert(std::is_nothrow_destructible_v<Tx>);
static_assert(noexcept(std::declval<const Db&>().rollbackNoThrow()));
static_assert(std::is_same_v<decltype(std::declval<const World&>().verify()),std::vector<Row>>);
static_assert(std::is_same_v<decltype(std::declval<World&>().submit(std::declval<const Request&>())),Row>);

// CLOSE01 narrow terminal receipt, no evaluated call.
static_assert(std::is_same_v<decltype(std::declval<F&>().finishOriginal()),F::CloseReceipt>);
static_assert(std::is_same_v<decltype(std::declval<F::CloseReceipt>().sqliteCode),std::optional<int>>);
static_assert(!std::is_invocable_v<decltype(&F::finishOriginal),F&,bool> && !std::is_invocable_v<decltype(&F::finishOriginal),F&,QString>);
static_assert(!HasRawClose<Db>::value && !HasRawClose<F>::value && !HasRawClose<World>::value);
static_assert(std::is_same_v<decltype(std::declval<F::CloseReceipt>().finding),F::CloseFinding>);
using CloseResult=F::CloseFinding;
static_assert(CloseResult::OriginalHandleClosed!=CloseResult::OriginalHandleStillOpen &&
              CloseResult::OriginalHandleClosed!=CloseResult::CloseUnknown &&
              CloseResult::OriginalHandleClosed!=CloseResult::NotAttempted &&
              CloseResult::OriginalHandleStillOpen!=CloseResult::CloseUnknown &&
              CloseResult::OriginalHandleStillOpen!=CloseResult::NotAttempted &&
              CloseResult::CloseUnknown!=CloseResult::NotAttempted);

// SUP01 witness and research permit fields remain private to the trusted TU.
static_assert(!HasAdmissionWitness<F>::value);
static_assert(!std::is_constructible_v<P,QString,const Config&,bool,bool,admission_detail::Creation*>);
