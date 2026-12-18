#pragma once
#include "../rigid.hpp"
#include <memory>

// Shared conditions for the phrase, outline and image routes. All learned
// decisions have a trace. Typed conditions can also come from a world intent.
namespace outfit {
using JsonV = Json::Value;
using std::string;
using layer::check;
int lookup(const JsonV& labels,const string& key);
struct FieldResult {
    Field values;
    JsonV inferred;
};
class Models {
    struct Impl;
    std::unique_ptr<Impl> impl;
public:
    Models(const fs::path& root,int threads);
    ~Models();
    int side() const;
    const JsonV& manifest() const;
    JsonV text(const string& prompt,JsonV& trace,Field* raw=nullptr);
    Field draw(const string& kind,const JsonV& styles,unsigned seed,int steps,float guidance,JsonV& trace);
    FieldResult garment(Field& images);
};
} // namespace outfit
