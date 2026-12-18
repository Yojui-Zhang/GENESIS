#include "images.hpp"
#include <png.h>
#include <map>
#include <set>
#include <sstream>
#include <iomanip>

namespace outfit {
using Color=std::array<int,3>;
Color rgb(const string& text){
    check(text.size()==7 && text[0]=='#',"expected #rrggbb");
    Color c{};
    for(int i=1;i<7;++i){
        char d=text[i];
        check((d>='0'&&d<='9')||(d>='a'&&d<='f')||(d>='A'&&d<='F'),"invalid color");
        int k=(i-1)/2;
        c[k]=16*c[k]+(d<='9'?d-'0':10+(d|32)-'a');
    }
    return c;
}
string hex(int r,int g,int b){
    std::ostringstream s;
    s<<'#'<<std::hex<<std::setfill('0');
    for(int v:{r,g,b})s<<std::setw(2)<<std::clamp(v,0,255);
    return s.str();
}

namespace {
using Pixel=std::array<uint8_t,4>;
struct Png {
    png_image im{};
    Png(){im.version=PNG_IMAGE_VERSION;}
    ~Png(){png_image_free(&im);}
    Png(const Png&)=delete;
    Png& operator=(const Png&)=delete;
};
struct Raster {
    int n=0,w=0;
    std::vector<Pixel> data;
    Raster(const fs::path& src,int panels){
        check(fs::is_regular_file(src)&&!fs::is_symlink(src)&&fs::file_size(src)<=64*1024*1024,"invalid design file");
        Png reader;
        auto& im=reader.im;
        check(png_image_begin_read_from_file(&im,src.c_str()),"PNG header error");
        check(im.width==panels*im.height && im.height>=32 && im.height<=4096 &&
              uint64_t(im.width)*im.height<=26000000,"expected square PNG panels, at most 26 MP");
        w=int(im.width);n=int(im.height);
        im.format=PNG_FORMAT_RGBA;
        data.resize(n*w);
        check(png_image_finish_read(&im,nullptr,data.data(),0,nullptr),"PNG decode error");
    }
    const Pixel& at(int panel,int x,int y)const{return data[y*w+panel*n+x];}
};
int diff(const Pixel& a,const Color& b){
    return std::max({std::abs(a[0]-b[0]),std::abs(a[1]-b[1]),std::abs(a[2]-b[2])});
}
struct Piece {
    JsonV spec;
    Color color;
    int count[3]{};
    int x0[3]={5000,5000,5000},x1[3]{},z0[3]={5000,5000,5000},z1[3]{};
    void mark(int camera,int x,int y){
        ++count[camera];
        x0[camera]=std::min(x0[camera],x);x1[camera]=std::max(x1[camera],x);
        z0[camera]=std::min(z0[camera],y);z1[camera]=std::max(z1[camera],y);
    }
};
struct Loader {
    int n,sourceSide=0;
    std::vector<Piece> legend;
    Design design;
    JsonV& meta;
    explicit Loader(const Source& src,int side,JsonV& doc):n(side),meta(doc){
        design.views.resize(3*n*n);
        if(!src.palette.empty()){
            JsonV file=layer::loadJson(src.palette);
            const auto& swatches=file["pieces"];
            check(file["format"]=="design-palette-v1" && swatches.isArray() &&
                  swatches.size()<=32 && !swatches.empty(),"invalid optional design palette");
            for(const auto& row:swatches){
                check(row.isObject()&&row["kind"].isString(),"invalid palette item");
                Piece piece;piece.spec=row;piece.color=rgb(row["color"].asString());
                for(auto& other:legend){
                    int d=0;for(int i=0;i<3;++i)d=std::max(d,std::abs(piece.color[i]-other.color[i]));
                    check(d>32,"ambiguous swatch colors");
                }
                legend.push_back(piece);
            }
        }
    }
    void panel(const Raster& image,int panel,int view){
        int s=image.n;
        check(!sourceSide || sourceSide==s,"different panel dimensions");
        sourceSide=s;
        auto corner=image.at(panel,0,0);
        Color bg{corner[0],corner[1],corner[2]};
        bool alpha=corner[3]<128;
        for(int x:{0,s-1})for(int y:{0,s-1}){
            auto c=image.at(panel,x,y);
            check(alpha?c[3]<128:diff(c,bg)<=12 && c[3]>=128,"use alpha or a plain background at all corners");
        }
        int count=0;
        int64_t sum[3]{};
        std::vector<float> channel(s*s);
        for(int y=0;y<s;++y)for(int x=0;x<s;++x){
            const auto& c=image.at(panel,x,y);
            if(c[3]<16 || (!alpha && diff(c,bg)<=12))continue;
            int hit=-1;
            for(int k=0;k<int(legend.size());++k)
                if(diff(c,legend[k].color)<=16){hit=k;break;}
            if(hit>=0)legend[hit].mark(view,x,y);
            if(hit>=0 && !legend[hit].spec.get("garment",false).asBool())continue;
            ++count;
            for(int k=0;k<3;++k)sum[k]+=c[k];
            bool gray=std::max({c[0],c[1],c[2]})-std::min({c[0],c[1],c[2]})<=5;
            float value=gray && (c[1]>12 || (alpha && c[1]>0))?c[1]/255.f:.8f;
            channel[y*s+x]=value*c[3]/255.f;
        }
        check(count>=8 && count<s*s*.85,"empty or implausible garment mask");
        if(!view)design.color=hex(int(sum[0]/count),int(sum[1]/count),int(sum[2]/count));
        // Area integration also handles non-integer scale ratios.
        const double step=s/double(n);
        for(int y=0;y<n;++y)for(int x=0;x<n;++x){
            double left=x*step,top=y*step,r=(x+1)*step,b=(y+1)*step,val=0;
            for(int j=int(top);j<b && j<s;++j)for(int i=int(left);i<r && i<s;++i){
                double dx=std::min(r,i+1.)-std::max(left,double(i)),dy=std::min(b,j+1.)-std::max(top,double(j));
                val+=channel[j*s+i]*(dx*dy);
            }
            design.views[(view*n+y)*n+x]=float(std::clamp(val/(step*step),0.,1.));
        }
        auto& item=meta["panels"].append(JsonV(Json::objectValue));
        item["camera"]=view;item["foreground"]=count;item["alpha"]=alpha;item["resolution"]=s;
    }
    void finish(){
        for(auto& item:legend){
            int seen=0;
            JsonV piece=item.spec;
            for(int v=0;v<3;++v)if(item.count[v]){
                seen+=item.count[v];
                JsonV b;
                for(int i:{item.x0[v],item.z0[v],item.x1[v]+1,item.z1[v]+1})b.append(i/double(sourceSide));
                piece["bounds"][std::to_string(v)]=b;
                piece["pixels"][std::to_string(v)]=item.count[v];
            }
            check(seen>=4,"a requested palette detail was not observed");
            design.pieces.append(piece);
        }
        meta["pieces"]=design.pieces;meta["color_estimate"]=design.color;
    }
};
} // namespace

Design readDesign(const Source& src,int n,JsonV& meta){
    Loader load(src,n,meta);
    if(!src.sheet.empty()){
        check(src.front.empty() && src.side.empty() && src.back.empty(),"use one design source");
        Raster sheet(src.sheet,3);
        for(int v=0;v<3;++v)load.panel(sheet,v,v);
    }else{
        check(!src.front.empty() && src.side.empty()==src.back.empty(),"supply a front view or a complete three-view set");
        load.panel(Raster(src.front,1),0,0);
        if(!src.side.empty()){
            load.panel(Raster(src.side,1),0,1);
            load.panel(Raster(src.back,1),0,2);
        }
    }
    load.finish();
    return std::move(load.design);
}
void writePng(const fs::path& dst,const std::vector<unsigned char>& data,int w,int h,bool alpha){
    Png png;
    check(w>0 && h>0 && data.size()==size_t(w)*h*(alpha?4:3),"invalid output image size");
    auto& im=png.im;
    im.width=w;im.height=h;im.format=alpha?PNG_FORMAT_RGBA:PNG_FORMAT_RGB;
    check(png_image_write_to_file(&im,dst.c_str(),0,data.data(),0,nullptr),"image write failed");
}
void writeViews(const fs::path& dst,const Field& views,int n){
    check(int(views.size())==3*n*n,"wrong panel count");
    std::vector<unsigned char> pixels(3*n*n*4);
    for(int v=0;v<3;++v)for(int y=0;y<n;++y)for(int x=0;x<n;++x){
        int i=(y*3*n+v*n+x)*4;
        auto val=uint8_t(std::lround(std::clamp(views[(v*n+y)*n+x],0.f,1.f)*255));
        pixels[i]=pixels[i+1]=pixels[i+2]=val;pixels[i+3]=val?255:0;
    }
    writePng(dst,pixels,3*n,n,true);
}
} // namespace outfit
