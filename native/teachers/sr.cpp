// TripoSR (VAST-AI-Research / Stability AI), native inference for the pinned MIT weights.
// See models/TripoSR/LICENSE. The signed scalar is a density level, not a metric SDF.
#include "model.hpp"

namespace teacher {
namespace {
class SR final : public ImageTeacher {
    Options opts;
    Weights w;
    Tensor planes;

    Tensor attend(const Tensor& x,const Tensor& source,const string& p) const {
        auto result=attention(w.linear(x,p+".to_q"),w.linear(source,p+".to_k"),
                              w.linear(source,p+".to_v"),16);
        return w.linear(result,p+".to_out.0");
    }
public:
    SR(const Options& options,const Json::Value& meta)
        :ImageTeacher(at::Device(options.device)),opts(options),
         w(opts.model,meta["weights"]["sr"],device) {
        check(w.values.size()==549,"wrong image teacher");
    }

    void encode(const fs::path& source,const fs::path& out,Json::Value& info) override {
        auto pixels=readInput(source,opts,512,info);
        auto image=vision(pixels,w,false);
        auto tokens=w["tokenizer.embeddings"].permute({1,0,2,3}).reshape({1,1024,3072});
        auto norm=at::group_norm(tokens,32,w["backbone.norm.weight"],w["backbone.norm.bias"],1.e-6);
        auto x=w.linear(norm.transpose(1,2),"backbone.proj_in");
        for(int i=0;i<16;++i) {
            const string p="backbone.transformer_blocks."+std::to_string(i)+".";
            auto q=w.norm(x,p+"norm1");
            x=x+attend(q,q,p+"attn1");
            x=x+attend(w.norm(x,p+"norm2"),image,p+"attn2");
            auto parts=w.linear(w.norm(x,p+"norm3"),p+"ff.net.0.proj").chunk(2,-1);
            x=x+w.linear(parts[0]*at::gelu(parts[1]),p+"ff.net.2");
        }
        auto feature=w.linear(x,"backbone.proj_out").transpose(1,2)+tokens;
        auto low=feature.reshape({1024,3,32,32}).transpose(0,1);
        planes=at::conv_transpose2d(low,w["post_processor.upsample.weight"],
                                   w["post_processor.upsample.bias"],{2,2});
        info["field_type"]="log density threshold minus log density";
        info["density_threshold"]=opts.threshold;
        info["normalized_to_teacher_scale"]=.87;
        if(opts.diagnostic) {
            dump(out/"input.f32",pixels);
            dump(out/"tokens.f32",image);
            dump(out/"planes.f32",planes);
        }
    }

    Tensor query(const Tensor& p) const override {
        // Coordinates are already normalized by the trained renderer radius.
        auto x=p.select(1,0), y=p.select(1,1), z=p.select(1,2);
        Tensor coords=at::stack({at::stack({x,y},1),at::stack({x,z},1),at::stack({y,z},1)},0);
        auto features=at::grid_sampler_2d(planes,coords.unsqueeze(1),0,0,false);
        auto h=features.reshape({120,-1}).transpose(0,1);
        for(int i=0;i<9;++i) h=at::silu(w.linear(h,"decoder.layers."+std::to_string(i*2)));
        auto result=w.linear(h,"decoder.layers.18");
        auto field=std::log(opts.threshold)+1.-result.narrow(1,0,1);
        return at::cat({field,result.narrow(1,1,3).sigmoid()},1);
    }
    bool color() const override {return true;}
};
}
std::unique_ptr<ImageTeacher> makeSR(const Options& options,const Json::Value& meta) {
    return std::make_unique<SR>(options,meta);
}
} // namespace teacher
