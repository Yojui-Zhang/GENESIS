#include "intent_wire.hpp"
#include <iostream>
#include <thread>
using namespace private_delivery;
using namespace std::chrono_literals;

static void emitBytes(const QByteArray& b) {
    std::cout.write(b.constData(),b.size()).flush();
}
static int child(const QString& mode) {
    emitBytes("R");
    QByteArray previous;
    for(int i=0;;++i) {
        const bool fault=i==1;
        QByteArray frame(10,0);
        if(!std::cin.read(frame.data(),10)) return std::cin.gcount()==0 ? 0 : 2;
        if(fault && mode=="ack") frame[0]='X';
        if(fault && mode=="slow") std::this_thread::sleep_for(310ms);
        emitBytes(frame);
        QByteArray q(17,0);
        if(!std::cin.read(q.data(),17) || q[0]!='Q') return 3;
        if(fault && mode=="disconnect") return 0;
        if(fault && mode=="old"){emitBytes(QByteArray("J\0\1",3));return 0;}
        const char choice=(i%2==0);
        QByteArray a="A"+q.mid(1)+choice;
        if(fault && mode=="wrong") a=previous;
        if(fault && mode=="invalid") a[17]=2;
        if(fault && mode=="duplicate") a+=a;
        if(fault && mode=="split"){
            emitBytes(a.left(6));
            std::this_thread::sleep_for(20ms);
            emitBytes(a.mid(6));
        } else emitBytes(a);
        previous=a;
        QByteArray f(18,0);
        if(!std::cin.read(f.data(),18) || f[0]!='F' || f[17]!=choice) return 4;
        f[0]='K';
        if(fault && mode=="badK") f[1]=char(f.at(1)^1);
        if(fault && mode=="flip") f[17]=1;
        if(fault && mode=="slow") std::this_thread::sleep_for(310ms);
        emitBytes(f);
        if(!i && mode=="lateExtra"){
            std::this_thread::sleep_for(50ms);
            emitBytes(f);
        }
    }
}

static void run(const QString& mode,const QString& exe,Recorder& log) {
    IntentWire wire(exe,log,mode.toLatin1());
    const int pid=wire.pid();
    const int rounds=mode=="long"?60:mode=="split"?3:2;
    for(int i=0;i<rounds;++i){
        int tick=mode=="long" ? 1+2*i : 11+14*i;
        if(i && mode=="reuse") tick=11;
        if(i && mode=="lateExtra") std::this_thread::sleep_for(90ms);
        Projection row{i+1,tick,"fixture",true,.121};
        auto frame=deliveryFrame(row.packet(),tick+1,tick+1+(i && mode=="late"));
        int checks=0;
        auto attempt=[&]{
            return wire.exchange(frame,[&]{return !(i && mode=="audit");},
                [&]{++checks;return !(i && mode=="witness" && checks==2);});
        };
        const bool negative=i==1 && rounds==2;
        QElapsedTimer clock;
        clock.start();
        try {
            auto answer=attempt();
            if(negative) throw std::logic_error("invalid reply accepted");
            require(wire.pid()==pid && checks==2 &&
                    (answer==IntentWire::Reply::Propose)==(i%2==0),"wrong reply");
        } catch(const std::runtime_error& error) {
            if(!negative) throw;
            std::cout<<mode.toStdString()<<" "<<error.what()<<std::endl;
            static const QMap<QString,QStringList> expected{
                {"reuse",{"not due"}},{"late",{"not due"}},{"ack",{"probe ACK mismatch"}},
                {"audit",{"audit failed"}},{"witness",{"final witness failed"}},
                {"wrong",{"wrong round"}},{"invalid",{"bad choice"}},
                {"duplicate",{"unexpected stream state","inactive or unsolicited","bad confirmation"}},
                {"badK",{"bad confirmation"}},{"flip",{"bad confirmation"}},
                {"old",{"incomplete reply"}},{"disconnect",{"incomplete reply"}},
                {"slow",{"incomplete reply","round deadline"}},
                {"lateExtra",{"unexpected stream state","inactive or unsolicited","probe ACK mismatch"}}
            };
            require(expected.value(mode).contains(error.what()),"unexpected rejection reason");
            if(mode=="slow"){
                const auto ms=clock.elapsed();
                std::cout<<"deadline ms "<<ms<<std::endl;
                require(ms>=450 && ms<=600,"deadline not shared");
            }
            try { attempt(); } catch(const std::runtime_error& e){
                require(QString(e.what())=="sealed session","not sealed");
                return;
            }
            throw std::logic_error("reuse accepted");
        }
    }
    wire.close();
    std::cout<<mode.toStdString()<<" "<<rounds<<" OK"<<std::endl;
}

int main(int argc,char** argv) try {
    const QFileInfo self(argv[0]);
    if(argc==1) return child(self.fileName());
    if(argc!=2) return 2;
    const QString dir=argv[1];
    for(QString mode:{"split","long","reuse","late","ack","audit","witness","wrong","old",
                      "invalid","duplicate","badK","flip","disconnect","slow","lateExtra"}){
        const auto exe=dir+"/"+mode;
        require(QFile::copy(self.absoluteFilePath(),exe),"copy fixture");
        Recorder log(exe+".json");
        run(mode,exe,log);
    }
    return 0;
} catch(const std::exception& e){
    std::cerr<<e.what()<<std::endl;
    return 1;
}
