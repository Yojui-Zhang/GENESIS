#pragma once
// I2-O01. A read-only API on an already-open, trusted native History; no alternate world store.
#include "history.hpp"
#include <algorithm>
namespace world_observer {
using sandbox::History;using sandbox::require;
enum Status { OK=1,UNKNOWN=2,SKIP=3,DENY=4 };
inline QByteArray packet(Status s,int mm=65535){QByteArray b(3,char(0));b[0]=char(s);b[1]=char(mm>>8);b[2]=char(mm);return b;}
struct Peer{QByteArray owner,body,sensor,mount,session; qint64 branch;};
struct Grant{Peer peer;QByteArray root,stamp;qint64 generation,parent;};
inline qint64 branchHead(const History& h,qint64 branch){
    for(auto n=h.head();n>0;--n)if(h.read(n).branch==branch)return n;
    return 0;
}
inline Grant issue(const History&h,const Peer&p){
    auto id=branchHead(h,p.branch);require(id>0,"unregistered branch");return {p,h.read(1).digest,h.read(id).digest,h.head(),id};
}
struct Projection{
    const History& world;Peer peer;int projections=0;
    QByteArray request(const Grant&g,int op,int at,int hostNow){
        const auto& p=g.peer;
        if(p.owner!=peer.owner||p.body!=peer.body||p.sensor!=peer.sensor||p.mount!=peer.mount||p.session!=peer.session||
           p.branch!=peer.branch||g.generation!=world.head()||g.root!=world.read(1).digest||g.parent<=0||
           g.parent!=branchHead(world,peer.branch))return packet(DENY);
        auto bound=world.read(g.parent);
        if(bound.branch!=p.branch||bound.digest!=g.stamp||(op!=0&&op!=1)||
           (at!=42&&at!=48&&at!=54)||at+1>hostNow||at>bound.state.tick)return packet(DENY);
        if(op==0)return packet(SKIP);
        ++projections;const auto state=world.observe(g.parent,at);
        const double range=std::abs(state.z);if(range>2.)return packet(UNKNOWN);
        return packet(OK,int(std::floor(1000.*range+.5)));
    }
};
} // namespace world_observer
