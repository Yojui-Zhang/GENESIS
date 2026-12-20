#include "bore.hpp"
#include <iostream>
using namespace sandbox;

static void reject(const QString& path,const QByteArray& binding,State root){
    try{History wrong(path,binding,root);}
    catch(const std::runtime_error& e){
        if(QByteArray(e.what())=="world binding mismatch")return;
        throw;
    }
    throw std::runtime_error("mismatched world accepted");
}

int main(){
    const auto rows=samples();
    require(rows.size()==54,"incomplete cases");
    QSet<QByteArray> receipts;
    QTemporaryDir tmp;
    require(tmp.isValid(),"temporary directory");
    State root{0,1.15,0,-1};
    QJsonArray results;
    for(int i=0;i<rows.size();++i){
        auto row=rows.at(i).toObject();
        Bore b(row,1,1000);
        receipts.insert(b.receipt);
        if(!i)verified("workspace/ed/section-model/manifest.json",b.manifest);
        auto path=tmp.filePath(QString::number(i)+".db");
        QByteArray original,stamp,head;
        {
            History w(path,b.binding,root);
            w.submit("drop",1,1,180);
            stamp=w.read(2).digest;
            for(int t=0;t<=180;++t)original+=w.observe(2,t).bytes();
            w.submit("fork",2,2,60,-.25);
            w.submit("continue",3,3,180);
            head=w.read(4).digest;
        }
        auto other=rows.at((i+1)%rows.size()).toObject()["support"].toObject()["report"].toString().toLatin1();
        reject(path,other+"/1/1000",root);
        reject(path,b.receipt+"/2/1000",root);
        reject(path,b.receipt+"/1/7800",root);
        History w(path,b.binding,root);
        require(w.submit("fork",2,2,60,-.25)==3 && w.head()==4 &&
                w.read(2).digest==stamp && w.read(4).digest==head &&
                w.read(3).parent==1 && w.read(4).parent==3 && w.read(4).branch==3,"ancestry");
        QByteArray replay,branch;
        for(int t=0;t<=180;++t){
            auto a=w.observe(2,t),c=w.observe(4,t);
            replay+=a.bytes();branch+=c.bytes();
            double time=t/60.,elapsed=std::max(0.,time-1);
            double z=1.15-.5*time*time;
            require(std::abs(a.z-z)<=1e-10 && std::abs(a.v+time)<=1e-10 && a.g==-1 &&
                    std::abs(c.z-z-.375*elapsed*elapsed)<=1e-10 &&
                    std::abs(c.v+time-.75*elapsed)<=1e-10 && c.g==(t<60?-1:-.25),"trajectory");
        }
        require(replay==original,"replay drift");
        results.append(QJsonObject{{"case",row["id"]},{"request",b.request},{"receipt",QString(b.receipt)},
            {"mesh",QString(b.meshHash)},{"gauge",QString(b.gaugeHash)},{"manifest",QString(b.manifest)},
            {"original",QString(hash(original))},{"branch",QString(hash(branch))},{"head",QString(head)}});
    }
    require(receipts.size()==54,"duplicate receipt");
    std::cout<<QJsonDocument(results).toJson().constData();
}
