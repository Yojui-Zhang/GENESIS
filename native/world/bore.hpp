#pragma once
#include "history.hpp"
#include "asset_mesh.hpp"

namespace sandbox {
inline QByteArray verified(const QString& path,const QByteArray& expected){
    QFile f(path);
    require(f.open(QIODevice::ReadOnly)&&f.size()<=16000000,"missing or oversized evidence");
    auto data=f.readAll();
    require(expected.size()==64 && hash(data)==expected,"evidence mismatch");
    return data;
}
inline QJsonArray samples(){
    return QJsonDocument::fromJson(verified("workspace/ed/e4b/scores.json",
        "1073fd23a995e6a6d42f397ae9941343ae90463d22a04f44b0ca299abad4bd84"))
        .object()["rows"].toArray();
}
struct Properties {
    double volume=0,mass=0;
    Vec center{};
    std::array<Vec,3> inertia{};
};
// Signed tetrahedra with the origin. Integrate x and x*x^T before shifting to COM.
inline Properties integrate(const Mesh& mesh,double scale,double density){
    require(scale>0 && density>0 && std::isfinite(scale*density),"unknown units or density");
    Properties p;
    double second[3][3]{};
    for(auto f:mesh.faces){
        auto a=mesh.points.at(f[0]),b=mesh.points.at(f[1]),c=mesh.points.at(f[2]);
        Vec sum;
        for(int i=0;i<3;++i){
            a[i]*=scale;b[i]*=scale;c[i]*=scale;
            sum[i]=a[i]+b[i]+c[i];
        }
        double v=layer::dot(a,layer::cross(b,c))/6;
        p.volume+=v;
        for(int i=0;i<3;++i){
            p.center[i]+=sum[i]*v/4;
            for(int j=0;j<3;++j)
                second[i][j]+=(sum[i]*sum[j]+a[i]*a[j]+b[i]*b[j]+c[i]*c[j])*v/20;
        }
    }
    require(p.volume>0 && std::isfinite(p.volume*density),"invalid volume");
    p.mass=p.volume*density;
    for(auto& x:p.center)x/=p.volume;
    double trace=0;
    for(int i=0;i<3;++i)for(int j=0;j<3;++j){
        second[i][j]-=p.volume*p.center[i]*p.center[j];
        if(i==j)trace+=second[i][j];
    }
    for(int i=0;i<3;++i)for(int j=0;j<3;++j)
        p.inertia[i][j]=density*((i==j?trace:0)-second[i][j]);
    return p;
}

// The swept volume of a circular pin translated along its axis is bounded by
// the infinite cylinder. Check every projected triangle, including collapsed edges.
inline double channel(const Mesh& body,double x,double y){
    double best=INFINITY;
    for(auto f:body.faces){
        int winding=0;
        for(int i=0;i<3;i++){
            auto a=body.points[f[i]],b=body.points[f[(i+1)%3]];
            double dx=b[0]-a[0],dy=b[1]-a[1],n=dx*dx+dy*dy;
            double u=x-a[0],v=y-a[1],side=dx*v-dy*u;
            winding+=(side>0)-(side<0);
            double t=n?std::clamp((u*dx+v*dy)/n,0.,1.):0;
            best=std::min(best,std::hypot(u-t*dx,v-t*dy));
        }
        if(std::abs(winding)==3)return 0;
    }
    return best;
}

struct Bore {
    Mesh body,pin;
    Properties physical;
    QByteArray binding;
    double scale, margin;
    Bore(QJsonObject row,double meters,double density):scale(meters){
        auto root="workspace/ed/e4b/"+row["id"].toString()+"/support/candidate/";
        auto sha=row["support"].toObject()["report"].toString().toLatin1();
        auto r=QJsonDocument::fromJson(verified(root+"report.json",sha)).object();
        require(r["status"]=="PASS" && r["pin_check"].toObject()["status"]=="PASS"
                && !r["world_commit"].toBool(true),"invalid static receipt");
        auto load=[&](QString name,QString key){
            auto path=root+name;
            verified(path,r[key].toString().toLatin1());
            return layer::loadMesh(path.toStdString());
        };
        body=load("mesh.obj","mesh_sha256");
        pin=load("gauge/mesh.obj","gauge_sha256");
        auto req=r["request"].toObject();
        auto center=req["center"].toArray();
        double pitch=r["grid_pitch"].toDouble();
        double x=center[0].toDouble()*pitch,y=center[1].toDouble()*pitch;
        auto fixture=req["pin"].toObject();
        double radius=fixture["radius"].toDouble()*pitch;
        margin=(channel(body,x,y)-radius-fixture["gap"].toDouble()*pitch)*scale;
        require(margin>1e-10,"unverified axial sweep");
        physical=integrate(body,scale,density);
        // Display a short inscribed pin, not the static clearance gauge.
        for(auto& p:pin.points){
            double k=radius/(pitch*r["gauge_radius"].toDouble());
            p={x+k*(p[0]-x),y+k*(p[1]-y),p[2]*.15};
        }
        binding=sha+"/"+QByteArray::number(scale,'g',17)+"/"+QByteArray::number(density,'g',17);
    }
};
}
