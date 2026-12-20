#include "background.hpp"
#include <iostream>
using namespace sandbox;
using namespace sandbox::background;

struct Boxes {
    solid::Volume volume;
    std::map<Vec,int> ids;
    void append(double left,double right){
        auto& points=volume.points;
        int mid=int(points.size());
        points.push_back({(left+right)/69,0,0});
        int n[8];
        for(int k=0;k<8;k++){
            Vec v{(k&1?right:left)/34.5,(k&2?1.:-1.)/69,(k&4?1.:-1.)/69};
            auto [it,fresh]=ids.emplace(v,int(points.size()));
            if(fresh)points.push_back(v);
            n[k]=it->second;
        }
        for(int d=0;d<3;d++)for(int high:{0,1}){
            int b=high<<d,x=1<<((d+1)%3),y=1<<((d+2)%3);
            if(!high)std::swap(x,y);
            volume.cells.push_back({mid,n[b],n[b+x],n[b+x+y]});
            volume.cells.push_back({mid,n[b],n[b+x+y],n[b+y]});
        }
    }
};
double product(const Vector& a,const Vector& b){
    double s=0;
    for(size_t i=0;i<a.size();i++)s+=layer::dot(a[i],b[i]);
    return s;
}
void boxes(){
    for(bool joined:{false,true}){
        Boxes b;
        b.append(-.5,joined?.5:-.1);b.append(joined?.5:.1,joined?1.5:.5);
        Grid grid(b.volume);
        Vector u(grid.nodes.size());
        auto zero=patchForce(b.volume,grid,u);
        require(product(zero,zero)==0,"zero load drift");
        auto& a=grid.pieces[0];auto& other=grid.pieces[1];
        int shared=0,coincident=0;
        for(int i:a.nodes){
            u[i][0]=grid.nodes[i][0]==35?1e-6:0;
            for(int j:other.nodes){shared+=i==j;coincident+=grid.nodes[i]==grid.nodes[j];}
        }
        require(shared==(joined?4:0) && coincident==(joined?4:8),"fragment alias");
        auto f=patchForce(b.volume,grid,u);
        double response=0;
        for(int i:other.nodes)response+=layer::dot(f[i],f[i]);
        require(joined?(response>0 && product(u,f)>0):response==0,"load isolation");
        if(!joined){
            // Naive coordinate sharing incorrectly imposes the first displacement on both.
            Vector naive=u;
            for(int i:other.nodes){
                require(u[i]==Vec{},"disconnected displacement");
                for(int j:a.nodes)if(grid.nodes[i]==grid.nodes[j])naive[i]=u[j];
            }
            auto leak=patchForce(b.volume,grid,naive);
            double work=0;
            for(int i:other.nodes)work+=layer::dot(naive[i],leak[i])*.5;
            require(work>0,"missing aliasing control");
            std::cerr<<"spurious energy (J) "<<work<<", isolated 0"<<std::endl;
        }
    }
    Boxes isolated;
    isolated.append(-.5,-.49);
    bool rejected=false;
    try{Grid unsupported(isolated.volume);}catch(const std::runtime_error&){rejected=true;}
    require(rejected,"orphan accepted");
    for(double ratio:{1.,.01,.0001,.000001,.00000001}){
        Boxes b;
        b.append(-.5,.5);b.append(.5,.5+ratio);
        Grid g(b.volume);
        QJsonArray rows;
        for(size_t i=0;i<g.nodes.size();i++){
            QJsonArray row;
            for(size_t j=0;j<g.nodes.size();j++){
                double value=0;
                for(auto [k,w]:g.weights[i])if(int(j)==k)value=w;
                row.append(value);
            }
            rows.append(row);
        }
        std::cout<<QJsonDocument(QJsonObject{{"ratio",ratio},{"P",rows}}).toJson(QJsonDocument::Compact).constData()<<std::endl;
    }
}

// Independent surface integral for u=(a yz,b xz,c xy). The exact stress is
// linear, divergence-free, and applies tractions even on the bore wall.
Vector surfaceForce(const Mesh& source,const solid::Volume& v,const Grid& grid){
    std::set<solid::Face> boundary;
    for(auto face:source.faces)boundary.insert(solid::oriented(face));
    Vector f(grid.nodes.size());
    for(size_t k=0;k<v.cells.size();k++){
        auto t=v.cells[k];
        solid::Face face{t[1],t[2],t[3]};
        if(!boundary.erase(solid::oriented(face)))continue;
        const auto& p=grid.pieces[grid.owner[k]];
        auto n=solid::normal(v.points,face);
        auto origin=position(p.base);
        for(int i=0;i<3;i++)for(int j=0;j<3;j++){
            double r=gauss[i],s=gauss[j];
            Vec x{};
            add(x,v.points[t[1]],.1*(1-r)*(1-s));
            add(x,v.points[t[2]],.1*r);
            add(x,v.points[t[3]],.1*(1-r)*s);
            Vec local=layer::minus(x,origin);
            for(auto& q:local)q/=h;
            double xy=mu*.0005*x[2],xz=mu*.003*x[1],yz=mu*.0015*x[0];
            Vec traction{xy*n[1]+xz*n[2],xy*n[0]+yz*n[2],xz*n[0]+yz*n[1]};
            for(int l=0;l<8;l++)
                add(f[p.nodes[l]],traction,.01*weight[i]*weight[j]*(1-r)*shape(local,l));
        }
    }
    require(boundary.empty(),"lost surface");
    return grid.restrictForce(f);
}
void verify(QJsonObject row){
    Bore b(row,.1,7800);
    auto v=solid::Builder().build(b.body);
    auto audit=solid::audit(v,b.body);
    for(bool extend:{false,true}){
        Grid g(v,extend);
        Vector u;
        for(auto node:g.nodes){
            auto x=position(node);
            u.push_back({.001*x[1]*x[2],-.0005*x[0]*x[2],.002*x[0]*x[1]});
        }
        auto field=g.prolong(u);
        for(size_t i=0;i<u.size();i++)for(int j=0;j<3;j++)
            require(std::abs(field[i][j]-u[i][j])<1e-16,"lost polynomial reproduction");
        auto f=patchForce(v,g,u),external=surfaceForce(b.body,v,g);
        double energy=product(u,f)*.5;
        double error=std::abs(energy/(product(u,external)*.5)-1);
        for(size_t i=0;i<f.size();i++)add(f[i],external[i],-1);
        double residual=std::sqrt(product(f,f)/product(external,external));
        Vector translation(u.size(),Vec{1e-6,-2e-6,3e-6});
        auto rigid=patchForce(v,g,translation);
        double drift=std::sqrt(product(rigid,rigid)/product(external,external));
        QJsonObject report{{"id",row["id"]},{"extended",extend},{"nodes",int(u.size())},
            {"constrained",g.constrained},{"depth",g.maxDepth},{"thin",int(audit.thin.size())},
            {"energy_J",energy},{"relative_work",error},{"relative_force",residual},{"rigid",drift}};
        std::cout<<QJsonDocument(report).toJson(QJsonDocument::Compact).constData()<<std::endl;
        require(energy>0 && error<=1e-8 && residual<=1e-8 && drift<=1e-8,"equilibrium gate");
    }
}
int main(int argc,char** argv)try{
    if(argc==1){boxes();return 0;}
    require(argc==2 && std::string(argv[1])=="--fixtures","arguments");
    int count=0,fail=0;
    for(auto row:samples())if(row.toObject()["id"].toString().endsWith("-flat-0")){
        ++count;
        try{verify(row.toObject());}
        catch(const std::exception& e){
            ++fail;
            std::cerr<<row.toObject()["id"].toString().toStdString()<<" "<<e.what()<<std::endl;
        }
    }
    require(count==3 && !fail,"incomplete evidence");
}catch(const std::exception& e){std::cerr<<e.what()<<std::endl;return 1;}
