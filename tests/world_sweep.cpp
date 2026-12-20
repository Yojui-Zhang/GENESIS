#include "bore.hpp"
#include <boost/geometry.hpp>
#include <iostream>
using namespace sandbox;
namespace bg=boost::geometry;

static double reference(const Mesh& mesh,double x,double y){
    using Point=bg::model::d2::point_xy<double>;
    double best=INFINITY;
    for(auto face:mesh.faces){
        bg::model::polygon<Point> tri;
        for(int i:face)tri.outer().emplace_back(mesh.points[i][0],mesh.points[i][1]);
        bg::correct(tri);
        best=std::min(best,bg::distance(Point(x,y),tri));
    }
    return best;
}

static void controls(){
    Mesh m;
    m.points={{0,0,0},{1,0,0},{0,1,0},{0,0,1}};
    m.faces={{0,1,2}};
    require(channel(m,.2,.2)==0 && reference(m,.2,.2)==0,"inside");
    m.faces={{0,1,3}};
    require(channel(m,.5,1)==1 && reference(m,.5,1)==1,"collapsed");
    Sweep s{0,0,1,1};
    require(s.assess(1,0).fit==Fit::contact && s.assess(.5,.5).fit==Fit::clearance &&
            s.assess(.5,.49).fit==Fit::pass,"tangent");
    for(double invalid:std::array<double,3>{-1,NAN,INFINITY}){
        for(bool radius:{true,false}){
            try{s.assess(radius?invalid:1,radius?0:invalid);}
            catch(const std::runtime_error&){continue;}
            throw std::logic_error("invalid value accepted");
        }
    }
}

int main(){
    controls();
    auto rows=samples();
    require(rows.size()==54,"missing cases");
    QJsonArray output;
    int passes[3][231]{};
    double worst=0;
    for(auto value:rows){
        auto row=value.toObject();
        Bore b(row,1,1000);
        const auto& s=b.sweep;
        auto req=b.request["center"].toArray();
        double ref=reference(b.body,req[0].toDouble()*s.pitch,req[1].toDouble()*s.pitch);
        require(std::abs(ref-s.capacity)<=1e-10,"distance disagreement");
        worst=std::max(worst,std::abs(ref-s.capacity));
        auto pin=b.request["pin"].toObject();
        require(pin["radius"].toDouble()==.7 && pin["gap"].toDouble()==.06 &&
                s.assess(.7*s.pitch,.06*s.pitch).fit==Fit::pass,"baseline lost");
        QJsonArray series;
        bool previous[231];
        std::fill_n(previous,231,true);
        int j=0;
        for(int g:{0,6,25}){
            QString codes;
            bool last=true;
            for(int i=0;i<=230;++i){
                double r=(70+i)/100.*s.pitch,gap=g/100.*s.pitch;
                auto fit=s.assess(r,gap).fit;
                Fit expected=ref<=r+1e-10?Fit::contact:ref<=r+gap+1e-10?Fit::clearance:Fit::pass;
                require(fit==expected,"classification disagreement");
                bool ok=fit==Fit::pass;
                require(!ok || (last && previous[i]),"nonmonotonic sweep");
                last=previous[i]=ok;
                passes[j][i]+=ok;
                codes+=ok?'P':fit==Fit::contact?'X':'G';
            }
            series.append(codes);
            ++j;
        }
        output.append(QJsonObject{{"id",row["id"]},{"receipt",QString(b.receipt)},{"pitch_m",s.pitch},
            {"capacity_m",s.capacity},{"reference_m",ref},{"codes",series}});
    }
    int mixed=0;
    for(auto& group:passes)for(int n:group)mixed+=n>0 && n<54;
    QJsonObject report{{"protocol","8c94037"},{"rows",output},{"mixed",mixed},{"max_error_m",worst},
        {"radius_hundredths",QJsonArray{70,300}},{"gap_hundredths",QJsonArray{0,6,25}}};
    std::cout<<QJsonDocument(report).toJson().constData();
}
