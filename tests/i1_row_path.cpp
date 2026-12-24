#include "request_scope.hpp"
#include <iostream>
using namespace axial_contact;

template<class F> void rejects(F check) {
    try { check(); } catch(const std::runtime_error&) { return; }
    throw std::logic_error("invalid row accepted");
}

// P0 archived broker_boot and successful commit digests, in original order.
struct Chain {
    const char* world;
    const char* root;
    std::vector<std::pair<Request,const char*>> steps;
};
int main() {
    const Chain chains[]={
        {"idle","a47198e72d9c08e4fa5573cd5b16842d91c6973fbe5a3797e4547fd2fefb1a2c",{
            {{admin,"revoke",'R',1,0},"7c7b6e775630c7c6bd9209deb7ff765189c025e720d3b82faa78d4ae39c6ba4d"},
        }},
        {"pending","12e0e507ecd150d473ff4c9a4d74f511e9e7ee03f240be54255ab42dca7da004",{
            {{admin,"acquire",'C',1,3},"27b5f5833c947db3936370b36586617de5d3e36882d05c722d0d93ab4d034f9c"},
            {{admin,"revoke",'R',2,0},"0cd95f646675fe8af1a2038b7029ba31a16d1454a762fc7bfb22712cd128d11e"},
        }},
        {"restart","b545e29a92f2d9592f9c61408462648115b2bc21d7b400877aedc0ca843bf684",{
            {{admin,"acquire",'C',1,3},"1f922f3b842cd5780e3504b51cca3eaef966303c401cb61e62490b080a804b2a"},
            {{admin,"new",'C',2,4},"4e69852829b7a9a60aa313b3c3d16940f05973e5fe70a9f3dbc5b193e89d2f86"},
            {{admin,"ready",'C',3,5},"53787dce2dae5669a3165464ad532f680aa0ad9658ead001a62682b719abe52d"},
        }},
        {"ack","9ddecf3c547dd7a45a1550f5790904d85d82ce95ddce440192b90f9db6b50b0a",{
            {{admin,"acquire",'C',1,3},"38b20679a4e4ab564903efc02692f04b0f046e8ea7ce26c4b196e7c4308c02cd"},
            {{admin,"ready",'C',2,4},"3056f595f6c8a266c07691abdbe9f33aba207c06cd0b9734fc60aa4739b4bf05"},
        }},
    };
    int roots=0,steps=0;
    for(const auto& c:chains){
        Config cfg{c.world,1,1,100};
        V1Rows path(cfg,cfg.bytes());
        auto head=path.root();
        require(head.digest==c.root,"root mismatch");
        head=path.replay(nullptr,"root",head,head.state.bytes());
        ++roots;
        for(const auto& [request,expected]:c.steps){
            const auto row=path.next(head,request);
            require(row.digest==expected && path.keyOf(row)==request.key,"P0 drift");
            const auto state=row.state.bytes();
            const auto replay=path.replay(&head,request.key,row,state);
            require(replay.digest==row.digest && replay.state.bytes()==state &&
                    replay.event==row.event && replay.request==row.request,"replay drift");
            rejects([&]{path.replay(&head,"other",row,state);});
            rejects([&]{path.replay(&head,request.key,row,state+"!");});
            for(auto field:{&Row::event,&Row::digest}){
                auto bad=row;
                (bad.*field).append('!');
                rejects([&]{path.replay(&head,request.key,bad,state);});
            }
            auto stale=request;
            ++stale.expect;
            rejects([&]{path.next(head,stale);});
            auto bad=row;
            bad.request=request_scope::Request{cfg.world,c.root,request.key,"session",
                QByteArray(32,'a'),QByteArray(64,'b'),QByteArray(64,'c'),1,7,8}.bytes();
            rejects([&]{path.replay(&head,request.key,bad,state);});
            head=replay;
            ++steps;
        }
    }
    Config a{"idle",1,1,100}, b{"idle",1,1,105};
    rejects([&]{V1Rows bad(a,b.bytes());});
    auto foreign=a.bytes();
    foreign.replace(codec,"genesis.axial-contact.si60.v2");
    rejects([&]{V1Rows bad(a,foreign);});
    require(roots==4 && steps==8,"incomplete fixture");
    std::cout<<roots<<" roots, "<<steps<<" P0 rows, "<<steps*6+2<<" rejections OK\n";
}
