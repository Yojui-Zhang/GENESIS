#include "model.hpp"
#include <png.h>

namespace teacher {
namespace {
struct InputPNG {
    png_image png{};
    InputPNG() { png.version=PNG_IMAGE_VERSION; }
    ~InputPNG() { png_image_free(&png); }
    InputPNG(const InputPNG&)=delete;
};
}

Tensor readInput(const fs::path& file, const Options& opts, int side, Json::Value& report) {
    InputPNG input;
    auto& p=input.png;
    check(fs::is_regular_file(file) && fs::file_size(file)<=64*1024*1024 &&
          png_image_begin_read_from_file(&p,file.c_str()), "PNG input required");
    check(p.width>0 && p.height>0 && p.width<=8192 && p.height<=8192 &&
          size_t(p.width)*p.height<=16000000, "image budget exceeded");
    p.format=PNG_FORMAT_RGBA;
    vector<unsigned char> rgba(PNG_IMAGE_SIZE(p));
    check(png_image_finish_read(&p,nullptr,rgba.data(),0,nullptr),"invalid PNG pixels");
    int x0=p.width,y0=p.height,x1=-1,y1=-1;
    for(int y=0;y<int(p.height);++y) for(int x=0;x<int(p.width);++x) {
        auto pixel=rgba.data()+4*(y*p.width+x);
        if(pixel[0]==opts.key && pixel[1]==opts.key && pixel[2]==opts.key) pixel[3]=0;
        if(pixel[3]>8) {
            x0=std::min(x,x0);x1=std::max(x,x1);
            y0=std::min(y,y0);y1=std::max(y,y1);
        }
    }
    check(x1>x0 && y1>y0,"empty or tiny foreground");
    const int w=x1-x0+1,h=y1-y0+1;
    int n=int(std::ceil(std::max(w,h)/opts.ratio));
    check(n<=6144,"crop budget exceeded");
    report["foreground_width"]=w;
    report["foreground_height"]=h;
    report["foreground_ratio"]=opts.ratio;
    report["gray_key"]=opts.key;
    auto rgb=at::full({3,n,n},.5,at::kFloat);
    float* dest=rgb.data_ptr<float>();
    for(int y=0;y<h;++y) for(int x=0;x<w;++x) {
        auto pixel=rgba.data()+4*((y0+y)*p.width+x0+x);
        float alpha=pixel[3]/255.f;
        for(int k=0;k<3;++k)
            dest[(k*n+(n-h)/2+y)*n+(n-w)/2+x]=alpha*pixel[k]/255.f+(1-alpha)*.5f;
    }
    auto batch=rgb.unsqueeze(0);
    if(side==224) {
        auto resized=at::_upsample_bicubic2d_aa(batch,{256,256},false);
        return resized.clamp(0,1).narrow(2,16,side).narrow(3,16,side).contiguous();
    }
    return at::_upsample_bilinear2d_aa(batch,{side,side},false);
}

Tensor attention(const Tensor& q,const Tensor& k,const Tensor& v,int heads,int chunk) {
    auto split=[&](const Tensor& t) {
        return t.reshape({t.size(0),t.size(1),heads,-1}).transpose(1,2);
    };
    auto query=split(q),key=split(k),value=split(v);
    vector<Tensor> parts;
    // Keep the product of head count, queries and key count bounded on older GPUs.
    for(int i=0;i<query.size(2);i+=chunk) {
        auto tile=query.narrow(2,i,std::min<int64_t>(chunk,query.size(2)-i));
        parts.push_back(at::scaled_dot_product_attention(tile,key,value));
    }
    return at::cat(parts,2).transpose(1,2).reshape_as(q);
}

Tensor vision(const Tensor& input,const Weights& w,bool dino2) {
    const string root=dino2?"":"image_tokenizer.model.";
    const string prefix=root+"embeddings.";
    const int size=dino2?14:16,side=int(input.size(-1))/size;
    const int original=dino2?37:14,heads=dino2?16:12;
    const double epsilon=dino2?1.e-6:1.e-12;
    auto bias=at::tensor({.485f,.456f,.406f}).reshape({1,3,1,1});
    auto scale=at::tensor({.229f,.224f,.225f}).reshape({1,3,1,1});
    auto normalized=((input-bias)/scale).to(w.device);
    auto patches=at::conv2d(normalized,w[prefix+"patch_embeddings.projection.weight"],
         w[prefix+"patch_embeddings.projection.bias"],{size,size}).flatten(2).transpose(1,2);
    auto pos=w[prefix+"position_embeddings"];
    auto grid=pos.narrow(1,1,original*original).transpose(1,2).reshape({1,-1,original,original});
    const double factor=(side+(dino2?0.:.1))/original;
    grid=at::upsample_bicubic2d(grid,{side,side},false,factor,factor);
    auto x=at::cat({w[prefix+"cls_token"]+pos.narrow(1,0,1),
                    patches+grid.flatten(2).transpose(1,2)},1);
    for(int i=0;i<(dino2?24:12);++i) {
        const string p=root+"encoder.layer."+std::to_string(i)+".";
        auto a=w.norm(x,p+(dino2?"norm1":"layernorm_before"),epsilon);
        auto att=[&](const string& k){return w.linear(a,p+"attention.attention."+k);};
        auto y=attention(att("query"),att("key"),att("value"),heads);
        auto h=w.linear(y,p+"attention.output.dense");
        x=x+(dino2?h*w[p+"layer_scale1.lambda1"]:h);
        auto b=w.norm(x,p+(dino2?"norm2":"layernorm_after"),epsilon);
        auto m=w.linear(at::gelu(w.linear(b,p+(dino2?"mlp.fc1":"intermediate.dense"))),
                        p+(dino2?"mlp.fc2":"output.dense"));
        x=x+(dino2?m*w[p+"layer_scale2.lambda1"]:m);
    }
    return w.norm(x,root+"layernorm",epsilon);
}
} // namespace teacher
