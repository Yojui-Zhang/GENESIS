#pragma once
#include <onnxruntime_cxx_api.h>
#include <charconv>
#include <cstdlib>
#include <stdexcept>
#include <string_view>

namespace execution {
// One owner per native process. Limits here cover ORT CPU workers and retained
// result payloads only, not VTK workers, allocator overhead or process RSS.
class Resources {
    static unsigned setting(const char* key,unsigned fallback,unsigned minimum,unsigned maximum){
        const char* value=std::getenv(key);
        if(!value)return fallback;
        const char* end=value+std::string_view(value).size();
        unsigned parsed=0;
        const auto result=std::from_chars(value,end,parsed);
        if(result.ec!=std::errc{} || result.ptr!=end || parsed<minimum || parsed>maximum)
            throw std::invalid_argument(key);
        return parsed;
    }
    Ort::ThreadingOptions pool;
    size_t reserved=0;
public:
    const unsigned threads=setting("GENESIS_ORT_THREADS",2,1,128);
    const unsigned limit=setting("GENESIS_SHARED_BYTES",65536,0,1073741824);
    Ort::Env env;
    explicit Resources(const char* name):
        env(pool.SetGlobalIntraOpNumThreads(threads).SetGlobalInterOpNumThreads(1),
            ORT_LOGGING_LEVEL_ERROR,name){}
    // Request-lifetime reservation. All consumers finish before owner teardown.
    bool reserve(size_t bytes){
        if(bytes>limit-reserved)return false;
        reserved+=bytes;
        return true;
    }
    size_t retained()const{return reserved;}

    // Serial children only. All child buffers must die before the scope exits.
    class Scope {
        Resources& owner;
        const size_t mark;
    public:
        explicit Scope(Resources& r):owner(r),mark(r.retained()){}
        Scope(const Scope&)=delete;
        ~Scope(){owner.reserved=mark;}
    };
};
}
