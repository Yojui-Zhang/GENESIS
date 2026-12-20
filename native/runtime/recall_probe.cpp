// Research only. A single ORT session reads disjoint four-event agent snapshots.
#include <onnxruntime_cxx_api.h>
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <sys/resource.h>

int main(int argc, char** argv) try {
    using Clock = std::chrono::steady_clock;
    constexpr int count = 1024;
    constexpr size_t history = 4 * 17, features = 16;
    std::array<float,history + features + 1> row{};
    if ((argc != 3 && !(argc == 4 && std::string(argv[3]) == "--unfused")) || std::filesystem::file_size(argv[1]) > 65536 ||
        std::filesystem::file_size(argv[2]) != sizeof(row)*count)
        throw std::invalid_argument("expected C1 model and 1024 fixtures");
    std::ifstream data(argv[2], std::ios::binary);
    const auto start = Clock::now();
    Ort::Env env(ORT_LOGGING_LEVEL_WARNING, "C1");
    Ort::SessionOptions options;
    options.SetIntraOpNumThreads(1);
    options.SetInterOpNumThreads(1);
    if (argc == 4) options.SetGraphOptimizationLevel(GraphOptimizationLevel::ORT_DISABLE_ALL);
    Ort::Session session(env, argv[1], options);
    const auto loaded = Clock::now();
    auto cpu = Ort::MemoryInfo::CreateCpu(OrtArenaAllocator, OrtMemTypeDefault);
    const char* inputs[] = {"history", "query"};
    const char* outputs[] = {"logit"};
    const int64_t h[] = {1,4,17}, q[] = {1,16};
    float error = 0;
    std::array<double,count> us{};
    for (auto& duration : us) {
        if (!data.read(reinterpret_cast<char*>(row.data()), sizeof(row)) ||
            !std::all_of(row.begin(),row.end(),[](float x){return std::isfinite(x);}))
            throw std::runtime_error("invalid fixture");
        for (int i=16; i<static_cast<int>(history); i+=17)
            if (std::abs(row[i])!=1) throw std::runtime_error("invalid experience");
        auto tick = Clock::now();
        Ort::Value batch[] = {
            Ort::Value::CreateTensor<float>(cpu,row.data(),history,h,3),
            Ort::Value::CreateTensor<float>(cpu,row.data()+history,features,q,2)};
        auto result = session.Run(Ort::RunOptions{nullptr}, inputs, batch, 2, outputs, 1);
        auto info = result[0].GetTensorTypeAndShapeInfo();
        if (info.GetElementCount()!=1 || info.GetElementType()!=ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT)
            throw std::runtime_error("not a scalar logit");
        float logit = result[0].GetTensorData<float>()[0];
        duration = std::chrono::duration<double,std::micro>(Clock::now()-tick).count();
        if (!std::isfinite(logit)) throw std::runtime_error("nonfinite prediction");
        error = std::max(error, std::abs(row.back()-logit));
    }
    auto first = us.front();
    std::sort(us.begin()+1,us.end());
    rusage rss{};
    getrusage(RUSAGE_SELF, &rss);
    std::cout << "count " << count << " load_ms "
              << std::chrono::duration<double,std::milli>(loaded-start).count()
              << " first_us " << first << " median_us " << us[512] << " p95_us " << us[972]
              << " max_error " << error << " peak_kib " << rss.ru_maxrss << '\n';
    return error>1e-5f ? 2 : 0;
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
