#pragma once
#include "private_observation_broker.hpp"
#include <sys/random.h>

namespace private_delivery {
// Single-threaded trusted diagnostic. No operation grants or world access.
// A finished round consumes its source. Any incomplete round seals the session.
class IntentWire final {
    Probe& peer; // One supervisor-owned peer and one wire for the whole session.
    bool sealed=false;
    int lastDispatch=-1;

    static QByteArray fresh() {
        QByteArray id(16, '\0');
        require(::getrandom(id.data(),16,GRND_NONBLOCK)==16,"round entropy unavailable");
        return id;
    }
    static int remaining(const QDeadlineTimer& deadline) {
        auto ms=deadline.remainingTime();
        require(ms>0,"round deadline");
        return int(ms);
    }
    QByteArray transfer(const QByteArray& request,int size,const QDeadlineTimer& deadline) {
        auto& p=peer.p;
        remaining(deadline);
        require(p.state()==QProcess::Running && !p.bytesAvailable(),"inactive or unsolicited");
        require(p.write(request)==request.size(),"write failed");
        while(p.bytesToWrite())
            require(p.waitForBytesWritten(remaining(deadline)),"write timeout");
        peer.arriving+=request;
        QByteArray reply;
        while(reply.size()<size){
            if(!p.bytesAvailable())
                require(p.waitForReadyRead(remaining(deadline)),"incomplete reply");
            auto chunk=p.read(size-reply.size());
            require(!chunk.isEmpty(),"empty reply");
            reply+=chunk;
        }
        remaining(deadline);
        require(!p.bytesAvailable() && p.state()==QProcess::Running,"unexpected stream state");
        peer.leaving+=reply;
        return reply;
    }
public:
    enum class Reply { Decline, Propose };
    explicit IntentWire(Probe& probe):peer(probe) {}
    IntentWire(const IntentWire&)=delete;
    IntentWire& operator=(const IntentWire&)=delete;
    int pid() const { return peer.pid(); }

    template<class Audit,class Witness,class OnProposal>
    Reply exchange(const QByteArray& frame,Audit audit,Witness witness,OnProposal onProposal) {
        require(!sealed,"sealed session");
        sealed=true;
        QDeadlineTimer deadline(500,Qt::PreciseTimer);
        require(frame.size()==10 && frame.startsWith(QByteArray("D\1",2)),"bad frame");
        QDataStream in(frame.mid(2));
        qint16 mm;
        quint16 acquired, ready, actual;
        in >> mm >> acquired >> ready >> actual;
        require(in.status()==QDataStream::Ok && mm>=-2000 && mm<=2000 &&
                acquired>lastDispatch && ready==acquired+1 && actual==ready &&
                actual<=lastTick,"not due");
        require(transfer(frame,10,deadline)==frame,"probe ACK mismatch");
        require(audit(),"audit failed");
        require(witness(),"witness failed");
        const auto id=fresh();
        const auto answer=transfer("Q"+id,18,deadline);
        require(answer.startsWith("A"+id),"wrong round");
        const auto choice=answer.at(17);
        require(choice==0 || choice==1,"bad choice");
        const auto fence=fresh()+choice;
        require(transfer("F"+fence,18,deadline)=="K"+fence,"bad confirmation");
        require(witness(),"final witness failed");
        remaining(deadline);
        lastDispatch=actual;
        // Transport is complete. Keep the wire sealed during the synchronous
        // handoff. An exception must not make this round retryable.
        if(choice==1) onProposal(id);
        sealed=false;
        return choice==1 ? Reply::Propose : Reply::Decline;
    }
    void close() {
        require(!sealed,"sealed session");
        sealed=true;
        peer.close();
    }
};
} // namespace private_delivery
