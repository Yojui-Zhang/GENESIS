#pragma once
#include <array>
#include <cstdint>
#include <stdexcept>
#include <string>
namespace a2w {
using S=std::string;
using M=std::array<unsigned char,2>;
inline void ck(bool b,const char* why){if(!b)throw std::runtime_error(why);}
inline S i32(int32_t x){uint32_t n=static_cast<uint32_t>(x);S s(4,'\0');for(int i=3;i>=0;--i){s[i]=char(n&255u);n>>=8;}return s;}
inline int32_t get(const S& s,size_t p){ck(p+4<=s.size(),"short integer");uint32_t x=0;for(int j=0;j<4;j++)x=(x<<8)|static_cast<unsigned char>(s[p+j]);return static_cast<int32_t>(x);}
inline S mem(M m){return S{char(m[0]),char(m[1])};}
inline M tail(const S& s){ck(s.size()>=2,"short memory");return {{(unsigned char)s[s.size()-2],(unsigned char)s.back()}};}
template<size_t N> inline S pack(const std::array<int,N>& a,M m){S b;for(int x:a)b+=i32(x);return b+mem(m);}
template<size_t N> inline std::array<int,N> ints(const S& s){ck(s.size()==4*N+2,"frame width");std::array<int,N> a;for(size_t i=0;i<N;i++)a[i]=get(s,4*i);return a;}
inline std::array<int,16> req(int op,int r,int tick){return {{1,op,r,tick,0,0,0,-1,-1,-1,-1,-1,50,0,0,0}};}
inline bool valid(M m){return m[0]<3&&m[1]<3;}
}
