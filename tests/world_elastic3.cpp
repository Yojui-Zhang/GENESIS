#include "elastic3.hpp"
#include <iostream>
using namespace sandbox::elastic3;
using sandbox::require;
namespace solid=sandbox::solid;

double bending(int n){
    solid::Volume v;
    std::map<Index,int> ids;
    int low=34-n/2;
    for(int i=0;i<n;i++)for(int j=0;j<n;j++)for(int k=0;k<n;k++){
        Index base{low+i,low+j,low+k};
        auto p=position(base);
        for(auto& x:p)x=10*(x+h*.5);
        int mid=int(v.points.size());
        v.points.push_back(p);
        int ix[8];
        for(int a=0;a<8;a++){
            auto q=corner(base,a);
            auto [it,fresh]=ids.emplace(q,int(v.points.size()));
            if(fresh){
                auto x=position(q);for(double& u:x)u*=10;
                v.points.push_back(x);
            }
            ix[a]=it->second;
        }
        for(int d=0;d<3;d++)for(int high:{0,1}){
            int b=high<<d,x=1<<((d+1)%3),y=1<<((d+2)%3);
            if(!high)std::swap(x,y);
            v.cells.push_back({mid,ix[b],ix[b+x],ix[b+x+y]});
            v.cells.push_back({mid,ix[b],ix[b+x+y],ix[b+y]});
        }
    }
    Grid g(v);
    auto blocks=assemble(v,g);
    System sys{g,blocks};
    Vector u(g.nodes.size());
    std::vector<bool> fixed(u.size());
    double curvature=1e-4/(n*h);
    for(size_t i=0;i<u.size();i++){
        auto q=g.nodes[i];
        for(int a:q)if(a==low || a==low+n)fixed[i]=true;
        if(!fixed[i])continue;
        double x=(q[0]-34)*h,y=(q[1]-34)*h,z=(q[2]-34)*h;
        u[i]={-curvature*x*y,curvature*.5*(x*x+.3*(y*y-z*z)),curvature*.3*y*z};
    }
    require(sys.solve(Vector(u.size()),fixed).energy==0,"zero load");
    bool reject=false;
    try{sys.solve(u,fixed,0);}catch(const std::runtime_error& e){reject=std::string(e.what())=="iteration limit";}
    require(reject,"budget");
    auto r=sys.solve(u,fixed);
    double exact=200e9*curvature*curvature*std::pow(n*h,5)/24;
    double error=std::abs(r.energy/exact-1);
    std::cout<<"bend "<<n<<" energy_error "<<error<<" iterations "<<r.iterations<<std::endl;
    return error;
}
void exportCase(const QDir& out,QString id,const solid::Volume& v,const Grid& g,const Pull& p){
    QFile file(out.filePath(id+".bin"));
    require(file.open(QIODevice::WriteOnly|QIODevice::NewOnly),"output exists");
    QDataStream s(&file);
    s<<quint32(g.nodes.size())<<quint32(g.pieces.size())<<quint32(v.cells.size());
    for(size_t i=0;i<g.nodes.size();i++){
        for(int x:g.nodes[i])s<<qint32(x);
        for(double x:p.result.u[i])s<<x;
        s<<qint32(g.weights[i].size());
        for(auto [j,w]:g.weights[i])s<<qint32(j)<<w;
    }
    for(auto& e:g.pieces)for(int x:e.nodes)s<<qint32(x);
    for(size_t i=0;i<v.cells.size();i++){
        s<<qint32(g.owner[i]);
        for(int a:v.cells[i])for(double x:v.points[a])s<<x;
    }
    s<<p.result.energy<<p.force;
    require(s.status()==QDataStream::Ok && file.flush(),"export failed");
}
void check(QJsonObject row,const QDir& out,bool fixedGrip){
    auto id=row["id"].toString();
    sandbox::Bore b(row,.1,7800);
    auto v=solid::Builder().build(b.body);
    solid::audit(v,b.body);
    auto blocks=assemble(v,Grid(v));
    if(fixedGrip){
        Grid g(v,false);
        std::vector<bool> fixed(g.nodes.size());
        constexpr double limit=12*h; // Between indices 22 and 23 on the frozen grid.
        for(size_t i=0;i<fixed.size();i++){
            fixed[i]=grip(g,i,limit)!=0;
            require(fixed[i]==(g.nodes[i][1]<=22 || g.nodes[i][1]>=47),"wrong grip span");
        }
        System sys{g,blocks};
        require(sys.solve(Vector(g.nodes.size()),fixed).energy==0,"nonzero unloaded energy");
        Pull p(v,g,blocks,b.body.points.size(),limit);
        exportCase(out,id,v,g,p);
        std::cout<<id.toStdString()<<" steps "<<p.result.iterations<<" N "<<p.force
                 <<" J "<<p.result.energy<<" residual "<<p.result.residual
                 <<" balance "<<p.balance<<" work "<<p.result.workError<<std::endl;
        return;
    }
    Vector baseline;
    double force=0;
    bool pass=true;
    for(double cut:{.1,.05,.2}){
        Grid g(v,true,cut);
        Pull p(v,g,blocks,b.body.points.size());
        if(cut==.1){
            exportCase(out,id,v,g,p);baseline=p.surface;force=p.force;
        }
        Vector delta=p.surface;
        for(size_t i=0;i<delta.size();i++)add(delta[i],baseline[i],-1);
        double change=std::sqrt(inner(delta,delta)/inner(baseline,baseline));
        double df=std::abs(p.force/force-1);
        std::cout<<id.toStdString()<<" "<<cut<<" steps "<<p.result.iterations<<" N "<<p.force
                 <<" J "<<p.result.energy<<" residual "<<p.result.residual<<" balance "<<p.balance
                 <<" work "<<p.result.workError<<" df "<<df<<" du "<<change<<std::endl;
        pass&=change<=.05 && df<=.05;
    }
    require(pass,"threshold sensitivity");
}
int main(int argc,char** argv)try{
    bool fixedGrip=argc==3 && std::string(argv[2])=="--fixed-grip";
    require(argc==2 || fixedGrip,"output folder [--fixed-grip]");
    double coarse=bending(4),medium=bending(8),fine=bending(16);
    require(fine<=.02 && fine<medium && medium<coarse,"bend convergence");
    int count=0;
    for(auto item:sandbox::samples()){
        auto row=item.toObject();
        if(!row["id"].toString().endsWith("-flat-0"))continue;
        try{check(row,QDir(argv[1]),fixedGrip);count++;}
        catch(const std::exception& e){std::cerr<<row["id"].toString().toStdString()<<" "<<e.what()<<std::endl;}
    }
    require(count==3,"incomplete trial");
}catch(const std::exception& e){std::cerr<<e.what()<<std::endl;return 1;}
