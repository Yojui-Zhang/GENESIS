#include "instance_scope.hpp"
#include <iostream>

using namespace request_scope;

// Mirror World::digest for the fixed root row only. Check against the archived
// P0 observation so changes to the formula cannot silently change the fixture.
static QByteArray content(const axial_contact::Config& cfg) {
    using namespace axial_contact;
    return hash(blob({cfg.bytes(),num(1),num(0),{},initial(cfg).bytes(),"root","root"}));
}

int main() {
    const axial_contact::Config cfg{"idle",1,1,100};
    const auto first=content(cfg);
    const auto rebuilt=content(axial_contact::Config::from(cfg.bytes()));
    require(first=="a47198e72d9c08e4fa5573cd5b16842d91c6973fbe5a3797e4547fd2fefb1a2c",
            "P0 mismatch");
    require(first==rebuilt && first!=content({"idle",1,1,105}),"content controls");
    std::cout<<"P0 match, rebuild identical, changed gap distinct"<<std::endl;

    const auto a=Instance::fresh(cfg.world,first);
    const auto b=Instance::fresh(cfg.world,rebuilt);
    require(a.binding()!=b.binding(),"creation reused");
    auto changed=a;
    changed.content=content({"idle",1,1,105});
    require(a.binding()!=changed.binding(),"content not bound");
    Request q{cfg.world,a.binding(),"trial","session1",QByteArray(32,'b'),
              QByteArray(64,'c'),QByteArray(64,'d'),1,7,8};
    const auto raw=q.bytes();
    Snapshot original{cfg.world,a.binding(),true,std::nullopt,raw};
    require(inspect(a,original,raw)==Verdict::ReviewOnly,"live");
    require(inspect(b,original,raw)==Verdict::Deny,"old snapshot");
    auto other=original;
    other.root=b.binding();
    require(inspect(b,other,raw)==Verdict::Deny,"old request");
    auto newRequest=q;
    newRequest.root=b.binding();
    other.live=newRequest.bytes();
    require(inspect(b,other,*other.live)==Verdict::ReviewOnly,"fresh request");
    other.receipt=raw;
    require(inspect(b,other,*other.live)==Verdict::Deny,"old receipt");

    // Negative control: a stale snapshot carrying a replayed pin cannot tell
    // that a later receipt exists. No action is executed in this fixture.
    const auto stale=original;
    const auto copiedPin=a;
    original.receipt=raw;
    original.live.reset();
    require(inspect(a,original,raw)==Verdict::ReceiptOnly,"receipt");
    q.key="new";
    require(inspect(a,original,q.bytes())==Verdict::Spent,"rekey");
    require(inspect(copiedPin,stale,raw)==Verdict::ReviewOnly,"copy indistinguishable");
    require(inspect(std::nullopt,stale,raw)==Verdict::Unknown,"restore");
    require(inspect(std::nullopt,original,raw)==Verdict::Unknown,"untrusted receipt");
    std::cout<<"fresh isolation OK, copied pin indistinguishable, no pin unknown"<<std::endl;
}
