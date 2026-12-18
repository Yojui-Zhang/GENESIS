#include "wardrobe.hpp"
#include <set>

namespace outfit {
namespace {
bool garment(const JsonV& model,const string& kind){
    return lookup(model["categories"],kind)>=0;
}
int layerOrder(const string& kind){
    if(kind=="boots")return 0;
    if(kind=="skirt" || kind=="pants")return 1;
    if(kind=="dress" || kind=="jumpsuit")return 2;
    if(kind=="upper_garment")return 3;
    if(kind=="scarf" || kind=="necklace" || kind=="belt")return 4;
    return 5;
}
void merge(Pieces& parts,Pieces add){
    for(auto& p:add)parts.push_back(std::move(p));
}
JsonV orderPlan(JsonV plan,const JsonV& rig,const JsonV& model){
    check(plan.isArray() && plan.size()<=24,"invalid plan item count");
    std::set<string> ids;
    std::vector<JsonV> sorted;
    for(auto& rec:plan){
        JsonV item=validateItem(rec,rig,model);
        check(ids.insert(identifier(item["id"])).second,"duplicate item ID");
        sorted.push_back(std::move(item));
    }
    std::stable_sort(sorted.begin(),sorted.end(),[](const JsonV& a,const JsonV& b){
        return layerOrder(a["kind"].asString())<layerOrder(b["kind"].asString());
    });
    JsonV out(Json::arrayValue);
    for(auto& item:sorted)out.append(item);
    return out;
}

JsonV imagePlan(Models& models,const Create& req,FieldResult& field,JsonV& trace,const fs::path& dir,const JsonV& rig){
    Design design=readDesign(req.design,models.side(),trace);
    writeViews(dir/"observation.png",design.views,models.side());
    trace["observation_sha256"]=fileDigest(dir/"observation.png");
    field=models.garment(design.views);
    trace["prediction"]=field.inferred;
    JsonV plan(Json::arrayValue),clothing;
    for(auto piece:design.pieces){
        string kind=identifier(piece["kind"]);
        bool main=piece.get("garment",false).asBool();
        check(garment(models.manifest(),kind)==main,"palette must mark the garment and separate accessory colors");
        auto bounds=piece.removeMember("bounds");piece.removeMember("pixels");
        piece.removeMember("garment");
        if(main){
            check(clothing.isNull(),"one primary garment per design");
            clothing=piece;
        }else{
            string socket=kind=="boots"?"left_boot":kind;
            const auto& s=rig["sockets"][socket];
            check(s.isObject(),"unknown design socket");
            if(bounds.isMember("0") && !piece.isMember("scale") && s.isMember("span") &&
               kind!="boots" && kind!="belt" && kind!="scarf"){
                const auto& b=bounds["0"];
                double ratio=1.92*(b[2].asDouble()-b[0].asDouble())/bounded(s["span"],.01,1.92);
                double scale=std::clamp(ratio,1.,1.22);
                if(kind=="brooch" || kind=="bag")scale=std::clamp(ratio,.75,1.32);
                piece["scale"]=scale;
                auto& fit=trace["placement"][piece.get("id",kind).asString()];
                fit["span_ratio"]=ratio;fit["applied_scale"]=scale;
                fit["policy"]="measured-front-width-limited-by-socket";
                if(kind=="brooch" && !piece.isMember("offset_mm")){
                    // A pin is spatially local. Infer its chest position in
                    // the registered camera, not the back face of the cloth.
                    double x=(b[0].asDouble()+b[2].asDouble()-1.)*.96;
                    double z=.86+(1.-b[1].asDouble()-b[3].asDouble())*.96;
                    Vec pos=layer::vector(s["origin"]);
                    check(std::abs(x)<=.145 && z>=1.11 && z<=1.41,"pin not on front torso");
                    for(double v:{x-pos[0],0.,z-pos[2]})piece["offset_mm"].append(v*1000);
                }
            }
            plan.append(piece);
        }
    }
    if(clothing.isNull()){
        check(field.inferred["confidence"].asDouble()>=.4,"ambiguous garment class, supply explicit palette");
        clothing["kind"]=field.inferred["kind"];
        clothing["color"]=design.color;
    }
    if(!clothing.isMember("styles"))clothing["styles"]=field.inferred["styles"];
    trace["label_source"]=design.pieces.empty()?"image-classifier":"design-with-legend";
    plan.append(clothing);
    return plan;
}

Part fit(const Pieces& parts,const JsonV& item,const JsonV& rig,FieldResult& prediction,int n,
         int rounds,JsonV& trace){
    Collider body;
    JsonV links;
    for(const auto& p:parts){
        // Rigid accessories away from the drape are verified against the
        // final surface. Fitting is conditioned on structural underlayers.
        if(p.link["role"]=="accessory" && p.link["kind"]!="boots")continue;
        addObstacle(body.sdf,p.rest,n,.002);
        append(body.mesh,p.rest,JsonV(Json::objectValue),links);
        trace["obstacles"].append(p.link["geometry_sha256"]);
    }
    Drape cfg;
    cfg.iso=.6f;cfg.gap=.002;cfg.push=.002;cfg.refinements=rounds;
    cfg.local=true;cfg.regularize=.65;
    Part p;
    auto initial=extractDrape(prediction.values,n,cfg,body.sdf,trace["extraction"]);
    p.rest=refineDrape(std::move(initial),prediction.values,n,cfg,body,trace["refinement"]);
    auto& socket=rig["sockets"]["garment"];
    p.link["role"]="clothing";p.link["id"]=item["id"];p.link["item_id"]=item["id"];
    p.link["kind"]=item["kind"];p.link["parent"]=identifier(socket["parent"]);
    textile(p,item,socket.get("color","#456c99").asString());
    finalize(p);
    return p;
}
} // namespace

JsonV validateItem(const JsonV& input,const JsonV& rig,const JsonV& model){
    requireKeys(input,{"kind","id","color","styles","pattern","trim","scale","offset_mm","seed"});
    JsonV item=input;
    string kind=identifier(input["kind"]);
    check(lookup(model["text"]["items"],kind)>=0,"unknown kind "+kind);
    auto id=identifier(input.get("id",kind));
    check(id.size()<=60,"item ID too long");
    item["id"]=id;
    bool cloth=garment(model,kind);
    string slot=cloth?"garment":kind=="boots"?"left_boot":kind;
    const auto& s=rig["sockets"][slot];
    check(s.isObject(),"rig lacks socket "+slot);
    if(!item.isMember("color"))item["color"]=s.get("color","#4871ac");
    paint(item["color"].asString());
    if(!item.isMember("styles"))item["styles"]=JsonV(Json::arrayValue);
    auto& tags=item["styles"];
    check(tags.isArray() && tags.size()<=12,"styles must be a short list");
    std::set<string> seen;
    for(const auto& tag:tags){
        string name=identifier(tag);
        check(cloth && lookup(model["tags"],name)>=int(model["categories"].size()) &&
              seen.insert(name).second,"invalid or duplicate garment style");
    }
    if(cloth){
        check(!item.isMember("scale") && !item.isMember("offset_mm"),"clothing position follows fitted geometry");
        if(item.isMember("seed"))check(item["seed"].isInt() && item["seed"].asInt()>=0,"invalid garment seed");
        if(item.isMember("trim"))paint(item["trim"].asString());
        auto style=item.get("pattern","solid").asString();
        check(style=="solid" || style=="stripe" || style=="check","unknown textile pattern");
    }else{
        check(!item.isMember("seed") && !item.isMember("pattern") && !item.isMember("trim"),"invalid accessory attributes");
        bounded(item.get("scale",1.),.65,1.5);
        if(item.isMember("offset_mm")){
            auto shift=layer::vector(item["offset_mm"]);
            double max=kind=="brooch"?260.:80.;
            check(layer::dot(shift,shift)<=max*max,"socket offset budget");
        }
    }
    return item;
}

void equip(Outfit& outfit,Models& net,const JsonV& input,FieldResult* design){
    auto& state=outfit.state;
    const auto& rig=state["rig"];
    const auto& params=state["sampling"];
    JsonV item=validateItem(input,rig,net.manifest());
    string kind=item["kind"].asString(),id=item["id"].asString();
    check(!state["items"].isMember(id) && state["items"].size()<24,"item conflict or budget");
    auto& trace=state["generation"][id];
    if(garment(net.manifest(),kind)){
        FieldResult prediction;
        if(design){prediction=std::move(*design);trace["source"]="aligned-views";}
        else{
            auto images=net.draw(kind,item["styles"],item.get("seed",params["seed"]).asInt(),
                                 params["steps"].asInt(),params["guidance"].asFloat(),trace["flow"]);
            trace["source"]="sampled-outline";
            trace["views_sha256"]=digest(images.data(),images.size()*sizeof(float));
            prediction=net.garment(images);
        }
        trace["prediction"]=prediction.inferred;
        trace["label_agreement"]=prediction.inferred["kind"]==kind;
        auto clothing=fit(outfit.pieces,item,rig,prediction,net.side(),params["refine"].asInt(),trace);
        outfit.pieces.push_back(std::move(clothing));
    }else merge(outfit.pieces,accessory(rig,outfit.pieces,item,trace));
    state["items"][id]=item;
}
Outfit generate(Models& net,const Create& req,const fs::path& dest){
    Outfit outfit;
    auto& state=outfit.state;
    state["format"]="outfit-state-v1";
    state["owner"]=identifier(req.owner);
    state["revision"]=0;
    state["rig"]=layer::loadJson(req.rig);
    outfit.pieces=readRig(state["rig"]);
    state["model_sha256"]=digest(net.manifest());
    state["weights"]=net.manifest()["source"];
    state["pose"]=JsonV(Json::objectValue);
    state["items"]=JsonV(Json::objectValue);
    state["generation"]=JsonV(Json::objectValue);
    state["sampling"]["seed"]=req.seed;
    state["sampling"]["steps"]=req.steps;
    state["sampling"]["refine"]=req.refine;
    state["sampling"]["guidance"]=req.guidance;
    auto& trace=state["condition"];
    JsonV plan;
    FieldResult field;
    if(req.design.present()){
        trace["type"]="design";
        plan=imagePlan(net,req,field,trace,dest,state["rig"]);
    }else if(!req.prompt.empty()){
        trace["type"]="text";trace["prompt"]=req.prompt;
        plan=net.text(req.prompt,trace["tagger"]);
        check(!plan.empty(),"no reliable positive outfit item");
        for(const auto& span:trace["tagger"]["spans"])if(span["status"]=="uncertain")
            trace["uncertain_spans"].append(span);
    }else{
        trace["type"]="plan";
        auto doc=layer::loadJson(req.spec);
        requireKeys(doc,{"format","items"});
        check(doc["format"]=="outfit-plan-v1","unknown plan format");
        trace["source_sha256"]=digest(doc);
        plan=doc["items"];
    }
    plan=orderPlan(plan,state["rig"],net.manifest());
    for(auto& item:plan)equip(outfit,net,item,req.design.present()?&field:nullptr);
    return outfit;
}
} // namespace outfit
