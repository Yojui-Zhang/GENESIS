#pragma once
// Trusted PRE-STRATEGY evaluator. Nothing in this header is included by an actor.
#include "../growth_13/carry.hpp"
#include <algorithm>
#include <array>
#include <cstdlib>
#include <cstdint>
#include <queue>
#include <string>
#include <tuple>
#include <unordered_map>
#include <vector>
namespace eval12 {
struct PathProof {int code=-1,visits=0;std::string path;}; // 1 proven, 0 impossible, -1 budget/censored
using Pair=std::array<int,2>;
inline Pair positions(const gnle::State&s) {
    Pair p{{-1,-1}}; for(int i=0;i<int(s.layout.cells.size());++i) {int id=s.layout.cells[i].object;if(id)p.at(id-1)=i;}return p;
}
inline int front(const gnle::Layout& l,int p,int d){
    constexpr int dx[]{0,1,0,-1},dy[]{-1,0,1,0};int x=p%l.n+dx[d],y=p/l.n+dy[d];
    return x<0||y<0||x>=l.n||y>=l.n||l.cells.at(y*l.n+x).wall?-1:y*l.n+x;
}
inline PathProof prove(const gnle::State& state,const Pair& goals) {
    const auto& l=state.layout;const auto cur=positions(state);const int N=l.n*l.n;
    const int start=state.pos.y*l.n+state.pos.x, dir=state.dir, budget=128-state.steps;
    if(l.n>11||N>127||state.holding||cur[0]<0||cur[1]<0||goals[0]<0||goals[1]<0)return {};
    if(cur==goals)return {1,1,""};
    if(state.terminal||budget<=0)return {0,1,""};
    // Try physical witness for direct (both predetermined orders) without passing
    // either path, route, start layout or feasibility flag to any policy.
    for(int first=0;first<2;++first){
        Pair occ=cur;std::vector<std::pair<int,int>> ops;
        bool legal=true;
        for(int i:{first,1-first}){
            if(occ[i]==goals[i])continue;
            if(occ[1-i]==goals[i]||l.cells[goals[i]].station){legal=false;break;}
            ops.push_back({3,occ[i]});ops.push_back({4,goals[i]});occ[i]=goals[i];
        }
        if(!legal)continue;
        int O=int(ops.size()),count=(O+1)*4*N;std::vector<int> dist(count,-1),prev(count,-1),act(count,-1);
        std::queue<int> q;auto code=[&](int k,int p,int d){return 4*(k*N+p)+d;};
        int root=code(0,start,dir);dist[root]=0;q.push(root);int visits=0;
        while(!q.empty()){
            int u=q.front();q.pop();++visits;int k=(u/4)/N,p=(u/4)%N,d=u%4;
            if(k==O){std::string path;for(int v=u;v!=root;v=prev[v])path.push_back(char('0'+act[v]));std::reverse(path.begin(),path.end());return {1,visits,path};}
            if(dist[u]>=budget)continue;
            auto add=[&](int v,int a){if(dist[v]<0){dist[v]=dist[u]+1;prev[v]=u;act[v]=a;q.push(v);}};
            add(code(k,p,(d+3)%4),1);add(code(k,p,(d+1)%4),2);int f=front(l,p,d);
            if(f>=0) {add(code(k,f,d),0);if(f==ops[k].second)add(code(k+1,p,d),ops[k].first);}
        }
    }
    // Exact graph, subject to a declared CPU-independent 180k discovered-state
    // limit. Retains held object's pickup site, so a same-site Drop is illegal.
    // Full wall/ordinary-site geometry, occupancy, front-operations, horizon.
    using K=std::uint32_t;
    auto code=[](int p,int d,int a,int b,int h){return K(p)|(K(d)<<7)|(K(a)<<9)|(K(b)<<16)|(K(h)<<23);};
    auto manh=[&](int p,int to){return std::abs(p%l.n-to%l.n)+std::abs(p/l.n-to/l.n);};
    auto lb=[&](int p,int a,int b,int h){return manh(h==1?p:a,goals[0])+manh(h==2?p:b,goals[1]);};
    struct Node{int n,act;K parent;};
    std::unordered_map<K,Node> table;std::priority_queue<std::tuple<int,int,K>> queue;
    K root=code(start,dir,cur[0],cur[1],0);table.emplace(root,Node{0,-1,root});queue.emplace(-lb(start,cur[0],cur[1],0),0,root);
    int visits=0;bool capped=false;
    while(!queue.empty()&&!capped){
        auto [priority,n,u]=queue.top();queue.pop();(void)priority;if(table.at(u).n!=n)continue;++visits;
        int p=u&127,d=(u>>7)&3,a=(u>>9)&127,b=(u>>16)&127,h=(u>>23)&3;
        if(!h&&a==goals[0]&&b==goals[1]){
            std::string out;for(K k=u;k!=root;){const auto& e=table.at(k);out.push_back(char('0'+e.act));k=e.parent;}std::reverse(out.begin(),out.end());return {1,visits,out};
        }
        if(n>=budget)continue;
        auto add=[&](int p1,int d1,int a1,int b1,int h1,int action){int f=n+1+lb(p1,a1,b1,h1);if(f>budget)return;
            K k=code(p1,d1,a1,b1,h1);auto i=table.find(k);if(i!=table.end()&&i->second.n<=n+1)return;
            if(i==table.end()&&table.size()>=180000){capped=true;return;}table[k]={n+1,action,u};queue.emplace(-f,n+1,k);};
        add(p,(d+3)%4,a,b,h,1);add(p,(d+1)%4,a,b,h,2);int f=front(l,p,d);if(f<0)continue;
        add(f,d,a,b,h,0);if(!h){if(f==a||f==b)add(p,d,a,b,f==a?1:2,3);}
        else if(f!=a&&f!=b&&!l.cells[f].station){if(h==1)add(p,d,f,b,0,4);else add(p,d,a,f,0,4);}
    }
    return {capped?-1:0,visits,{}};
}
}
