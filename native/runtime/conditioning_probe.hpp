#pragma once
#include "execution.hpp"
#include "network.hpp"
#include <memory>

namespace {
// Fixed P5 split. Each cache belongs to one request and one pair of sessions.
// The two branches bind to immutable request inputs, never to a prompt label.
class ConditioningProbe {
    static constexpr const char* textName="/text/text.2/Gemm_output_0";
    static constexpr const char* spatialName="/spatial/Gemm_output_0";
    struct Projection {
        Field text=Field(128), spatial=Field(1024);
    };
    const Field prompt, empty;
    std::unique_ptr<Network> projector;
    Network velocity;
    std::array<std::unique_ptr<Projection>,2> cache;
    bool reuse=false;
    unsigned projections=0;
    Json::Value& trace;

    bool matches(bool unconditional,const Field& input) const {
        return input==(unconditional ? empty : prompt);
    }

public:
    ConditioningProbe(execution::Resources& resources,Ort::SessionOptions& opts,
                      const fs::path& dir,const Json::Value& files,const Field& input,
                      Json::Value& trace)
        : prompt(input),empty(512),
          velocity(resources.env,opts,dir/(files.isMember("projection.onnx") ?
                   "dynamic.onnx":"velocity.onnx"),files),trace(trace) {
        require(prompt.size()==512 && !matches(true,prompt) && !matches(false,empty),
                "invalid conditioning branches");
        if(files.isMember("projection.onnx")) {
            projector=std::make_unique<Network>(resources.env,opts,dir/"projection.onnx",files);
            reuse=resources.reserve(2*(128+1024)*sizeof(float));
        }
        trace["split"]=bool(projector);
        trace["reserved"]=Json::UInt64(resources.retained());
    }

    void run(Field& z,Field& time,Field& input,bool unconditional,Field& out) {
        require(matches(unconditional,input),"conditioning mismatch");
        if(!projector) {
            velocity.run({{"z",&z},{"t",&time},{"c",&input}},{{"v",&out}});
            ++projections;
        } else {
            auto& saved=cache[unconditional];
            std::unique_ptr<Projection> scratch;
            if(!saved) {
                scratch=std::make_unique<Projection>();
                projector->run({{"c",&input}},{{textName,&scratch->text},{spatialName,&scratch->spatial}});
                ++projections;
                if(reuse) saved=std::move(scratch);
            }
            auto& h=saved ? *saved : *scratch;
            velocity.run({{"z",&z},{"t",&time},{textName,&h.text},{spatialName,&h.spatial}},{{"v",&out}});
        }
        unsigned char bytes[SHA256_DIGEST_LENGTH];
        SHA256(reinterpret_cast<const unsigned char*>(out.data()),out.size()*sizeof(float),bytes);
        std::ostringstream hex;
        for(auto byte:bytes) hex<<std::hex<<std::setw(2)<<std::setfill('0')<<int(byte);
        trace["steps"].append(hex.str());
        trace["projections"]=projections;
    }
};
}
