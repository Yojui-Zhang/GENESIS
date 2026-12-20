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
    auto index=QJsonDocument::fromJson(verified("workspace/ed/e4b/scores.json",
        "1073fd23a995e6a6d42f397ae9941343ae90463d22a04f44b0ca299abad4bd84"))
        .object();
    auto rows=index["rows"].toArray();
    for(int i=0;i<rows.size();++i){
        auto row=rows.at(i).toObject();
        row["manifest_sha256"]=index["manifest"];
        rows[i]=row;
    }
    return rows;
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

// All distances in metres. The ideal circular envelope is conservative
// relative to the inscribed display mesh. Tangency is not a free sweep.
enum class Fit { pass, clearance, contact };
struct Sweep {
    double axisX,axisY,pitch,capacity;
    struct Result { Fit fit; double freeGap,margin; };
    Result assess(double radius,double gap) const {
        require(std::isfinite(capacity) && capacity>=0 && std::isfinite(radius) &&
                radius>0 && std::isfinite(gap) && gap>=0,"invalid sweep dimensions");
        double free=capacity-radius,extra=free-gap;
        require(std::isfinite(extra),"invalid sweep margin");
        return {free<=1e-10?Fit::contact:extra<=1e-10?Fit::clearance:Fit::pass,free,extra};
    }
};

struct Bore {
    Mesh body,pin;
    Properties physical;
    QByteArray binding,receipt,meshHash,gaugeHash,manifest;
    QJsonObject request;
    double scale, margin;
    Sweep sweep;
    Bore(QJsonObject row,double meters,double density):scale(meters){
        auto root="workspace/ed/e4b/"+row["id"].toString()+"/support/candidate/";
        auto support=row["support"].toObject();
        receipt=support["report"].toString().toLatin1();
        auto r=QJsonDocument::fromJson(verified(root+"report.json",receipt)).object();
        require(r["status"]=="PASS" && r["pin_check"].toObject()["status"]=="PASS"
                && !r["world_commit"].toBool(true),"invalid static receipt");
        request=r["request"].toObject();
        auto base=request;
        base.remove("wall");
        meshHash=r["mesh_sha256"].toString().toLatin1();
        gaugeHash=r["gauge_sha256"].toString().toLatin1();
        manifest=r["manifest_sha256"].toString().toLatin1();
        require(r["manifest_sha256"]==row["manifest_sha256"] && base==row["request"].toObject() && r["mesh_sha256"]==support["mesh"]
                && r["field_sha256"]==support["field"],"candidate provenance mismatch");
        auto load=[&](QString name,QString key){
            auto path=root+name;
            QFileInfo info(path);
            require(info.isFile() && !info.isSymLink(),"invalid mesh file");
            std::istringstream data(verified(path,r[key].toString().toLatin1()).toStdString());
            return layer::parseMesh(data);
        };
        body=load("mesh.obj","mesh_sha256");
        pin=load("gauge/mesh.obj","gauge_sha256");
        const auto& req=request;
        auto center=req["center"].toArray();
        double pitch=r["grid_pitch"].toDouble();
        double x=center[0].toDouble()*pitch,y=center[1].toDouble()*pitch;
        auto fixture=req["pin"].toObject();
        double radius=fixture["radius"].toDouble()*pitch;
        sweep={x*scale,y*scale,pitch*scale,channel(body,x,y)*scale};
        auto baseline=sweep.assess(radius*scale,fixture["gap"].toDouble()*sweep.pitch);
        margin=baseline.margin;
        require(baseline.fit==Fit::pass,"unverified axial sweep");
        physical=integrate(body,scale,density);
        // Display a short inscribed pin, not the static clearance gauge.
        for(auto& p:pin.points){
            double k=radius/(pitch*r["gauge_radius"].toDouble());
            p={x+k*(p[0]-x),y+k*(p[1]-y),p[2]*.15};
        }
        binding=receipt+"/"+QByteArray::number(scale,'g',17)+"/"+QByteArray::number(density,'g',17);
    }
};
}
