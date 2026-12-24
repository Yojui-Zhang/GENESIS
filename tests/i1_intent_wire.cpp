#include "intent_wire.hpp"
#include <iostream>
#include <thread>
using namespace private_delivery;
using namespace std::chrono_literals;

// Each isolated test child selects only a fault mode via its executable name.
static int child(const QString& mode,const QString& dir) {
    std::cout.put('R').flush();
    char frame[10];
    if(!std::cin.read(frame,10)) return 2;
    if(mode=="ack") frame[0]='X';
    std::cout.write(frame,10);
    if(mode=="extra") std::cout.put('!');
    std::cout.flush();
    char query[17];
    if(!std::cin.read(query,17) || query[0]!='Q') return 3;
    if(mode=="disconnect") return 0;
    if(mode=="old") { std::cout.write("J\0\1",3); return 0; }
    QByteArray reply="A"+QByteArray(query+1,16);
    reply.append(char(mode=="decline" ? 0 : mode=="invalid" ? 2 : 1));
    if(mode=="wrong") reply[1]=char(reply.at(1)^1);
    if(mode=="duplicate") reply+=reply;
    if(mode=="replay"){
        // Only the bytes of a prior valid reply, supplied by the test harness.
        QFile old(dir+"/prior");
        if(!old.open(QIODevice::ReadOnly)) return 4;
        reply=old.readAll();
    }
    std::cout.write(reply.constData(),8).flush();
    if(mode=="timeout") std::this_thread::sleep_for(800ms);
    if(mode=="split") std::this_thread::sleep_for(20ms);
    std::cout.write(reply.constData()+8,reply.size()-8).flush();
    return 0;
}

int main(int argc,char** argv) try {
    const QFileInfo self(argv[0]);
    if(argc==1) return child(self.fileName(),self.absolutePath());
    if(argc!=2) return 2;
    const QString dir=argv[1];
    Recorder log(dir+"/transport.json");
    const QMap<QString,QString> cases{
        {"split","propose"},{"decline","decline"},{"ack","probe ACK mismatch"},
        {"audit","audit failed"},{"witness","witness failed"},{"early","not due"},
        {"extra","unsolicited bytes"},{"old","reply size"},{"wrong","wrong round"},
        {"invalid","bad choice"},{"duplicate","reply size"},{"disconnect","reply size"},
        {"timeout","reply deadline"},{"replay","wrong round"}
    };
    auto modes=cases.keys();
    modes.move(modes.indexOf("split"),0);
    for(const auto& mode:modes){
        const auto exe=dir+"/"+mode;
        require(QFile::copy(self.absoluteFilePath(),exe),"copy fixture");
        IntentWire wire(exe,log,mode.toLatin1());
        auto frame=QByteArray::fromHex("44010079000b000c000c");
        if(mode=="early") frame[9]=11;
        int checks=0;
        auto attempt=[&]{
            return wire.exchange(frame,[&]{return mode!="audit";},
                                [&]{++checks;return mode!="witness";});
        };
        QString status;
        try { status=attempt()==IntentWire::Reply::Propose ? "propose" : "decline"; }
        catch(const std::runtime_error& e){status=e.what();}
        std::cout<<mode.toStdString()<<" "<<status.toStdString()<<std::endl;
        require(status==cases.value(mode) || (mode=="extra" && status=="reply size"),"wrong result");
        if(mode=="split" || mode=="decline") require(checks==2,"witness count");
        bool sealed=false;
        try { attempt(); } catch(const std::runtime_error& e){sealed=QString(e.what())=="spent round";}
        require(sealed,"not sealed");
        if(mode=="split"){
            QFile f(dir+"/transport.json");
            require(f.open(QIODevice::ReadOnly),"trace read");
            auto receipt=QJsonDocument::fromJson(f.readAll()).array().last().toObject();
            auto prior=QByteArray::fromHex(receipt["output_hex"].toString().toLatin1()).right(18);
            QFile out(dir+"/prior");
            require(prior.size()==18 && out.open(QIODevice::WriteOnly|QIODevice::NewOnly) &&
                    out.write(prior)==18,"prior fixture");
        }
    }
    return 0;
} catch(const std::exception& e){
    std::cerr<<e.what()<<"\n";
    return 1;
}
