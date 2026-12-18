#pragma once
#include "layer_io.hpp"
#include <ATen/ATen.h>
#include <ATen/Parallel.h>
#include <memory>
#include <chrono>

namespace teacher {
using layer::check;
using at::Tensor;
using std::string;
using std::vector;
using Clock = std::chrono::steady_clock;

struct Options {
    fs::path model, input, out;
    string device="cuda";
    int side=129, chunk=65536, key=-1, threads=4, steps=24, tokens=2048;
    int seed=42, limit=64, maxFaces=500000;
    double threshold=25, ratio=.85, guidance=7.;
    bool dense=false, diagnostic=false, gray=false;
};

Json::Value readJson(const fs::path& path);
string sha256(const fs::path& path);
struct Weights {
    std::unordered_map<string,Tensor> values;
    at::Device device;
    explicit Weights(const fs::path& root, const Json::Value& spec, at::Device device,
                     at::ScalarType dtype=at::kFloat);
    const Tensor& operator[](const string& name) const;
    Tensor linear(const Tensor& x, const string& prefix) const;
    Tensor norm(const Tensor& x, const string& prefix, double eps=1.e-5) const;
};

Tensor readInput(const fs::path& file, const Options& opts, int side, Json::Value& report);
Tensor vision(const Tensor& input, const Weights& w, bool dino2);
Tensor attention(const Tensor& q, const Tensor& k, const Tensor& v, int heads, int chunk=512);
void dump(const fs::path& file, const Tensor& tensor);
void synchronize(const at::Device& device);
struct ImageTeacher {
    at::Device device;
    explicit ImageTeacher(at::Device device) : device(device) {}
    virtual ~ImageTeacher() = default;
    virtual void encode(const fs::path& source, const fs::path& out, Json::Value& info)=0;
    // One signed scalar (positive exterior) and optionally three display-color channels per query.
    virtual Tensor query(const Tensor& points) const=0;
    virtual bool color() const=0;
};
std::unique_ptr<ImageTeacher> makeSR(const Options&, const Json::Value& meta);
} // namespace teacher
