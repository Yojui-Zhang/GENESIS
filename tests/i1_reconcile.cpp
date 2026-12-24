#include "reconcile.hpp"
#include <iostream>

using namespace request_scope;

struct ReadFixture {
    Request permitted;
    Snapshot snapshot;
    bool offline=false;
    mutable int reads=0;
    bool permits(const Request& r) const { return r.bytes()==permitted.bytes(); }
    Snapshot lookup(const QByteArray& key) const {
        ++reads;
        if (offline) throw std::runtime_error("read unavailable");
        if (key!=permitted.key) throw std::logic_error("changed key");
        return snapshot;
    }
};

int main() {
    const Instance a{"idle",QByteArray(64,'a'),QByteArray(16,'x')};
    auto b=a;
    b.creation[0]='y';
    Request q{a.world,a.binding(),"trial","session1",QByteArray(32,'b'),
              QByteArray(64,'c'),QByteArray(64,'d'),1,7,8};
    const Inquiry pending(q);
    const auto receipt=q.bytes();
    ReadFixture view{q,{a.world,a.binding(),true,std::nullopt,std::nullopt}};
    q.key="changed"; // the caller's original buffer is no longer authoritative
    int cases=0;
    auto expect=[&](const std::optional<Instance>& pin,Finding result,int reads){
        const auto before=view.reads;
        require(pending.check(pin,view)==result,"wrong reconciliation");
        require(view.reads-before==reads,"unexpected lookup");
        ++cases;
    };
    expect(a,Finding::Unknown,1);
    view.snapshot.receipt=receipt;
    expect(a,Finding::Confirmed,1);
    expect(a,Finding::Confirmed,1);
    expect(std::nullopt,Finding::Unknown,0);
    expect(b,Finding::Denied,0);
    view.permitted.grant++;
    expect(a,Finding::Denied,0);
    view.permitted.grant--;
    view.offline=true;
    expect(a,Finding::Unknown,1);
    view.offline=false;
    view.snapshot.known=false;
    expect(a,Finding::Unknown,1);
    view.snapshot.known=true;
    view.snapshot.live=receipt;
    expect(a,Finding::Unknown,1);
    view.snapshot.live.reset();
    view.snapshot.root=b.binding();
    expect(a,Finding::Unknown,1);
    view.snapshot.root=a.binding();
    view.snapshot.receipt=receipt+"!";
    expect(a,Finding::Unknown,1);
    view.snapshot.receipt=q.bytes();
    expect(a,Finding::OtherKey,1);
    q.key="trial";
    q.round[0]='0';
    view.snapshot.receipt=q.bytes();
    expect(a,Finding::Conflict,1);
    q.root=b.binding();
    view.snapshot.receipt=q.bytes();
    expect(a,Finding::Unknown,1);
    std::cout<<cases<<" reconciliation cases OK, "<<view.reads<<" lookups"<<std::endl;
}
