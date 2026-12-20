#include "solid.hpp"
#include <iostream>
using namespace sandbox;
using namespace sandbox::solid;

template<class F> void rejects(F fn){
    try{fn();}catch(const std::runtime_error&){return;}
    throw std::runtime_error("unexpected acceptance");
}
int main(int argc,char** argv){
    require(argc==2,"new evidence folder required");
    QDir out(argv[1]);
    auto cases=samples();
    require(cases.size()==54,"incomplete manifest");
    int failed=0;
    for(auto item:cases){
        auto row=item.toObject();
        auto id=row["id"].toString();
        QJsonObject report{{"id",id}};
        try{
            Bore b(row,.1,7800);
            auto v=Builder().build(b.body);
            auto a=audit(v,b.body);
            double volume=a.volume*.001;
            double error=std::abs(volume/b.physical.volume-1);
            require(error<=1e-9 && std::abs(volume*7800/b.physical.mass-1)<=1e-9,"mass drift");
            for(int i=0;i<3;i++)require(std::abs(a.center[i]*.1-b.physical.center[i])<=1e-9,"center drift");
            auto req=row["request"].toObject();
            auto center=req["center"].toArray();
            auto pin=req["pin"].toObject();
            double pitch=2./23;
            double margin=.1*(channel(a.skin,pitch*center[0].toDouble(),pitch*center[1].toDouble())-
                               pitch*(pin["gap"].toDouble()+pin["radius"].toDouble()));
            require(margin>0 && std::abs(margin-b.margin)<=1e-10,"channel drift");
            if(id.endsWith("-flat-0")){
                std::swap(v.cells[0][0],v.cells[0][1]);
                rejects([&]{audit(v,b.body);});
                std::swap(v.cells[0][0],v.cells[0][1]);
                auto last=v.cells.back();
                v.cells.pop_back();
                rejects([&]{audit(v,b.body);});
                v.cells.push_back(last);
                double x=v.points[0][0];
                v.points[0][0]+=1e-8;
                rejects([&]{audit(v,b.body);});
                v.points[0][0]=x;
                QFile file(out.filePath(id+".bin"));
                require(file.open(QIODevice::WriteOnly|QIODevice::NewOnly),"evidence exists");
                QDataStream stream(&file);
                stream<<quint32(v.points.size())<<quint32(v.cells.size());
                for(auto& p:v.points)for(double q:p)stream<<q;
                for(auto& t:v.cells)for(int i:t)stream<<qint32(i);
                require(stream.status()==QDataStream::Ok && file.flush(),"export failed");
            }
            report["cells"]=int(v.cells.size());report["thin"]=int(a.thin.size());
            report["thin_boundary"]=int(a.thinBoundary);report["qmin"]=a.minQuality;
            report["margin_m"]=margin;report["volume_error"]=error;report["geometry"]="PASS";
        }catch(const std::exception& e){
            report["geometry"]="REJECT";report["reason"]=e.what();++failed;
        }
        std::cout<<QJsonDocument(report).toJson(QJsonDocument::Compact).constData()<<std::endl;
    }
    return failed?1:0;
}
