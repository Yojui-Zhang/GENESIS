#pragma once
#include "background.hpp"

namespace sandbox::elastic3 {
using namespace background;
using Block=std::array<std::array<double,24>,24>;

// Each gradient product has degree <=2 per axis. Integrate its 27 tensor
// interpolation weights over the audited fragments, without differentiating
// a single thin tet. Duffy degrees including the Jacobian are <=6,5,4.
inline Vec basis(double x){return {(1-x)*(1-2*x),4*x*(1-x),x*(2*x-1)};}
inline std::vector<Block> assemble(const solid::Volume& volume,const Grid& grid){
    constexpr double gx[]={.06943184420297371,.33000947820757187,.6699905217924281,.9305681557970262};
    constexpr double gw[]={.17392742256872692,.32607257743127307,.32607257743127307,.17392742256872692};
    std::vector<std::array<double,27>> moments(grid.pieces.size());
    for(size_t m=0;m<volume.cells.size();m++){
        auto t=volume.cells[m];
        auto& p=grid.pieces[grid.owner[m]];
        auto& integral=moments[grid.owner[m]];
        Vec a=volume.points[t[0]],b=layer::minus(volume.points[t[1]],a),
            c=layer::minus(volume.points[t[2]],a),d=layer::minus(volume.points[t[3]],a);
        double jac=.001*layer::dot(b,layer::cross(c,d));
        for(int j=0;j<3;j++)a[j]=(a[j]+1)*34.5-p.base[j];
        for(int i=0;i<4;i++)for(int j=0;j<3;j++)for(int k=0;k<3;k++){
            double r=gx[i],s=gauss[j],z=gauss[k];
            double w=jac*gw[i]*weight[j]*weight[k]*(1-r)*(1-r)*(1-s);
            Vec local=a;
            add(local,b,34.5*r);add(local,c,34.5*(1-r)*s);add(local,d,34.5*(1-r)*(1-s)*z);
            int q=0;
            auto x=basis(local[0]),y=basis(local[1]),zz=basis(local[2]);
            for(double X:x)for(double Y:y)for(double Z:zz)integral[q++]+=w*X*Y*Z;
        }
    }
    std::array<Block,27> kernels{};
    for(int q=0;q<27;q++){
        Vec x={.5*(q/9),.5*((q/3)%3),.5*(q%3)},g[8];
        for(int i=0;i<8;i++)shape(x,i,&g[i]);
        for(int i=0;i<24;i++)for(int j=0;j<24;j++){
            auto a=g[i/3],b=g[j/3];
            int r=i%3,s=j%3;
            kernels[q][i][j]=lambda*a[r]*b[s]+mu*(a[s]*b[r]+(r==s?layer::dot(a,b):0));
        }
    }
    std::vector<Block> blocks(grid.pieces.size());
    for(size_t e=0;e<blocks.size();e++)for(int q=0;q<27;q++)
        for(int i=0;i<24;i++)for(int j=0;j<24;j++)
            blocks[e][i][j]+=moments[e][q]*kernels[q][i][j];
    return blocks;
}
inline double inner(const Vector& a,const Vector& b){
    double sum=0;
    for(size_t i=0;i<a.size();i++)sum+=layer::dot(a[i],b[i]);
    return sum;
}
struct Result {
    Vector u,reaction;
    int iterations=0;
    double residual=0,energy=0,workError=0;
};
struct System {
    const Grid& grid;
    const std::vector<Block>& blocks;
    Vector apply(const Vector& x) const {
        auto u=grid.prolong(x);
        Vector f(u.size());
        for(size_t e=0;e<blocks.size();e++){
            auto& nodes=grid.pieces[e].nodes;
            double local[24];
            for(int i=0;i<24;i++)local[i]=u[nodes[i/3]][i%3];
            for(int i=0;i<24;i++){
                double sum=0;
                for(int j=0;j<24;j++)sum+=blocks[e][i][j]*local[j];
                f[nodes[i/3]][i%3]+=sum;
            }
        }
        return grid.restrictForce(f);
    }
    Result solve(const Vector& prescribed,const std::vector<bool>& fixed,int budget=2500) const {
        size_t n=grid.nodes.size();
        require(blocks.size()==grid.pieces.size() && prescribed.size()==n && fixed.size()==n,"invalid system");
        Vector diag(n),r(n),p(n),z(n);
        for(size_t e=0;e<blocks.size();e++)for(int i=0;i<24;i++){
            auto node=grid.pieces[e].nodes[i/3];
            for(auto [j,w]:grid.weights[node])diag[j][i%3]+=w*w*blocks[e][i][i];
        }
        Result out;
        out.u=prescribed;
        auto freeOnly=[&](Vector& x){
            for(size_t i=0;i<n;i++)if(fixed[i] || grid.weights[i].size()!=1)x[i]={};
        };
        r=apply(out.u);
        freeOnly(r);
        double initial=inner(r,r),prev=0;
        while(inner(r,r)>initial*1e-22){
            require(out.iterations++<budget,"iteration limit");
            for(size_t i=0;i<n;i++)for(int j=0;j<3;j++)
                z[i][j]=diag[i][j]>0?r[i][j]/diag[i][j]:0;
            double rz=inner(r,z);
            for(size_t i=0;i<n;i++)for(int j=0;j<3;j++)p[i][j]=z[i][j]+(prev?rz/prev:0)*p[i][j];
            auto q=apply(p);
            freeOnly(q);
            double den=inner(p,q);
            require(den>0 && rz>0,"nonpositive direction");
            double step=rz/den;
            for(size_t i=0;i<n;i++){add(out.u[i],p[i],-step);add(r[i],q[i],-step);}
            prev=rz;
        }
        for(size_t i=0;i<n;i++)if(fixed[i])require(out.u[i]==prescribed[i],"grip drift");
        out.reaction=apply(out.u);
        out.energy=.5*inner(out.u,out.reaction);
        r=out.reaction;
        freeOnly(r);
        out.residual=std::sqrt(inner(r,r)/(initial>0?initial:1));
        double work=0;
        for(size_t i=0;i<n;i++)if(fixed[i])work+=.5*layer::dot(out.u[i],out.reaction[i]);
        out.workError=std::abs(work-out.energy)/(out.energy>0?out.energy:1);
        require(out.residual<=1e-8 && out.energy>=0 && out.workError<=1e-6,"equilibrium failed");
        return out;
    }
};

inline double grip(const Grid& g,int node,double limit=.032){
    double y=position(g.nodes[node])[1];
    return y<=-limit?-1:y>=limit?1:0;
}
struct Pull {
    Result result;
    double force=0,balance=0;
    Vector surface;
    Pull(const solid::Volume& v,const Grid& g,const std::vector<Block>& blocks,size_t count,double limit=.032){
        Vector prescribed(g.nodes.size());
        std::vector<bool> fixed(g.nodes.size());
        for(size_t i=0;i<fixed.size();i++)if(g.weights[i].size()==1 && grip(g,i,limit)){
            prescribed[i][1]=grip(g,i,limit)*1e-6;fixed[i]=true;
        }
        for(auto& piece:g.pieces){
            double y=position(piece.base)[1];
            if(y<=.020 && y+h>=-.020)for(auto i:piece.nodes)for(auto w:g.weights[i])
                require(!fixed[w.first],"grip overlaps bore");
        }
        result=System{g,blocks}.solve(prescribed,fixed);
        Vec sum{};
        for(size_t i=0;i<fixed.size();i++)if(fixed[i]){
            add(sum,result.reaction[i],1);
            if(grip(g,i,limit)>0)force+=result.reaction[i][1];
        }
        require(force>0,"missing reaction");
        balance=std::sqrt(layer::dot(sum,sum))/force;
        require(balance<=1e-6,"unbalanced grips");
        auto full=g.prolong(result.u);
        surface.resize(count);
        std::vector<bool> seen(count);
        for(size_t k=0;k<v.cells.size();k++)for(int id:v.cells[k])if(size_t(id)<count){
            auto& piece=g.pieces[g.owner[k]];
            Vec x=v.points[id],value{};
            for(int j=0;j<3;j++)x[j]=(x[j]+1)*34.5-piece.base[j];
            for(int a=0;a<8;a++)add(value,full[piece.nodes[a]],shape(x,a));
            if(seen[id])for(int j=0;j<3;j++)require(std::abs(surface[id][j]-value[j])<1e-12,"surface split");
            seen[id]=true;surface[id]=value;
        }
        require(std::all_of(seen.begin(),seen.end(),[](bool x){return x;}),"material mapping");
    }
};
}
