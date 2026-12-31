#include "policy.hpp"
#include <algorithm>
#include <array>
#include <cstdlib>
#include <stdexcept>

namespace gnle13 {
namespace {
constexpr int N=gnle11::CarryOwn::N,K=N*N,R=N/2,U=255,INF=10000;
constexpr int dx[]={0,1,0,-1},dy[]={-1,0,1,0};
static_assert(N==25,"own-map codec changed");
int ix(int x,int y){return x>=-R&&x<=R&&y>=-R&&y<=R?(y+R)*N+x+R:-1;}
int cell(Point a){return ix(a.x,a.y);}
int X(int i){return i%N-R;} int Y(int i){return i/N-R;}
int nb(int i,int d){return i<0?-1:ix(X(i)+dx[d],Y(i)+dy[d]);}
int face_cell(int target,int facing){return nb(target,(facing+2)%4);}
int turns(int a,int b){const int n=std::abs(a-b);return std::min(n,4-n);}

struct Map {
    const gnle7::Bytes& b;
    static constexpr std::size_t header=62;
    bool valid()const{return b.size()==header+4*K && b[0]=='G'&&b[1]=='C'&&b[2]=='A'&&b[3]=='1'&&
                                b[4]==1&&!b[5]&&!b[6]&&!b[7];}
    int wall(int i)const{return i<0?-1:int(b[header+4*i])-1;}
    bool open(int i)const{return wall(i)==0;}
    int station(int i)const{return i<0?-1:int(b[header+4*i+1]);}
    int object(int i)const{return i<0?-1:int(b[header+4*i+2]);}
};
struct Goals { std::array<short,6> at{};int n=0; };
struct Scratch { std::array<unsigned char,K> d{}; };
// Model allocations: no dynamic memory. Simultaneous logical state bound,
// including returned report, temporary view/positions/DP and scalar allowance.
static_assert(sizeof(Scratch)+sizeof(Goals)+sizeof(Decision)+sizeof(gnle8::OwnScene)+
              2*sizeof(std::array<int,4>)+224<=1024,"decision-state ceiling");
bool sequence(const Map& m,const gnle8::OwnScene& s,const gnle12::RecoveryView& v,
              const Option& o,Goals& z){
    if(!v.pending||!v.certifies_original||!v.destination[0]||!v.destination[1]||
       !s.object_seen[0]||!s.object_seen[1]||o.id<1||o.id>2||!o.target||!o.source||!o.sites)return false;
    std::array<int,2> pos{{cell(s.object[0]),cell(s.object[1])}};
    const std::array<int,2> orig{{cell(*v.destination[0]),cell(*v.destination[1])}};
    const int id=o.id-1,to=cell(*o.target);
    if(!m.open(cell(s.body))||!m.open(to)||m.station(to)||m.object(to)||orig[0]==orig[1]||
       cell(*o.source)!=pos[id])return false;
    for(int j=0;j<2;++j)if(!m.open(orig[j])||m.station(orig[j])||!m.open(pos[j])||
                         m.object(pos[j])!=j+1)return false;
    auto add=[&](int from,int dest){z.at[z.n++]=short(from);z.at[z.n++]=short(dest);};
    add(pos[id],to);pos[id]=to;
    // Native recovery: lowest-ID unsettled item whose first source is empty.
    for(int pass=0;pass<2;++pass){
        if(pos==orig)return true;
        int j=0;while(j<2&&(pos[j]==orig[j]||pos[1-j]==orig[j]))++j;
        if(j==2)return false; // occupancy cycle; do not certify a made-up buffer move
        add(pos[j],orig[j]);pos[j]=orig[j];
    }
    return pos==orig;
}
// Exact obstacle-free oriented distance; removing all walls is an optimistic
// relaxation, never proof that the actual route will fit. One paid hand action
// at each required facing; unknown faces may be open, known walls may not.
int relaxed(int p,int dir,int q,int end){
    int x=X(q)-X(p),y=Y(q)-Y(p),h=x>0?1:3,v=y>0?2:0,walk=std::abs(x)+std::abs(y);
    if(!x&&!y)return turns(dir,end);
    if(!x||!y){int d=x?h:v;return walk+turns(dir,d)+turns(d,end);}
    return walk+1+std::min(turns(dir,h)+turns(v,end),turns(dir,v)+turns(h,end));
}
int minimum(const Map& m,int body,int dir,const Goals& z){
    std::array<int,4> prev{},next{};
    for(int k=0;k<z.n;++k){
        next.fill(INF);
        for(int face=0;face<4;++face){
            const int q=face_cell(z.at[k],face);if(q<0||m.wall(q)==1)continue;
            if(!k)next[face]=relaxed(body,dir,q,face)+1;
            else for(int d=0;d<4;++d)if(prev[d]<INF){
                const int p=face_cell(z.at[k-1],d);
                next[face]=std::min(next[face],prev[d]+relaxed(p,d,q,face)+1);
            }
        }
        prev=next;
    }
    const int a=*std::min_element(prev.begin(),prev.end());return a>=INF?-1:a;
}
// Queue-free BFS on observed open cells (objects/stations do not obstruct walking).
void flood(const Map& m,int src,Scratch& w){
    w.d.fill(U);if(!m.open(src))return;w.d[src]=0;
    for(int level=0;level<U-1;++level){
        bool changed=false;
        for(int i=0;i<K;++i)if(w.d[i]==level)
            for(int d=0;d<4;++d){const int j=nb(i,d);if(m.open(j)&&w.d[j]==U){
                w.d[j]=static_cast<unsigned char>(level+1);changed=true;}}
        if(!changed)return;
    }
}
struct Face { int cell=-1,dir=-1,dis=U; };
Face nearest(const Map& m,int body,int target,Scratch& w){
    flood(m,body,w);Face a;
    for(int f=0;f<4;++f){int j=face_cell(target,f);if(j<0||w.d[j]==U)continue;
        if(w.d[j]<a.dis||(w.d[j]==a.dis&&j<a.cell))a={j,f,w.d[j]};}
    return a;
}
// Direct (B4) recomputes reachable distance *from each contender*; B3 computes
// distance *from the selected face*. Undirected graph -> equivalent, same N/E/S/W tie.
int nextdir(const Map& m,int p,const Face& a,bool direct,Scratch& w){
    if(!direct)flood(m,a.cell,w);
    for(int d=0;d<4;++d){int j=nb(p,d);if(!m.open(j))continue;
        if(direct)flood(m,j,w);
        if(int(w.d[direct?a.cell:j])==a.dis-1)return d;}
    return -1;
}
// If a previously unobserved cell MIGHT become visible, do not assume its
// actual contents. Known intervening walls alone can rule it out.
bool could_see(const Map& m,int px,int py,int qx,int qy){
    const int ax=std::abs(qx-px),ay=std::abs(qy-py),sx=(qx>px)-(qx<px),sy=(qy>py)-(qy<py);
    int x=0,y=0;
    while(x<ax||y<ay){
        int cmp=(2*x+1)*ay-(2*y+1)*ax;
        if(!cmp){if(m.wall(ix(px+sx,py))==1||m.wall(ix(px,py+sy))==1)return false;
            px+=sx;py+=sy;++x;++y;}
        else if(cmp<0){px+=sx;++x;}else{py+=sy;++y;}
        if((x<ax||y<ay)&&m.wall(ix(px,py))==1)return false;
    }
    return true;
}
bool may_expand(const Map& m,int p){
    int x=X(p),y=Y(p);
    for(int oy=-2;oy<=2;++oy)for(int ox=-2;ox<=2;++ox){
        const int tx=x+ox,ty=y+oy;
        if(m.wall(ix(tx,ty))<0&&could_see(m,x,y,tx,ty))return true;
    }
    return false;
}
// From now onward the exact greedy route may change. Every actual Forward
// decreases min distance to a target face by >=1 even as sightings expand.
// In-place rotation only permutes the same 5x5 FOV: <=2 turns/Forward and
// <=2 turns for the final hand. For later legs the preceding hand position is
// a neighbor of its known open target A, so moving through A gives a route
// to a face of B of length <=known dist(A,B); A==B is already aligned.
int robust(const Map& m,int body,int heading,const Goals& z,int k,Scratch& w,bool direct){
    Face a=nearest(m,body,z.at[k],w);if(a.cell<0)return -1;
    int cost=a.dis==0?turns(heading,a.dir)+1:3*a.dis+3;
    for(int j=k+1;j<z.n;++j){
        int p=z.at[j-1],q=z.at[j];if(p==q){++cost;continue;}
        if(direct)flood(m,q,w);else flood(m,p,w);
        int d=w.d[direct?p:q];if(d==U)return -1;
        cost+=3*d+3;
    }
    return cost;
}
int certified(const Map& m,int body,int heading,const Goals& z,Scratch& w,bool direct){
    int charged=0;
    for(int k=0;k<z.n;++k){
        for(;;){
            Face a=nearest(m,body,z.at[k],w);if(a.cell<0)return -1;
            if(!a.dis){charged+=turns(heading,a.dir)+1;heading=a.dir;break;}
            int d=nextdir(m,body,a,direct,w);if(d<0)return -1;
            charged+=turns(heading,d)+1;body=nb(body,d);heading=d;
            if(may_expand(m,body)){int bound=robust(m,body,heading,z,k,w,direct);
                return bound<0?-1:charged+bound;}
        }
    }
    return charged;
}
}
Decision decide(const Carry& c,const gnle12::RecoveryView& v,const Option& o,const gnle7::Bytes& map_wire){
    Decision out;out.remaining=c.view().remaining;out.continue_work[2]=out.remaining>=43;
    if(c.pending()||c.done()||c.view().holding||o.cut_step!=c.step())return out;
    Map m{map_wire};if(!m.valid())throw std::logic_error("settled actor-only map codec mismatch");
    auto s=c.scene();Goals z;if(!sequence(m,s,v,o,z))return out;
    const int p=cell(s.body);out.lower_bound=minimum(m,p,s.heading,z);
    Scratch w;
    out.witness_steps=certified(m,p,s.heading,z,w,false);
    const int direct=certified(m,p,s.heading,z,w,true);
    if(out.witness_steps!=direct||(direct>=0&&out.lower_bound>direct))
        throw std::logic_error("prospective route certificates contradict: stop, no tuning");
    if(out.lower_bound>out.remaining)out.status="IMPOSSIBLE";
    else if(out.witness_steps>=0&&out.witness_steps<=out.remaining){out.status="WITNESS";out.continue_work[3]=true;}
    out.continue_work[4]=direct>=0&&direct<=out.remaining;
    if(out.continue_work[3]!=out.continue_work[4])throw std::logic_error("B4 disagrees: stop before outcomes");
    return out;
}
}
