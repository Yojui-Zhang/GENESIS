#include "model.hpp"
#include <openssl/sha.h>
#include <torch/cuda.h>
#include <iomanip>

namespace teacher {
namespace {
Json::Value parse(std::istream& in) {
    Json::CharReaderBuilder cfg;
    cfg["rejectDupKeys"]=true;
    cfg["failIfExtra"]=true;
    cfg["stackLimit"]=24;
    Json::Value data;
    string error;
    check(Json::parseFromStream(cfg, in, &data, &error) && data.isObject(), "invalid asset metadata");
    return data;
}
string digest(std::istream& in) {
    vector<char> block(1024*1024);
    SHA256_CTX ctx;
    SHA256_Init(&ctx);
    while (in.read(block.data(), block.size()) || in.gcount()) {
        SHA256_Update(&ctx, block.data(), in.gcount());
    }
    check(in.eof(), "error reading asset");
    unsigned char out[32];
    SHA256_Final(out, &ctx);
    std::ostringstream text;
    for (unsigned char x : out) text << std::hex << std::setw(2) << std::setfill('0') << int(x);
    return text.str();
}
} // namespace

Json::Value readJson(const fs::path& path) {
    check(fs::is_regular_file(path) && fs::file_size(path)<1024*1024, "bad metadata size");
    std::ifstream in(path);
    return parse(in);
}
string sha256(const fs::path& path) {
    std::ifstream in(path, std::ios::binary);
    return digest(in);
}
Weights::Weights(const fs::path& parent, const Json::Value& entry, at::Device dev, at::ScalarType dtype)
    : device(dev) {
    const auto root=fs::canonical(parent);
    fs::path rel=entry["path"].asString();
    const auto path=root/rel;
    check(!rel.is_absolute() && fs::canonical(path)==path && fs::is_regular_file(path), "invalid weight path");
    auto size=fs::file_size(path);
    check(size>10 && size<=6500000000ULL && size==entry["bytes"].asUInt64(), "checkpoint size");
    std::ifstream in(path,std::ios::binary);
    check(digest(in)==entry["sha256"].asString(),"weight digest mismatch");
    in.clear();
    in.seekg(0);
    uint64_t n=0;
    check(in.read(reinterpret_cast<char*>(&n),8) && n>1 && n<16*1024*1024 && size>=8+n, "tensor header size");
    string text(n,' ');
    check(bool(in.read(text.data(),n)), "truncated tensor metadata");
    std::istringstream stream(text);
    auto header=parse(stream);
    header.removeMember("__metadata__");
    check(header.size()==entry["tensors"].asUInt() && header.size()<=5000, "tensor count");
    auto keys=header.getMemberNames();
    std::sort(keys.begin(),keys.end(),[&](const auto& a,const auto& b){
        return header[a]["data_offsets"][0].asUInt64() < header[b]["data_offsets"][0].asUInt64();
    });
    uint64_t offset=0;
    for (const auto& name:keys) {
        const auto& row=header[name];
        check(row["dtype"]=="F32" || row["dtype"]=="F16" || row["dtype"]=="BF16", "unsupported dtype");
        const auto disk=row["dtype"]=="F32" ? at::kFloat : row["dtype"]=="F16" ? at::kHalf : at::kBFloat16;
        const auto& dims=row["shape"];
        const auto& range=row["data_offsets"];
        check(dims.isArray() && dims.size()<=8 && range.isArray() && range.size()==2, "tensor metadata");
        uint64_t bytes=disk==at::kFloat ? 4 : 2;
        vector<int64_t> shape;
        for (const auto& x:dims) {
            check(x.isUInt64() && x.asUInt64()>0 && x.asUInt64()<=268435456/bytes,"invalid weight dimensions");
            shape.push_back(x.asInt64());
            bytes*=x.asUInt64();
        }
        check(range[0].asUInt64()==offset && range[1].asUInt64()==offset+bytes &&
              offset+bytes<=size-8-n,"invalid weight offsets");
        auto t=at::empty(shape,at::TensorOptions().dtype(disk).device(at::kCPU));
        check(bool(in.read(static_cast<char*>(t.data_ptr()),bytes)),"truncated tensor data");
        values.emplace(name,t.to(dev,dtype));
        offset+=bytes;
    }
    check(offset+8+n==size,"unexpected trailing weight data");
}
const Tensor& Weights::operator[](const string& name) const {
    auto it=values.find(name);
    if (it==values.end()) throw std::invalid_argument("missing tensor "+name);
    return it->second;
}
Tensor Weights::linear(const Tensor& x, const string& key) const {
    auto b=values.find(key+".bias");
    return at::linear(x,(*this)[key+".weight"],b==values.end()? Tensor():b->second);
}
Tensor Weights::norm(const Tensor& x,const string& key,double eps) const {
    return at::layer_norm(x,{x.size(-1)}, (*this)[key+".weight"], (*this)[key+".bias"], eps);
}
void dump(const fs::path& file,const Tensor& tensor) {
    const auto t=tensor.to(at::kCPU,at::kFloat).contiguous();
    std::ofstream out(file,std::ios::binary);
    out.write(reinterpret_cast<const char*>(t.data_ptr()),t.numel()*sizeof(float));
    out.close();
    check(bool(out),"write failure");
}
void synchronize(const at::Device& dev) {
    if(dev.is_cuda()) torch::cuda::synchronize();
}
} // namespace teacher
