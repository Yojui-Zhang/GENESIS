#include "axial_design.hpp"
#include <iostream>
#include <random>
using namespace sandbox;

static QJsonObject verify(const Section& s){
    auto check=checkSection(s);
    double exact=std::max(0.,s.stressMPa-250)*50;
    require(std::abs(exact-check.residualUm)<=1e-6,"closed form");
    return {{"mm",s.mm},{"kg",check.massKg},{"MPa",s.stressMPa},{"um",check.residualUm},
            {"bounds_um",QJsonArray{s.residualUm.low,s.residualUm.high}}};
}
static QString status(Decision d){
    switch(d){
        case Decision::accepted:return "accepted";
        case Decision::uncertain:return "uncertain";
        case Decision::infeasible:return "infeasible";
        case Decision::unsupported:return "unsupported";
    }
    throw std::logic_error("invalid decision");
}
static QJsonObject compare(const AxialInverse& model,int i){
    auto goal=goals[i];
    auto plan=redesign(model,goal);
    auto original=squareSection(model,goal.forceKN,100);
    auto base=verify(original);
    int smallest=0;
    for(int d=120;d>=90;--d){
        double stress=goal.forceKN*1000/(d*d);
        if(stress<=317 && d*d*.0078<=goal.maxKg && model.predictUm(stress).high<=goal.limitUm)
            smallest=d;
    }
    require(smallest==(plan.candidate?plan.candidate->mm:0),"nonminimal section");
    QJsonObject row{{"goal",i},{"original",base},{"status",status(plan.status)}};
    if(plan.candidate){
        auto test=verify(*plan.candidate);
        require(test["um"].toDouble()<=goal.limitUm+1e-6 &&
                test["kg"].toDouble()<=goal.maxKg+1e-8,"functional violation");
        row["candidate"]=test;
    }
    return row;
}
int main(){
    AxialInverse prior;
    require(redesign(prior,{5000,0,200}).status==Decision::unsupported,"unsupported");
    require(redesign(prior,{3000,500,100,true}).status==Decision::uncertain,"unknown");
    bool rejected=false;
    try{redesign(prior,{NAN,1,100});}catch(const std::runtime_error&){rejected=true;}
    require(rejected,"bad force");
    QJsonArray baseline,trials;
    for(int i=0;i<4;++i)baseline.append(compare(prior,i));
    for(int seed:{1301,1311,1321}){
        std::mt19937 rng(seed);
        for(int error:{10,50})for(int repeat=0;repeat<64;++repeat){
            AxialInverse model;
            QJsonArray readings,results;
            for(int load:{317,260,290}){
                Axial unit;
                unit.peak=load*1e6;
                double y=unit.at(120).strain()*1e6+std::uniform_real_distribution<double>(-error,error)(rng);
                model.observe(load,y,error);
                readings.append(y);
            }
            require(!redesign(model,{3000,500,100,true}).candidate,"lock violation");
            for(int i=0;i<4;++i)results.append(compare(model,i));
            trials.append(QJsonObject{{"seed",seed},{"error_um",error},{"repeat",repeat},
                                     {"readings_um",readings},{"results",results}});
        }
    }
    QJsonObject report{{"protocol","828ef2d"},{"prior",baseline},{"trials",trials}};
    std::cout<<QJsonDocument(report).toJson(QJsonDocument::Compact).constData()<<'\n';
}
