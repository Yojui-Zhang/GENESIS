// Opt-in native research driver. No access to old solver answers or comparison reports.
#include "weak_extension.hpp"
#include <filesystem>
#include <iostream>
#include <string>

using namespace sandbox;
using namespace sandbox::weak6;
namespace fs=std::filesystem;

struct Boxes {
    Domain d;
    std::map<std::pair<int,Vec>,int> original;
    void append(double xmin,double xmax,int ymin,int ymax,int zmin,int zmax,int material){
        for(int i=int(std::floor(xmin));i<int(std::ceil(xmax));i++)for(int j=ymin;j<ymax;j++)for(int k=zmin;k<zmax;k++){
            Vec lo{std::max(xmin,double(i)),double(j),double(k)},hi{std::min(xmax,double(i+1)),double(j+1),double(k+1)};
            int apex=int(d.v.points.size());Vec middle{};
            for(int a=0;a<3;a++)middle[a]=(lo[a]+hi[a])/69.-1;
            d.v.points.push_back(middle);int ids[8];
            for(int a=0;a<8;a++){
                Vec q{};for(int b=0;b<3;b++)q[b]=2*((a>>b&1)?hi[b]:lo[b])/69.-1;
                auto [it,added]=original.emplace(std::make_pair(material,q),int(d.v.points.size()));
                if(added)d.v.points.push_back(q);
                ids[a]=it->second;
            }
            for(int axis=0;axis<3;axis++)for(int high:{0,1}){
                int b=high<<axis,x=1<<((axis+1)%3),y=1<<((axis+2)%3);if(!high)std::swap(x,y);
                d.v.cells.push_back({apex,ids[b],ids[b+x],ids[b+x+y]});
                d.v.cells.push_back({apex,ids[b],ids[b+x+y],ids[b+y]});
                d.mat.push_back(material);d.mat.push_back(material);
            }
        }
    }
};

void sendGeometry(const QString& path,const Domain& d){
    QFile f(path);require(f.open(QIODevice::WriteOnly|QIODevice::NewOnly),"geometry destination exists");
    QDataStream s(&f);s.setByteOrder(QDataStream::BigEndian);s.writeRawData("WF6AG001",8);
    s<<quint32(d.v.points.size())<<quint32(d.v.cells.size())<<quint32(d.surfaceCount)<<quint32(d.objVertices)<<.1<<h;
    for(auto p:d.v.points)for(double x:p)s<<x;
    for(size_t i=0;i<d.v.cells.size();i++){
        for(int n:d.v.cells[i])s<<qint32(n);
        s<<qint32(d.mat[i])<<qint32(d.outer[i]);
    }
    require(s.status()==QDataStream::Ok&&f.flush(),"geometry sidecar incomplete");
}

void sendNative(const QString& path,const Grid& g,const MapInfo& m,const Sol& r){
    std::vector<std::pair<int,int>> edges;
    for(size_t a=0;a<g.pieces.size();a++)for(int b:g.pieces[a].adjacent)if(int(a)<b)edges.emplace_back(int(a),b);
    QFile f(path);require(f.open(QIODevice::WriteOnly|QIODevice::NewOnly),"result destination exists");
    QDataStream s(&f);s.setByteOrder(QDataStream::BigEndian);s.writeRawData("WF6AN001",8);
    s<<quint32(g.nodes.size())<<quint32(g.pieces.size())<<quint32(edges.size());
    for(size_t i=0;i<g.pieces.size();i++){
        s<<qint32(m.apex[i]);auto& p=g.pieces[i];for(int n:p.base)s<<qint32(n);
        for(int n:p.nodes)s<<qint32(n);
        s<<qint32(m.material[i])<<p.fraction;
    }
    for(auto e:edges)s<<qint32(e.first)<<qint32(e.second);
    for(size_t i=0;i<g.nodes.size();i++){
        for(int k:g.nodes[i])s<<qint32(k);
        s<<qint32(m.host[i])<<qint32(m.depth[i])<<qint32(int(m.gripped[i])+2*int(m.healthy[i]))<<qint32(g.weights[i].size());
        for(auto [j,w]:g.weights[i])s<<qint32(j)<<w;
        for(const Vec& v:{r.u[i],r.internal[i],r.external[i]})for(double x:v)s<<x;
    }
    require(s.status()==QDataStream::Ok&&f.flush(),"native sidecar incomplete");
}

bool historicalXConflict(const Bore& bore){
    // Intersect the positive x ray at the original bore axis with the actual z=0 section.
    const double cy=bore.sweep.axisY,cx=bore.sweep.axisX;
    std::vector<double> hits;
    for(auto face:bore.body.faces){
        Vec seg[2]{};int n=0;
        for(int k=0;k<3;k++){
            auto a=bore.body.points[face[k]],b=bore.body.points[face[(k+1)%3]];
            if((a[2]<0)==(b[2]<0))continue;
            double t=a[2]/(a[2]-b[2]);Vec p{};
            for(int c=0;c<3;c++)p[c]=.1*(a[c]+t*(b[c]-a[c]));
            seg[n++]=p;
        }
        if(n!=2)continue;
        double dy=seg[1][1]-seg[0][1];if(std::abs(dy)<1e-16)continue;
        double t=(cy-seg[0][1])/dy;
        if(t< -1e-10||t>1+1e-10)continue;
        double x=seg[0][0]+t*(seg[1][0]-seg[0][0]);if(x>cx)hits.push_back(x);
    }
    std::sort(hits.begin(),hits.end());
    hits.erase(std::unique(hits.begin(),hits.end(),[](double a,double b){return std::abs(a-b)<1e-11;}),hits.end());
    require(hits.size()==2,"unverified original annular section");
    return hits.front()>=.032;
}

void requireXClear(bool overlaps){require(!overlaps,"x grip overlaps original bore");}

struct Samples {
    double grip=0,error2=0,truth2=0;int gripCount=0;
};
Samples materialSamples(const Domain& d,const Grid& g,const Sol& s,bool known,double eps){
    Samples out;
    auto sample=[&](size_t j,Vec point,bool physicalError){
        const auto& p=g.pieces[g.owner[j]];Vec local{};
        for(int a=0;a<3;a++)local[a]=(point[a]+1)*34.5-p.base[a];
        Vec u{};for(int a=0;a<8;a++)add(u,s.u[p.nodes[a]],shape(local,a));
        double y=(point[1]+1)*34.5;
        Vec exact{};
        if(d.mat[j]==0)exact[1]=std::clamp(eps*(y-34.5)*h,-1e-6,1e-6);
        if(known&&physicalError){out.truth2+=layer::dot(exact,exact);auto e=layer::minus(u,exact);out.error2+=layer::dot(e,e);}
        if(y<=22+1e-10||y>=47-1e-10){
            double yval=d.mat[j]==0?(y<34.5?-1e-6:1e-6):0.;
            auto e=layer::minus(u,Vec{0.,yval,0.});out.grip=std::max(out.grip,norm(e));out.gripCount++;
        }
    };
    for(size_t j=0;j<d.v.cells.size();j++){
        auto t=d.v.cells[j];Vec center{};
        for(int i:t){auto x=d.v.points[i];sample(j,x,true);add(center,x,.25);}
        sample(j,center,true);
        for(int skip=0;skip<4;skip++){Vec x{};for(int k=0;k<4;k++)if(k!=skip)add(x,d.v.points[t[k]],1./3);sample(j,x,false);}
    }
    return out;
}

QJsonObject arm(const QDir& native,const QString& id,const Domain& d,Grid g,const std::vector<Block>& blocks,
                bool b,bool known,bool gap,double area){
    const auto m=project(d,g,b);double eps=2e-6/(25*h);
    if(!known){
        for(const auto& p:g.pieces){
            double y=position(p.base)[1];
            if(y<=.020&&y+h>=-.020)for(int i:p.nodes)for(auto [j,w]:g.weights[i])
                require(!m.gripped[j],"grip overlaps protected bore");
        }
    }
    auto f=traction(d,g,known,eps);
    if(known)require(inner(f,f)>0,"missing independent side load");
    auto zero=solve(g,m,blocks,Vector(g.nodes.size()),0.);double zeroMax=std::max({std::abs(zero.energy),std::abs(zero.reaction)});
    for(size_t i=0;i<zero.u.size();i++)zeroMax=std::max({zeroMax,norm(zero.u[i]),norm(zero.internal[i])});
    auto s=solve(g,m,blocks,f,1e-6);
    auto mpts=materialSamples(d,g,s,known,eps);
    require(mpts.gripCount>0,"no material clamp probes");
    double secondU=0,secondForce=0,secondEnergy=0,probe=-1;
    std::map<Index,std::set<int>> xyz;
    for(size_t i=0;i<g.nodes.size();i++){
        xyz[g.nodes[i]].insert(m.nodeMat[i]);
        if(m.nodeMat[i]!=0){
            secondU=std::max(secondU,norm(s.u[i]));secondForce=std::max(secondForce,norm(s.internal[i]));
            secondEnergy+=.5*layer::dot(s.u[i],s.internal[i]);
        }
        if(known&&m.nodeMat[i]==0&&g.nodes[i]==Index{35,34,34}){
            double w=0;for(auto [j,c]:g.weights[i]){double x=g.nodes[j][0]-34;w+=c*x*x;}
            probe=std::abs(w-1.);
        }
    }
    int duplicates=0;for(auto& x:xyz)if(x.second.size()>1)duplicates++;
    if(gap)require(duplicates>0,"no actual co-located disconnected nodes");
    QJsonObject row{{"status","ok"},{"changed",m.changed},{"protected_weak",m.protectedWeak},{"max_depth",m.maxDepth},
        {"full_free_dofs",m.fullFree},{"master_free_dofs",m.masterFree},{"iterations",s.steps},
        {"residual",s.residual},{"direct_free_residual",s.direct},{"energy",s.energy},{"reaction",s.reaction},
        {"balance",s.balance},{"work_error",s.workError},{"zero_max",zeroMax},{"grip_probe_max",mpts.grip},
        {"grip_probes",mpts.gripCount},{"probe_delta",probe<0?QJsonValue(QJsonValue::Null):QJsonValue(probe)},
        {"second_max_u",secondU},{"second_max_force",secondForce},{"second_energy",secondEnergy},
        {"coincident_disjoint_nodes",duplicates}};
    if(known){
        double F=(lambda+2*mu)*eps*area,E=F*1e-6;
        require(mpts.truth2>0,"analytical field has no nonzero sample");
        row["relative_energy"]=std::abs(s.energy/E-1);row["relative_reaction"]=std::abs(s.reaction/F-1);
        row["material_rel_l2"]=std::sqrt(mpts.error2/mpts.truth2);
    }
    sendNative(native.filePath(id+(b?".B.bin":".A.bin")),g,m,s);
    return row;
}

QJsonObject measure(const QDir& geom,const QDir& native,const QString& id,Domain& d,bool known,bool gap,bool orphan,
                    double area,bool xReject=false){
    sendGeometry(geom.filePath(id+".bin"),d);
    Grid original(separated(d),false);
    QJsonObject result{{"x_overlap_rejected",known?QJsonValue(QJsonValue::Null):QJsonValue(xReject)}};
    if(orphan){
        result["A"]=QJsonObject{{"status","not_requested"}};
        try{project(d,original,true);result["B"]=QJsonObject{{"status","unexpected_accept"}};}
        catch(const std::exception& e){result["B"]=QJsonObject{{"status","rejected"},{"reason",e.what()}};}
        return result;
    }
    // K uses original ordered coordinates, independently of which arm's map will be used.
    auto blocks=elastic3::assemble(d.v,original);
    for(bool b:{false,true}){
        try{result[b?"B":"A"]=arm(native,id,d,original,blocks,b,known,gap,area);}
        catch(const std::exception& e){result[b?"B":"A"]=QJsonObject{{"status","rejected"},{"reason",e.what()}};}
    }
    return result;
}

void manufactured(const QDir& geom,const QDir& res,QJsonObject& all,bool engineering){
    for(auto key:{"active","inactive","gap","orphan"}){
        const std::string id=key;bool gap=id=="gap",orphan=id=="orphan",inactive=id=="inactive";
        const double q=engineering?(inactive?3./16:3./64):(inactive?1./8:1./16);
        Boxes boxes;double xmin=engineering?31.:32.;
        int y0=engineering?21:20,y1=engineering?48:49,z0=engineering?32:33,z1=35;
        if(orphan){double left=engineering?39.375:38.25;
            boxes.append(left,left+q,engineering?31:32,34,z0,z1,0);}
        else{
            boxes.append(xmin,34.+q,y0,y1,z0,z1,0);
            if(gap)boxes.append(34.+q+(engineering?5./32:1./8),engineering?38.:37.,y0,y1,z0,z1,1);
        }
        certify(boxes.d);
        all[key]=measure(geom,res,key,boxes.d,true,gap,orphan,(34.+q-xmin)*(z1-z0)*h*h);
    }
}

template<class F> bool refusal(F operation){try{operation();return false;}catch(const std::exception&){return true;}}
QJsonObject selftests(){
    Boxes b;b.append(31,32.035,25,27,32,34,0);certify(b.d);
    auto inverted=b.d;std::swap(inverted.v.cells[0][1],inverted.v.cells[0][2]);
    bool flipped=refusal([&](){certify(inverted);});
    auto dup=b.d;dup.v.cells.push_back(dup.v.cells[0]);dup.mat.push_back(0);
    bool nonmanifold=refusal([&](){certify(dup);});
    Grid g(separated(b.d),false);auto m=project(b.d,g,true);
    Vector x(g.nodes.size()),force(g.nodes.size());
    for(size_t i=0;i<x.size();i++){x[i]={double(i%7),double(i%5),-1};force[i]={double(i%3),-2,1};}
    bool virtualWork=inner(g.prolong(x),force)==inner(x,g.restrictForce(force));
    auto missing=g;missing.weights[0].clear();bool noParent=refusal([&](){validate(missing,m);});
    MapInfo illegal=m;
    for(size_t i=0;i<g.nodes.size();i++)if(m.host[i]>=0){illegal.gripped[g.weights[i][0].first]=true;break;}
    bool forbidden=refusal([&](){validate(g,illegal);});
    Boxes separatedBoxes;separatedBoxes.append(30,31,27,28,34,35,0);separatedBoxes.append(31,32,27,28,34,35,1);
    // Deliberately share original interface vertex IDs across materials. Same physical face
    // and coordinate alone must not merge two material traces in this non-contact diagnostic.
    auto& dv=separatedBoxes.d;
    std::map<Vec,int> seen;
    for(size_t pi=0;pi<dv.v.cells.size();pi++)for(int a=1;a<4;a++){
        int idx=dv.v.cells[pi][a];auto [it,first]=seen.emplace(dv.v.points[idx],idx);
        if(!first)dv.v.cells[pi][a]=it->second;
    }
    certify(dv);Grid split(separated(dv),false);auto meta=project(dv,split,true);
    bool gap=split.pieces.size()==2&&split.nodes.size()==16&&split.pieces[0].adjacent.empty();
    Boxes sameMaterialCrack;sameMaterialCrack.append(30,31,27,28,34,35,0);
    sameMaterialCrack.original.clear(); // Coincident coordinates, genuinely separate original vertices.
    sameMaterialCrack.append(31,32,27,28,34,35,0);certify(sameMaterialCrack.d);
    Grid crackGrid(separated(sameMaterialCrack.d),false);
    bool unchangedCrack=crackGrid.pieces.size()==2&&crackGrid.nodes.size()==16&&crackGrid.pieces[0].adjacent.empty();
    Boxes joined;joined.append(30,32,27,28,34,35,0);certify(joined.d);
    Grid joinedGrid(separated(joined.d),false);
    bool realJoin=joinedGrid.pieces.size()==2&&joinedGrid.nodes.size()==12&&joinedGrid.pieces[0].adjacent.count(1);
    bool xReject=refusal([&](){requireXClear(true);});
    require(flipped&&nonmanifold&&noParent&&forbidden&&virtualWork&&gap&&unchangedCrack&&realJoin&&xReject,"engineering negative test failed");
    return {{"flipped_rejected",flipped},{"nonmanifold_rejected",nonmanifold},{"missing_parent_rejected",noParent},
        {"grip_donor_rejected",forbidden},{"virtual_work",virtualWork},{"different_material_separate",gap},
        {"x_conflict_rejected",xReject},{"same_material_crack_separate",unchangedCrack},{"true_face_join",realJoin}};
}

int main(int argc,char** argv)try{
    std::string mode=argc>=2?argv[1]:"";
    if(mode=="--selftest"&&argc==2){std::cout<<QJsonDocument(selftests()).toJson(QJsonDocument::Compact).constData()<<"\n";return 0;}
    require(argc==3&&(mode=="--formal"||mode=="--manufactured"||mode=="--engineering"),"invalid native research mode");
    fs::path out=argv[2];require(fs::create_directory(out),"new private directory required");
    require(fs::create_directory(out/"geometry")&&fs::create_directory(out/"native"),"new result directories required");
    QDir geom(QString::fromStdString((out/"geometry").string())),native(QString::fromStdString((out/"native").string()));
    QJsonObject all;manufactured(geom,native,all,mode=="--engineering");
    if(mode=="--formal"){
        QJsonArray rows;QString indexError;
        try{rows=sandbox::samples();}catch(const std::exception& e){indexError=e.what();}
        for(QString id:{"17-flat-0","29-flat-0","43-flat-0"}){
            try{
                require(indexError.isEmpty(),"unavailable frozen source index");
                QJsonObject record;for(auto v:rows)if(v.toObject()["id"].toString()==id){require(record.isEmpty(),"duplicate legacy id");record=v.toObject();}
                require(!record.isEmpty(),"missing original asset");
                Bore bore(record,.1,7800);Domain d;d.v=solid::Builder().build(bore.body);solid::audit(d.v,bore.body);
                d.mat.assign(d.v.cells.size(),0);d.objVertices=int(bore.body.points.size());
                std::map<Face,int> faces;for(size_t i=0;i<bore.body.faces.size();i++)
                    require(faces.emplace(solid::oriented(bore.body.faces[i]),int(i)).second,"duplicate asset face");
                certify(d,&faces);const bool overlap=historicalXConflict(bore);
                // A missing section may not count as the intended X-overlap rejection.
                const bool xReject=refusal([&](){requireXClear(overlap);});
                require(overlap&&xReject,"historical X rejection not established");
                all[id]=measure(geom,native,id,d,false,false,false,0.,xReject);
            }catch(const std::exception& e){
                all[id]=QJsonObject{{"status","unavailable"},{"reason",e.what()}};
            }
        }
    }
    QJsonObject doc{{"schema","wf3b.6a.native.v1"},{"mode",QString::fromStdString(mode.substr(2))},{"cases",all}};
    QFile f(native.filePath("summary.json"));require(f.open(QIODevice::WriteOnly|QIODevice::NewOnly),"existing summary");
    auto bytes=QJsonDocument(doc).toJson(QJsonDocument::Compact)+"\n";require(f.write(bytes)==bytes.size()&&f.flush(),"summary incomplete");
    std::cout<<"native record complete; see separate scientific gates\n";return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
