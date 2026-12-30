#pragma once
#include "runtime.hpp"
#include <openssl/sha.h>
#include <fstream>
#include <iomanip>
#include <sstream>
#include <stdexcept>

inline std::vector<unsigned char> verifiedBytes(const fs::path& path,const std::string& digest,
                                                size_t maxBytes) {
    if(!fs::is_regular_file(path)) throw std::invalid_argument("regular file required");
    const auto size=fs::file_size(path);
    if(size<1 || size>maxBytes) throw std::invalid_argument("file size outside budget");
    std::ifstream file(path,std::ios::binary);
    std::vector<unsigned char> bytes(size);
    if(!file.read(reinterpret_cast<char*>(bytes.data()),bytes.size()) || file.peek()!=EOF)
        throw std::runtime_error("file read failed");
    unsigned char hash[32];
    SHA256(bytes.data(),bytes.size(),hash);
    std::ostringstream hex;
    for(auto v:hash) hex<<std::hex<<std::setw(2)<<std::setfill('0')<<int(v);
    if(digest!=hex.str()) throw std::runtime_error("asset digest mismatch");
    return bytes;
}
