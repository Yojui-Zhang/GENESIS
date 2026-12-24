#include "request_scope.hpp"
#include <iostream>

using namespace request_scope;

template<class F>
static void rejected(F fn) {
    try { fn(); } catch (const std::runtime_error&) { return; }
    throw std::logic_error("malformed input accepted");
}

int main() {
    const Request a{"world-A",QByteArray(64,'a'),"trial","session1",QByteArray(32,'b'),
                    QByteArray(64,'c'),QByteArray(64,'d'),1,7,8};
    auto raw=a.bytes();
    require(Request::from(raw).bytes()==raw,"scope roundtrip");
    const axial_contact::Request old{axial_contact::actor,"trial",'J',1,1};
    axial_contact::Request::from(old.bytes()).validate();
    auto lf=old;
    lf.key.append('\n');
    axial_contact::Request::from(lf.bytes()).validate();
    rejected([&]{ Request::from(old.bytes()); });
    rejected([&]{ Request::from(lf.bytes()); });
    rejected([&]{ axial_contact::Request::from(raw); });
    auto mutated=raw;
    mutated.replace("scope.v2","scope.v3");
    rejected([&]{ Request::from(mutated); });
    rejected([&]{ Request::from(raw+"!"); });
    rejected([&]{ Request::from(raw+"\n"); });
    rejected([&]{ Request::from(raw.left(raw.size()-1)+"08"); });
    for (int n=0;n<raw.size();++n) rejected([&]{ Request::from(raw.left(n)); });
    for (auto key : {QByteArray("trial\n"),QByteArray("tr\0ial",6),QByteArray("root"),
                     QByteArray(65,'k'),QByteArray(),QByteArray("tr|ial")}) {
        auto bad=a;
        bad.key=key;
        rejected([&]{ bad.bytes(); });
        auto forged=raw;
        forged.replace("|trial|",QByteArray("|")+key+"|");
        rejected([&]{ Request::from(forged); });
    }
    auto largest=a;
    largest.world=largest.session=largest.key=QByteArray(64,'x');
    largest.source=255; largest.head=256; largest.grant=2147483647;
    require(Request::from(largest.bytes()).bytes()==largest.bytes(),"max fields");
    std::cout<<"codec checks OK, truncated prefixes "<<raw.size()<<std::endl;

    Snapshot s{a.world,a.root,true,std::nullopt,raw};
    int checks=0;
    auto expect=[&](const Request& q,Verdict v){
        require(compare(s,q.bytes())==v,"wrong verdict");
        ++checks;
    };
    auto other=a, foreign=a, retry=a, restart=a, grant=a, round=a, moved=a;
    other.world="world-B"; foreign.root[0]='f'; retry.key="new";
    restart.session="session2"; ++grant.grant; round.round[0]='0';
    moved.sourceDigest[0]='e';
    expect(a,Verdict::ReviewOnly);
    for(auto q:{other,foreign,retry,restart,grant,round,moved}) expect(q,Verdict::Deny);
    s.live.reset();
    expect(a,Verdict::Deny);
    s.known=false;
    expect(a,Verdict::Unknown);
    s.known=true;
    s.receipt=raw;
    expect(a,Verdict::ReceiptOnly);
    expect(other,Verdict::Deny);
    expect(foreign,Verdict::Deny);
    expect(retry,Verdict::Spent);
    for(auto q:{restart,grant,round,moved}){
        s.live=q.bytes();
        expect(q,Verdict::Conflict);
        q.key="new";
        s.live=q.bytes();
        expect(q,Verdict::Spent);
    }
    s.receipt=foreign.bytes();
    expect(a,Verdict::Deny);
    s.receipt=old.bytes();
    rejected([&]{compare(s,raw);});
    std::cout<<checks<<" verdicts OK, malformed receipt rejected"<<std::endl;
}
