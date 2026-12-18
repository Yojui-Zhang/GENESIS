#pragma once
#include "runtime.hpp"
#include <onnxruntime_cxx_api.h>
#include "verified_bytes.hpp"
#include <unicode/unistr.h>
#include <unicode/uchar.h>
#include <fstream>
#include <random>
#include <algorithm>
#include <cmath>
#include <iomanip>

#include <sstream>
namespace {
void require(bool ok, const char* msg) { if(!ok) throw std::runtime_error(msg); }

struct Network {
    Ort::Session session;
    std::vector<std::vector<int64_t>> shapes;
    Ort::MemoryInfo mem=Ort::MemoryInfo::CreateCpu(OrtArenaAllocator,OrtMemTypeDefault);
    Network(Ort::Env& env,Ort::SessionOptions& options,const fs::path& path,const Json::Value& files)
      :session(nullptr) {
        auto bytes=verifiedBytes(path,files[path.filename().string()].asString(),512ULL*1024*1024-1);
        session=Ort::Session(env,bytes.data(),bytes.size(),options);
        for(size_t i=0;i<session.GetInputCount();++i)
            shapes.push_back(session.GetInputTypeInfo(i).GetTensorTypeAndShapeInfo().GetShape());
    }
    void run(std::initializer_list<std::pair<const char*,Field*>> inputs,
             std::initializer_list<std::pair<const char*,Field*>> outputs){
        std::vector<Ort::Value> args;
        std::vector<const char*> names, results;
        require(shapes.size()==inputs.size(),"invalid input count");
        for(auto [name,data]:inputs){
            const auto& shape=shapes[args.size()];
            size_t n=1;
            for(auto v:shape){require(v>0 && size_t(v)<=data->size()/n,"invalid tensor dimension");n*=v;}
            require(data->size()==n,"invalid input size");
            names.push_back(name);
            args.emplace_back(Ort::Value::CreateTensor<float>(mem,data->data(),n,shape.data(),shape.size()));
        }
        for(auto [name,_]:outputs) results.push_back(name);
        auto out=session.Run(Ort::RunOptions{nullptr},names.data(),args.data(),args.size(),results.data(),results.size());
        int idx=0;
        for(auto [_,dest]:outputs){
            auto& v=out[idx++];
            auto info=v.GetTensorTypeAndShapeInfo();
            require(info.GetElementType()==ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT &&
                    info.GetElementCount()==dest->size(),"invalid output shape");
            std::copy_n(v.GetTensorData<float>(),dest->size(),dest->data());
            for(float x:*dest) require(std::isfinite(x),"nonfinite model output");
        }
    }
};

}
