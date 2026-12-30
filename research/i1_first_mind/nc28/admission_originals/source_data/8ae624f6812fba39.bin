#pragma once
#include "link_fans.hpp"
#include <map>
#include <memory>
#include <set>

namespace crossings {
// Projection of FunctionSpec onto measured two-hit rims. A seam on one face
// says nothing about global connectivity, contact, or material continuity.
struct RimRelations {
    struct Rule { int band; double bias; bool hard; };
    std::map<int,Rule> rules;
    Json::Value spec;
    const LinkEnergy* predictor=nullptr;
    bool features=false;
    static constexpr unsigned limit=16384;

    static void fields(const Json::Value& v,std::initializer_list<const char*> keys){
        check(v.isObject() && v.size()==keys.size(),"invalid rim fields");
        for(auto key:keys) check(v.isMember(key),"missing rim field");
    }
    static std::string name(const Json::Value& v){
        check(v.isString(),"expected rim identifier");
        auto s=v.asString();
        check(!s.empty() && s.size()<=128 && s.find_first_of("\r\n\t\0",0,4)==std::string::npos,
              "invalid rim identifier");
        return s;
    }
    void load(const fs::path& path,const std::string& sha,bool trusted,const unsigned char* hash){
        auto bytes=verifiedBytes(path,sha,2*1024*1024);
        Json::CharReaderBuilder opts;
        Json::CharReaderBuilder::strictMode(&opts.settings_);
        opts["stackLimit"]=32;
        std::unique_ptr<Json::CharReader> reader(opts.newCharReader());
        std::string errors;
        auto data=reinterpret_cast<const char*>(bytes.data());
        check(reader->parse(data,data+bytes.size(),&spec,&errors),"invalid rim JSON");
        fields(spec,{"format","payload_sha256","mode","source","regions","bands","meters_per_unit"});
        std::ostringstream hex;
        for(int i=0;i<32;++i) hex<<std::hex<<std::setw(2)<<std::setfill('0')<<int(hash[i]);
        check(spec["format"]=="genesis.rim.v1" && spec["payload_sha256"]==hex.str(),"invalid rim binding");
        check(spec["mode"]=="R" || spec["mode"]=="F" || spec["mode"]=="RF","invalid rim mode");
        const auto& scale=spec["meters_per_unit"];
        check(scale.isNull() || (scale.isNumeric() && std::isfinite(scale.asDouble()) &&
              scale.asDouble()>0),"invalid rim scale");
        bool hard=spec["source"]=="user" || spec["source"]=="reference";
        check(hard==trusted && (hard || spec["source"]=="predicted"),"rim authority mismatch");
        const auto& regions=spec["regions"];
        const auto& bands=spec["bands"];
        check(regions.isObject() && regions.size()<=2*limit && bands.isArray() &&
              bands.size()<=limit,"invalid rim regions or bands");
        for(auto it=regions.begin();it!=regions.end();++it){
            name(it.key());
            fields(*it,{"part_id","layer","material_ref"});
            name((*it)["part_id"]);
            if(!(*it)["layer"].isNull()) name((*it)["layer"]);
            if(!(*it)["material_ref"].isNull()) name((*it)["material_ref"]);
        }
        std::set<std::string> used;
        int index=0;
        for(const auto& b:bands){
            fields(b,{"first","second","faces","relation","confidence"});
            auto first=name(b["first"]),second=name(b["second"]);
            check(first!=second && regions.isMember(first) && regions.isMember(second),
                  "unknown or duplicate region");
            used.insert(first);
            used.insert(second);
            const auto& relation=b["relation"];
            check(relation=="must_connect" || relation=="must_separate" || relation=="unknown",
                  "unknown rim relation");
            const auto& confidence=b["confidence"];
            check(confidence.isNumeric() && confidence.asDouble()>=0 && confidence.asDouble()<=1 &&
                  (relation=="unknown"?confidence.asDouble()==0:!hard || confidence.asDouble()==1),
                  "invalid rim confidence");
            auto& faces=b["faces"];
            check(faces.isArray() && !faces.empty() && rules.size()+faces.size()<=limit,"rim face budget");
            double bias=confidence.asDouble()*(relation=="must_connect"?1:-1);
            for(const auto& face:faces){
                check((face.type()==Json::intValue || face.type()==Json::uintValue) && face.isUInt() &&
                      face.asUInt()<3u*513*513*513 && rules.emplace(face.asInt(),Rule{index,bias,hard}).second,
                      "duplicate or invalid rim face");
            }
            ++index;
        }
        check(used.size()==regions.size(),"unbound rim region");
    }

    // Run after fan edits. These faces have exactly one possible arc.
    // Freeze the unmodified component graph before considering any suggestions.
    void apply(const PatchBuilder& g,const LinkContext& ctx,std::vector<uint8_t>& links,Json::Value& info) const {
        const auto& e=g.perimeter;
        auto parts=components(e,links,g.normals.size());
        unsigned matched=0,eligible=0,added=0,denied=0;
        auto& sites=info["rim_sites"]=Json::Value(Json::arrayValue);
        for(size_t i=0,j;i<e.size();i=j){
            j=i+1;
            while(j<e.size() && e[j].face==e[i].face) ++j;
            if(j-i!=2) continue;
            const auto& a=e[i];
            const auto& b=e[i+1];
            if(a.enter==b.enter || !blockedPair(g,a,b)) continue;
            check(links[i]==255 && links[i+1]==255,"expected conservative GLE2 rim");
            ++eligible;
            auto it=rules.find(a.face);
            if(!features && !predictor && it==rules.end()) continue;
            check(sites.size()<limit,"rim site budget");
            Json::Value s;
            s["face"]=a.face;
            s["hits"].append(a.index);
            s["hits"].append(b.index);
            bool supported=parts[a.index]==parts[b.index];
            s["supported"]=supported;
            double cost=g.cost(a,b);
            s["cost"]=cost;
            double bias=0;
            bool hard=false;
            if(features || predictor){
                auto x=a.order<b.order?ctx.input(g,a,b,2,true):ctx.input(g,b,a,2,true);
                if(features) for(float value:x) s["features"].append(value);
                if(predictor) bias=-(*predictor)(x);
            }
            if(it!=rules.end()){
                ++matched;
                const auto& rule=it->second;
                hard=rule.hard;
                // External soft confidence maps to a bounded energy bonus.
                bias=4*rule.bias;
                s["band"]=rule.band;
            }
            const bool request=hard?bias>0:bias>cost;
            bool connect=request && (hard || supported);
            if(connect){
                links[i]=1;
                links[i+1]=0;
                ++added;
            } else if(request) ++denied;
            s["bias"]=bias;
            s["connected"]=connect;
            sites.append(std::move(s));
        }
        check(matched==rules.size(),"unreachable rim face");
        info["rim_eligible"]=eligible;
        info["rim_added"]=added;
        info["rim_denied"]=denied;
        info["rim_scope"]="local_arc_only";
        if(!spec.isNull()) info["rim_spec"]=spec;
    }

    void bind(const std::vector<int>& remap,Json::Value& info) const {
        std::unordered_map<int,std::string> bindings;
        for(auto& site:info["rim_sites"]){
            // Mesh vertices are renumbered on each extraction of the same links.
            site["vertices"]=Json::arrayValue;
            for(int k=0;k<2;++k){
                int hit=site["hits"][k].asInt();
                int vertex=remap[hit];
                if(site.isMember("band")){
                    auto& band=spec["bands"][site["band"].asInt()];
                    auto region=band[k?"second":"first"].asString();
                    auto it=bindings.emplace(hit,region);
                    check(it.first->second==region && vertex>=0,"conflicting or missing rim anchor");
                }
                site["vertices"].append(vertex);
            }
        }
    }
};
} // namespace crossings
