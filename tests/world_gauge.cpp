#include "bore.hpp"
#include "pin_envelope.hpp"
#include <iostream>
using namespace sandbox;

// Check the apothem of each actual edge independently of the radius formula.
static double edgeError(const Mesh& pin,const Sweep& s,int n,double required){
    double worst=0;
    for(int i=0;i<n;++i){
        const auto& a=pin.points[i];
        const auto& b=pin.points[(i+1)%n];
        double dx=b[0]-a[0],dy=b[1]-a[1];
        double distance=((a[0]-s.axisX)*dy-(a[1]-s.axisY)*dx)/std::hypot(dx,dy);
        require(std::isfinite(distance),"invalid gauge edge");
        worst=std::max(worst,std::abs(distance-required));
    }
    return worst;
}

int main(){
    QJsonArray rows;
    bool checkedLimit=false;
    for(auto entry:samples()){
        auto row=entry.toObject();
        Bore b(row,1,1000);
        auto c=b.request["center"].toArray();
        std::array<double,2> center{c[0].toDouble(),c[1].toDouble()};
        const auto& s=b.sweep;
        for(int d:{70,115,130,185}){
            double r=d/100.+.06;
            for(int n:{48,96,192})for(bool rotated:{false,true}){
                double outer=sections::outerRadius(r,n);
                auto pin=sections::pinEnvelope(center,s.pitch,outer,n,rotated);
                auto error=edgeError(pin,s,n,r*s.pitch);
                if(!checkedLimit){
                    contact::Options low;
                    low.max_tests=1;
                    auto limited=sections::testGauge(b.body,pin,low);
                    require(!contact::passed(limited) && limited["status"]=="UNVERIFIED","budget bypass");
                    checkedLimit=true;
                }
                contact::Options options;
                auto result=sections::testGauge(b.body,pin,options);
                rows.append(QJsonObject{{"id",row["id"]},{"receipt",QString(b.receipt)},
                    {"seed",b.request["seed"]},{"radius",d},{"sides",n},{"half_step",rotated},
                    {"capacity",s.capacity},{"pitch",s.pitch},{"edge_error",error},
                    {"outer_margin",s.capacity-outer*s.pitch},
                    {"status",QString::fromStdString(result["status"].asString())},
                    {"tests",result["triangle_tests"].asInt64()*1.0},{"ms",result["elapsed_ms"].asDouble()}});
            }
        }
    }
    require(rows.size()==1296,"incomplete gauge experiment");
    std::cout<<QJsonDocument(rows).toJson().constData();
}
