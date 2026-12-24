#pragma once
#include "private_observation_broker.hpp"
#include <sys/random.h>

namespace private_delivery {
// Transport diagnostic only. No way to submit an action, persist a grant or
// resume a round. The terminal stream boundary is essential to this test.
class IntentWire final {
    Probe peer;
    bool spent=false;

    static QByteArray fresh() {
        QByteArray id(16, '\0');
        require(::getrandom(id.data(),16,GRND_NONBLOCK)==16,"round entropy unavailable");
        return id;
    }

public:
    enum class Reply { Decline, Propose };
    IntentWire(const QString& exe,Recorder& record,const QByteArray& session)
        :peer(exe,record,session) {}
    IntentWire(const IntentWire&)=delete;
    IntentWire& operator=(const IntentWire&)=delete;

    template<class Audit,class Witness>
    Reply exchange(const QByteArray& frame,Audit audit,Witness witness) {
        require(!spent,"spent round");
        spent=true;
        require(frame.size()==10 && frame.startsWith(QByteArray("D\1",2)) &&
                frame.mid(4)==QByteArray::fromHex("000b000c000c"),"not due");
        peer.deliver(frame); // exact echo and transport log
        require(audit(),"audit failed");
        require(witness(),"witness failed");
        auto& p=peer.p;
        require(!p.bytesAvailable(),"unsolicited bytes");
        const auto id=fresh();
        const auto query="Q"+id;
        QDeadlineTimer deadline(500,Qt::PreciseTimer);
        require(p.state()==QProcess::Running && p.write(query)==query.size(),"query write");
        peer.arriving+=query;
        p.closeWriteChannel();
        require(p.waitForFinished(int(deadline.remainingTime())) && !deadline.hasExpired(),
                "reply deadline");
        const auto answer=p.readAllStandardOutput();
        require(p.exitStatus()==QProcess::NormalExit && p.exitCode()==0 &&
                p.readAllStandardError().isEmpty(),"peer failure");
        require(answer.size()==18,"reply size");
        require(answer.startsWith("A"+id),"wrong round");
        require(answer.at(17)==0 || answer.at(17)==1,"bad choice");
        peer.leaving+=answer;
        require(witness(),"final witness failed");
        peer.close();
        return answer.at(17)==1 ? Reply::Propose : Reply::Decline;
    }
};
} // namespace private_delivery
