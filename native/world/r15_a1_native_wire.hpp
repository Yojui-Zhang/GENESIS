#pragma once
#include <array>
#include <cstdint>
#include <cstring>
#include <limits>
namespace a1wire {
using I=std::int32_t;
using In=std::array<I,16>;
using Out=std::array<I,4>;
constexpr I pending=std::numeric_limits<I>::min(),erased=pending+1;
inline I get(const unsigned char* p){std::uint32_t u=0;for(unsigned n=0;n<4;n++)u=(u<<8)|p[n];I i;std::memcpy(&i,&u,4);return i;}
inline void put(unsigned char* p,I i){std::uint32_t u;std::memcpy(&u,&i,4);for(unsigned n=0;n<4;n++)p[n]=static_cast<unsigned char>(u>>(24-8*n));}
template<std::size_t N> std::array<unsigned char,4*N> pack(const std::array<I,N>& v){std::array<unsigned char,4*N>b{};for(std::size_t i=0;i<N;++i)put(b.data()+4*i,v[i]);return b;}
template<std::size_t N> std::array<I,N> unpack(const unsigned char* p){std::array<I,N> v{};for(std::size_t i=0;i<N;++i)v[i]=get(p+4*i);return v;}
inline bool sgn(I n){return n==-1||n==1;}
inline bool first(I n){return n==-1000||n==0||n==1000;}
inline bool last(I n){return first(n)||n==-2000||n==2000;}
}
