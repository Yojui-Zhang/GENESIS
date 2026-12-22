#pragma once
#include "history.hpp"
#include "asset_mesh.hpp"
#include "axial_channel.hpp"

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

using layer::channel;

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
        auto request=r["request"].toObject();
        auto base=request;
        base.remove("wall");
        auto meshHash=r["mesh_sha256"].toString().toLatin1();
        require(r["manifest_sha256"]==row["manifest_sha256"] && base==row["request"].toObject() && r["mesh_sha256"]==support["mesh"]
                && r["field_sha256"]==support["field"],"candidate provenance mismatch");
        initialize(root,r,density);
    }

    // The seal comes from the child process pipe, never from the review directory.
    static Bore generated(const QString& folder,const QJsonObject& expected,const QByteArray& seal){
        require(QRegularExpression(R"(^workspace/studio/review-[0-9a-f]{32}\z)").match(folder).hasMatch(),
                "unauthorized candidate path");
        const QString root=folder+"/1/";
        for(const auto& name:QStringList{"report.json","coarse.f32","mesh.obj","gauge/mesh.obj"}){
            QFileInfo file(root+name);
            require(file.isFile() && file.canonicalFilePath()==file.absoluteFilePath(),"invalid candidate path");
        }
        auto r=QJsonDocument::fromJson(verified(root+"report.json",seal)).object();
        const QByteArray model="95e447c35157f88ab1ca59f4ff46805253a35ccc14a35e9bc8d0add18ad7b800";
        require(r["format"]=="section-diagnostic-v1" && r["status"]=="PASS" &&
                r["pin_check"].toObject()["status"]=="PASS" && r["static"].toObject()["status"]=="PASS" &&
                r["topology"].toBool() && r["meters_per_unit"].isNull() && !r["world_commit"].toBool(true) &&
                r["request"].toObject()==expected && expected["original_first"].toBool() &&
                expected["wall"].toObject()["guide"].toBool() && expected["pin"].toObject()["guide"].toBool() &&
                r["manifest_sha256"].toString().toLatin1()==model && r["gauge_radius"].toDouble()>0,
                "ineligible generated receipt");
        verified("workspace/ed/section-model/manifest.json",model);
        require(verified(root+"coarse.f32",r["field_sha256"].toString().toLatin1()).size()==24*24*24*4,
                "invalid generated field");
        Bore b;
        b.receipt=seal;
        b.scale=1;
        b.initialize(root,r,1000);
        return b;
    }

private:
    Bore()=default;
    void initialize(const QString& root,const QJsonObject& r,double density){
        request=r["request"].toObject();
        meshHash=r["mesh_sha256"].toString().toLatin1();
        gaugeHash=r["gauge_sha256"].toString().toLatin1();
        manifest=r["manifest_sha256"].toString().toLatin1();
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
