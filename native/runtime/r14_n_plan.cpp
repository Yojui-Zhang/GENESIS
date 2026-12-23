// Isolated r14.1 transport converter. No files, world API, model or default plans.
#include <jsoncpp/json/json.h>
#include <algorithm>
#include <cmath>
#include <iostream>
#include <memory>
#include <set>
#include <stdexcept>
#include <string>

using J = Json::Value;
void require(bool ok, const char* why) { if (!ok) throw std::runtime_error(why); }
void keys(const J& v, std::initializer_list<std::string> wanted) {
    require(v.isObject(), "expected_object");
    auto names = v.getMemberNames();
    require(std::set<std::string>(names.begin(),names.end()) == std::set<std::string>(wanted), "wrong_keys");
}
int fixed(const J& v, int lo, int hi) {
    require((v.type()==Json::intValue || v.type()==Json::uintValue) && v.isInt(), "not_integer");
    int i=v.asInt(); require(i>=lo && i<=hi, "out_of_range"); return i;
}
J pair(const J& v,int lo,int hi) {
    require(v.isArray() && v.size()==2, "expected_xy");
    J out(Json::arrayValue); for (const auto& x:v) out.append(fixed(x,lo,hi)/1000.0);
    return out;
}
J convert(const std::string& line,int seed) {
    J out(Json::objectValue); out["id"]=J(); out["request"]=J(); out["status"]="NO_CALL";
    try {
        require(line.size()<=65536, "line_limit");
        Json::CharReaderBuilder b; Json::CharReaderBuilder::strictMode(&b.settings_);
        b["rejectDupKeys"]=true; b["failIfExtra"]=true; b["allowComments"]=false;
        b["allowSpecialFloats"]=false; b["allowTrailingCommas"]=false;
        std::unique_ptr<Json::CharReader> reader(b.newCharReader());
        J row; std::string err;
        require(reader->parse(line.data(),line.data()+line.size(),&row,&err), "invalid_json");
        require(row.isObject() && row["id"].isString() && !row["id"].asString().empty(), "invalid_id");
        out["id"]=row["id"];
        keys(row,{"id","action","plan"}); require(row["action"].isString(), "invalid_action");
        auto action=row["action"].asString(); const J& p=row["plan"];
        if(action=="clarify" || action=="unsupported") {
            require(p.isNull(),"noncreate_with_plan"); out["reason"]=action; return out;
        }
        require(action=="create","invalid_action");
        keys(p,{"center","axes","radius","gap","offset","wall","half_depth"});
        auto center=pair(p["center"],-1000,1000), axes=pair(p["axes"],1000,3000);
        int radius=fixed(p["radius"],100,3000), gap=fixed(p["gap"],0,500), off=fixed(p["offset"],0,500);
        require(gap+off<=500,"gap_plus_offset");
        int wall=fixed(p["wall"],100,2000), depth=fixed(p["half_depth"],125,1500);
        J req; req["format"]="section-request-v1"; req["seed"]=seed; req["height"]="flat";
        req["profile"]="scaled"; req["detail"]="adaptive"; req["original_first"]=true;
        req["center"]=center; req["axes"]=axes;
        auto& pin=req["pin"]; pin["guide"]=true; pin["radius"]=radius/1000.0;
        pin["gap"]=(gap+off)/1000.0;
        pin["growth"]=std::clamp((radius+gap+off)/1000.0/std::cos(std::acos(-1.0)/48)
                               - std::min(axes[0].asDouble(),axes[1].asDouble()),0.0,0.35);
        auto& w=req["wall"]; w["minimum"]=wall/1000.0; w["half_depth"]=depth/1000.0;
        w["guide"]=true; w["allowance"]=1.0; w["measure_first"]=true;
        out["request"]=req; out["status"]="REQUEST"; out["reason"]=J();
    } catch(const std::exception& e) { out["reason"]=e.what(); }
    return out;
}
int main(int argc,char** argv) {
    if(argc!=2 || (std::string(argv[1])!="17" && std::string(argv[1])!="29" && std::string(argv[1])!="43")) return 2;
    int seed=std::stoi(argv[1]); Json::StreamWriterBuilder write; write["indentation"]="";
    for(std::string line; std::getline(std::cin,line);) std::cout<<Json::writeString(write,convert(line,seed))<<"\n";
    return std::cin.bad() || !std::cout ? 1 : 0;
}
