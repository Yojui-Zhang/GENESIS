#pragma once
#include "bore.hpp"
#include <numeric>

namespace sandbox::section {
using Field=std::vector<double>;
using Face=std::array<int,3>;
constexpr double E=200e9, nu=.3, thickness=.001, strain=1e-4, scale=.1;
inline double cross(Vec a,Vec b){return a[0]*b[1]-a[1]*b[0];}
inline double dot(const Field& a,const Field& b){
    return std::inner_product(a.begin(),a.end(),b.begin(),0.);
}
struct Element {
    Face ids;
    double area;
    double dx[3],dy[3];
    Element(Face f,const std::vector<Vec>& x):ids(f){
        auto a=x[f[0]],b=x[f[1]],c=x[f[2]];
        area=.5*cross(layer::minus(b,a),layer::minus(c,a));
        require(area>1e-15,"folded or degenerate section");
        for(int i=0;i<3;i++){
            auto d=layer::minus(x[f[(i+1)%3]],x[f[(i+2)%3]]);
            dx[i]=d[1]/(2*area);dy[i]=-d[0]/(2*area);
        }
    }
    Vec stress(const Field& u) const {
        double xx=0,yy=0,xy=0;
        for(int i=0;i<3;i++){
            int k=2*ids[i];
            xx+=dx[i]*u[k];yy+=dy[i]*u[k+1];
            xy+=dy[i]*u[k]+dx[i]*u[k+1];
        }
        return {E*(xx+nu*yy)/(1-nu*nu),E*(yy+nu*xx)/(1-nu*nu),E*xy/(2*(1+nu))};
    }
    void apply(const Field& u,Field& result) const {
        auto s=stress(u);
        for(int i=0;i<3;i++){
            int k=2*ids[i];
            result[k]+=area*thickness*(dx[i]*s[0]+dy[i]*s[2]);
            result[k+1]+=area*thickness*(dy[i]*s[1]+dx[i]*s[2]);
        }
    }
};

struct Trial {
    int n,layers;
    double clearance=INFINITY,energy=0,residual=0,patch=0,peak=0;
    int iterations=0;
    std::vector<Vec> points;
    std::vector<Element> elements;
    Field u,vm;
    QByteArray source;
    Trial(QString id,int count):n(count),layers(n/8){
        require(n==64||n==128||n==256,"unsupported resolution");
        QJsonObject row;
        for(auto v:samples())if(v.toObject()["id"].toString()==id)row=v.toObject();
        require(!row.isEmpty(),"unknown fixture");
        Bore bore(row,scale,7800);
        source=hash("wf3b-v1/"+bore.binding+"/"+QByteArray::number(n));
        auto request=row["request"].toObject();
        auto center=request["center"].toArray();
        auto pin=request["pin"].toObject();
        auto path="workspace/ed/e4b/"+row["id"].toString()+"/support/candidate/report.json";
        auto report=QJsonDocument::fromJson(verified(path,row["support"].toObject()["report"].toString().toLatin1())).object();
        double pitch=report["grid_pitch"].toDouble();
        auto actual=report["request"].toObject();
        actual.remove("wall");
        require(request==actual && center.size()==2 && pitch>0,"section binding");
        Vec axis={center[0].toDouble()*pitch,center[1].toDouble()*pitch,0};
        std::vector<std::array<Vec,2>> segments;
        for(auto f:bore.body.faces){
            std::array<Vec,2> line{};
            int hits=0;
            for(int i=0;i<3;i++){
                auto a=layer::minus(bore.body.points[f[i]],axis);
                auto b=layer::minus(bore.body.points[f[(i+1)%3]],axis);
                if((a[2]<0)==(b[2]<0))continue;
                double t=a[2]/(a[2]-b[2]);
                line[hits++]={scale*(a[0]+t*(b[0]-a[0])),scale*(a[1]+t*(b[1]-a[1])),0};
            }
            if(hits==2)segments.push_back(line);
        }
        for(int j=0;j<n;j++){
            double angle=j*2*std::acos(-1.)/n;
            Vec d={std::cos(angle),std::sin(angle),0};
            Field radii;
            for(auto& line:segments){
                auto a=line[0],v=layer::minus(line[1],a);
                double det=cross(d,v);
                if(std::abs(det)<1e-16)continue;
                double r=cross(a,v)/det,t=cross(a,d)/det;
                if(r>0 && t>=-1e-10 && t<=1+1e-10)radii.push_back(r);
            }
            std::sort(radii.begin(),radii.end());
            radii.erase(std::unique(radii.begin(),radii.end(),[](double a,double b){return b-a<1e-11;}),radii.end());
            require(radii.size()==2,"not a radial annulus");
            for(int k=0;k<=layers;k++){
                double r=radii[0]+(radii[1]-radii[0])*k/layers;
                points.push_back({d[0]*r,d[1]*r,0});
            }
        }
        for(int j=0;j<n;j++){
            int a=j*(layers+1),b=((j+1)%n)*(layers+1);
            auto x=points[a],v=layer::minus(points[b],x);
            double t=std::clamp(-layer::dot(x,v)/layer::dot(v,v),0.,1.);
            clearance=std::min(clearance,std::hypot(x[0]+t*v[0],x[1]+t*v[1]));
            for(int k=0;k<layers;k++,a++,b++){
                elements.emplace_back(Face{a,a+1,b+1},points);
                elements.emplace_back(Face{a,b+1,b},points);
            }
        }
        clearance-=scale*pitch*(pin["radius"].toDouble()+pin["gap"].toDouble());
        solve();
    }
    // The contact proxy is the actual discrete boundary, not a bounding box.
    QByteArray proxyKey(double fraction) const {
        QByteArray data;
        QDataStream out(&data,QIODevice::WriteOnly);
        out<<source<<E<<nu<<thickness<<fraction;
        for(size_t i=0;i<points.size();i+=layers+1)
            for(int k=0;k<2;k++)out<<(points[i][k]+fraction*u[2*i+k]);
        return hash(data);
    }
    Mesh frame(double fraction,const QByteArray& proxy,double modulus,double meters,bool locked) const {
        require(proxy==proxyKey(fraction) && modulus==E && meters==scale,"stale or mismatched trial");
        require(fraction>=0 && fraction<=1 && (!locked || fraction==0),"invalid load or locked");
        Mesh mesh;
        mesh.points=points;
        for(size_t i=0;i<points.size();i++)for(int k=0;k<2;k++)
            mesh.points[i][k]+=fraction*u[2*i+k];
        for(auto& e:elements)mesh.faces.push_back(e.ids);
        return mesh;
    }
    Field apply(const Field& x,bool freeOnly=true) const {
        Field f(x.size());
        for(auto& e:elements)e.apply(x,f);
        if(freeOnly)for(size_t i=layers;i<points.size();i+=layers+1)f[2*i]=f[2*i+1]=0;
        return f;
    }
    void solve(){
        for(auto& x:points){
            u.push_back(strain*x[0]);u.push_back(-strain*nu*x[1]);
        }
        Field diag(u.size());
        for(auto& e:elements){
            auto s=e.stress(u);
            patch=std::max({patch,std::abs(s[0]-E*strain),std::abs(s[1]),std::abs(s[2])});
            for(int i=0;i<3;i++){
                double x=e.dx[i],y=e.dy[i],c=e.area*thickness*E/(1-nu*nu);
                diag[2*e.ids[i]]+=c*(x*x+(1-nu)*.5*y*y);
                diag[2*e.ids[i]+1]+=c*(y*y+(1-nu)*.5*x*x);
            }
        }
        patch/=E*strain;
        require(patch<=1e-9,"affine patch");
        // Matrix-free preconditioned CG on free DOFs, outer trace held fixed.
        auto r=apply(u);
        double initial=dot(r,r),prev=0;
        Field d(u.size()),z(u.size());
        require(initial>0,"missing free boundary residual");
        while(dot(r,r)>initial*1e-20){
            require(++iterations<=4000,"iteration budget");
            for(size_t i=0;i<u.size();i++)z[i]=r[i]/diag[i];
            double rz=dot(r,z);
            for(size_t i=0;i<u.size();i++)d[i]=z[i]+(prev?rz/prev:0)*d[i];
            auto q=apply(d);
            double denom=dot(d,q);
            require(denom>0,"singular section");
            double step=rz/denom;
            for(size_t i=0;i<u.size();i++){u[i]-=step*d[i];r[i]-=step*q[i];}
            prev=rz;
        }
        r=apply(u);
        residual=std::sqrt(dot(r,r)/initial);
        require(residual<=1e-9,"force residual");
        auto f=apply(u,false);
        double work=0,bound=0;
        for(size_t i=0;i<points.size();i++){
            if(int(i%(layers+1))==layers)work+=.5*(u[2*i]*f[2*i]+u[2*i+1]*f[2*i+1]);
            bound=std::max(bound,std::hypot(u[2*i],u[2*i+1]));
        }
        clearance-=bound;
        require(clearance>0,"pin clearance");
        for(auto& e:elements){
            auto s=e.stress(u);
            double m=std::sqrt(s[0]*s[0]+s[1]*s[1]-s[0]*s[1]+3*s[2]*s[2]);
            require(m<250e6,"outside elastic scope");
            peak=std::max(peak,m);vm.push_back(m);
            energy+=.5*thickness*e.area/E*(s[0]*s[0]+s[1]*s[1]-2*nu*s[0]*s[1]+2*(1+nu)*s[2]*s[2]);
            // Positive determinant throughout the ramp if ||grad u||_F < 1.
            double norm=0;
            for(int j=0;j<2;j++){
                double a=0,b=0;
                for(int i=0;i<3;i++){a+=u[2*e.ids[i]+j]*e.dx[i];b+=u[2*e.ids[i]+j]*e.dy[i];}
                norm+=a*a+b*b;
            }
            require(norm<1,"element inversion risk");
        }
        require(energy>0 && std::abs(work-energy)<=energy*1e-7,"reaction work");
    }
};
}
