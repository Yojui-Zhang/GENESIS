// Emit only observable SI quantities. Material and acceleration stay in the fixture.
#include "axial.hpp"
#include <iostream>
using namespace sandbox;

int main(){
    auto mesh=Axial::surface(0);
    QJsonArray points,faces;
    for(auto p:mesh.points)points.append(QJsonArray{p[0],p[1],p[2]});
    for(auto f:mesh.faces)faces.append(QJsonArray{f[0],f[1],f[2]});
    auto emitRecord=[](QString event,QString entity,int hz,QJsonObject asset,QJsonArray rows){
        QJsonObject record{{"event",event},{"entity",entity},{"hz",hz},
                           {"asset",asset},{"observations",rows}};
        std::cout<<QJsonDocument(record).toJson(QJsonDocument::Compact).constData()<<'\n';
    };
    for(int load:{317,125,280}){
        Axial bar;
        bar.peak=load*1e6;
        bar.hz=load==280?120:60;
        QJsonArray rows;
        for(int tick=0;tick<=2*bar.hz;++tick){
            bar=bar.at(tick);
            rows.append(QJsonArray{tick,bar.stress,1+bar.strain()});
        }
        emitRecord(QString("pull-%1").arg(load),"bar",bar.hz,{{"points",points},{"faces",faces}},rows);
    }
    State point{0,2,1.25,-9.81};
    QJsonArray rows;
    for(int tick:{0,15,30,60})rows.append(QJsonArray{tick,point.at(tick).z});
    emitRecord("flight","point",60,{{"axis","z"}},rows);
}
