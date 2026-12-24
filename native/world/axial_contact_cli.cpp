#include "axial_contact.hpp"
#include <iostream>
#include <cstring>
using namespace axial_contact;
static int argint(const char*s){bool ok=false;auto x=QString::fromLatin1(s).toInt(&ok);require(ok,"invalid integer argument");return x;}
int main(int argc,char**argv){
    try{
        require(argc>=3,"usage: init|impulse|advance|revoke|observe|audit DB ...");QByteArray op=argv[1];QString path=QString::fromLocal8Bit(argv[2]);
        if(op=="init") {require(argc==7,"init DB WORLD MASS_B E2 GAP_MM");World::create(path,Config{argv[3],argint(argv[4]),argint(argv[5]),argint(argv[6])});std::cout<<"initialized\n";}
        else if(op=="audit"){require(argc==3,"audit DB");World w(path,true);std::cout<<QJsonDocument(w.audit()).toJson(QJsonDocument::Compact).constData()<<'\n';}
        else if(op=="observe"){require(argc==6,"observe DB ACTOR CURRENT SOURCE");World w(path,true);std::cout<<w.observe(argv[3],argint(argv[4]),argint(argv[5])).toHex().constData()<<'\n';}
        else if(op=="legacy-probe"){require(argc==3,"legacy-probe DB");sandbox::History incompatible(path,"rejected-legacy");throw std::runtime_error("legacy writer was not rejected");}
        else if(op=="legacy-init"){require(argc==3&&!QFileInfo::exists(path),"legacy init requires fresh path");sandbox::History h(path,"new-disjoint-old-format-control");std::cout<<h.head()<<'\n';}
        else{char type=op=="impulse"?'J':op=="advance"?'C':op=="revoke"?'R':'?';require(type!='?'&&(argc==7||argc==8),"typed action DB PRINCIPAL CURRENT ID VALUE [inject]");
            require(argc==7||QByteArray(argv[7])=="inject","unknown engineering fault");World w(path,false);auto r=w.submit(Request{argv[3],argv[5],type,argint(argv[4]),argint(argv[6])},argc==8);
            // Trusted operator acknowledgement (not passed to an actor observation channel).
            std::cout<<r.id<<" "<<r.digest.constData()<<'\n';}
        return 0;
    }catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}
}
