#pragma once
QString token(){return QUuid::createUuid().toString(QUuid::Id128);}
QString hashFile(QString path){
    QFile file(path);
    QCryptographicHash hash(QCryptographicHash::Sha256);
    if(!file.open(QFile::ReadOnly) || !hash.addData(&file))return {};
    return hash.result().toHex();
}
QJsonObject readJson(QString path){
    QFile f(path);
    if(!f.open(QFile::ReadOnly) || f.size()>16000000)throw std::runtime_error("Cannot read report");
    auto d=QJsonDocument::fromJson(f.readAll());
    if(!d.isObject())throw std::runtime_error("Invalid report");
    return d.object();
}
bool save(QString path,QJsonObject data){
    QFile f(path);
    auto bytes=QJsonDocument(data).toJson();
    return f.open(QFile::WriteOnly|QFile::NewOnly) && f.write(bytes)==bytes.size() && f.flush();
}
QLabel* label(QString text,QString style={}){
    auto l=new QLabel(text);l->setTextFormat(Qt::PlainText);l->setWordWrap(true);l->setStyleSheet(style);return l;
}
