#include "axial_inverse.hpp"
#include "axial.hpp"
#include <iostream>
#include <random>

using sandbox::AxialInverse;
using sandbox::require;
using Range=AxialInverse::Range;

static QJsonArray interval(Range x){return {x.low,x.high};}

static double measure(double load,int hz){
    sandbox::Axial bar;
    bar.peak=load*1e6;
    bar.hz=hz;
    return bar.at(2*hz).strain()*1e6;
}

static void controls(){
    AxialInverse model;
    require(model.nextLoad({150,100})==100,"tie");
    model.observe(125,-10,10);
    model.observe(317,3350,10);
    auto before=model.predictUm(280);
    bool rejected=false;
    try {model.observe(280,5000,10);}
    catch(const std::domain_error&){rejected=true;}
    auto after=model.predictUm(280);
    require(rejected && before.low==after.low && before.high==after.high,"non-atomic rejection");
    model.observe(280,1500,0);
    require(model.predictUm(280).width()<1e-6,"exact observation");
}

static QJsonArray trial(const QString& policy,const std::vector<double>& pool,
                        const std::vector<double>& readings,double error,std::mt19937& rng){
    AxialInverse model;
    auto remaining=pool;
    QJsonArray trace;
    for(int i=0;i<3;++i){
        double load=317;
        if(i && policy=="active")load=model.nextLoad(remaining);
        if(i && policy=="fixed")load=i==1?260:290;
        if(i && policy=="random")
            load=remaining.at(std::uniform_int_distribution<int>(0,remaining.size()-1)(rng));
        auto it=std::find(remaining.begin(),remaining.end(),load);
        require(it!=remaining.end(),"invalid selection");
        remaining.erase(it);
        double value=readings.at(std::find(pool.begin(),pool.end(),load)-pool.begin());
        model.observe(load,value,error);
        // Save the trace only. Evaluation loads are not supplied to the policy.
        trace.append(QJsonObject{{"load",load},{"reading",value},{"Y",interval(model.yieldMPa())},
                                 {"H",interval(model.hardeningGPa())}});
    }
    return trace;
}

int main(){
    controls();
    const std::vector<double> pool{200,225,240,250,260,275,290,305,317};
    QJsonArray rows;
    for(int seed:{1201,1211,1221}){
        std::mt19937 noise(seed),selection(seed+1);
        for(int error:{10,50}){
            for(int n=0;n<128;++n){
                std::vector<double> readings;
                for(double s:pool)
                    readings.push_back(measure(s,60)+std::uniform_real_distribution<double>(-error,error)(noise));
                QJsonObject row{{"seed",seed},{"error",error},{"repeat",n}};
                for(QString policy:{"fixed","random","active"})
                    row[policy]=trial(policy,pool,readings,error,selection);
                rows.append(row);
            }
        }
    }
    QJsonArray held;
    for(double s:{235,255,270,300,312})held.append(QJsonArray{s,measure(s,120)});
    for(auto i=0;i<rows.size();++i){
        auto row=rows[i].toObject();
        for(QString policy:{"fixed","random","active"}){
            AxialInverse model;
            QJsonArray scored;
            for(auto item:row[policy].toArray()){
                auto step=item.toObject();
                model.observe(step["load"].toDouble(),step["reading"].toDouble(),row["error"].toDouble());
                QJsonArray predictions;
                for(auto pair:held)predictions.append(interval(model.predictUm(pair.toArray()[0].toDouble())));
                step["predictions"]=predictions;
                scored.append(step);
            }
            row[policy]=scored;
        }
        rows[i]=row;
    }
    QJsonObject result{{"held",held},{"rows",rows}};
    std::cout<<QJsonDocument(result).toJson(QJsonDocument::Compact).constData()<<'\n';
}
