#pragma once
#include <QObject>
#include <QProcess>
#include <QTimer>
#include <QJsonDocument>
#include <QJsonObject>
#include <QSaveFile>
#include <QVariantMap>
#include <QStringList>
#include <QFileInfo>

// Cold host transport to existing GraphSession. Owns no graph/history/compiler.
class UiGraphBridge final : public QObject {
    Q_OBJECT
    Q_PROPERTY(QVariantMap snapshot READ snapshot NOTIFY changed)
    Q_PROPERTY(bool busy READ busy NOTIFY changed)
    Q_PROPERTY(QString message READ message NOTIFY changed)
    Q_PROPERTY(QString reason READ reason NOTIFY changed)
public:
    UiGraphBridge(QString worker,QString project,QString compiled,QString receipt,QObject *parent=nullptr)
        :QObject(parent),m_worker(std::move(worker)),m_project(std::move(project)),m_compiled(std::move(compiled)),m_receipt(std::move(receipt)) {
        m_timeout.setSingleShot(true);m_timeout.setInterval(90000);
        connect(&m_timeout,&QTimer::timeout,this,[this]{fail("GRAPH_WORKER_TIMEOUT");m_process.kill();});
        connect(&m_process,&QProcess::readyReadStandardError,this,[this]{m_process.readAllStandardError();});
        connect(&m_process,&QProcess::readyReadStandardOutput,this,[this]{
            m_output+=m_process.readAllStandardOutput();
            if(m_output.size()>2*1024*1024){fail("GRAPH_RESPONSE_BUDGET");m_process.kill();return;}
            const int end=m_output.indexOf('\n');if(end<0)return;
            const auto bytes=m_output.left(end);m_output.remove(0,end+1);
            QJsonParseError error;auto reply=QJsonDocument::fromJson(bytes,&error).object();
            if(error.error!=QJsonParseError::NoError||!reply["accepted"].isBool()||!reply["snapshot"].isObject()){fail("GRAPH_RESPONSE_INVALID");m_process.kill();return;}
            m_timeout.stop();m_busy=false;
            m_snapshot=reply["snapshot"].toObject().toVariantMap();m_reason=reply["reason"].toString();
            m_message=reply["accepted"].toBool()?(m_snapshot.value("draft").toMap().value("active").toBool()?"Черновик · эффект ещё не изменён":"Изменение принято"):"Не применено: "+m_reason;
            saveReceipt(reply);emit changed();
        });
        connect(&m_process,&QProcess::errorOccurred,this,[this](QProcess::ProcessError error){if(error==QProcess::FailedToStart)fail("GRAPH_WORKER_START_FAILED");});
        connect(&m_process,qOverload<int,QProcess::ExitStatus>(&QProcess::finished),this,[this](int code,QProcess::ExitStatus status){if(m_busy)fail("GRAPH_WORKER_EXIT_"+QString::number(code)+"_"+QString::number(int(status)));});
    }
    ~UiGraphBridge() override {m_timeout.stop();if(m_process.state()!=QProcess::NotRunning){m_process.kill();m_process.waitForFinished(1000);}}
    QVariantMap snapshot()const{return m_snapshot;}
    bool busy()const{return m_busy;}
    QString message()const{return m_message;}
    QString reason()const{return m_reason;}
    Q_INVOKABLE bool open(){if(!m_snapshot.isEmpty())return true;return request({{"action","open"}});}
    Q_INVOKABLE bool number(QString id,double value){return request({{"action","number"},{"node",id},{"value",value}});}
    Q_INVOKABLE bool move(QString id,double x,double y){return request({{"action","move"},{"node",id},{"x",x},{"y",y}});}
    Q_INVOKABLE bool link(QString from,QString to){return request({{"action","connect"},{"from",from},{"to",to}});}
    Q_INVOKABLE bool unlink(QString from,QString to){return request({{"action","disconnect"},{"from",from},{"to",to}});}
    Q_INVOKABLE bool action(QString name){if(!QStringList{"undo","redo","save","load","draft.begin","draft.apply","draft.cancel"}.contains(name))return false;return request({{"action",name}});}
    Q_INVOKABLE bool addNode(QString kind,double x=490,double y=550){return request({{"action","draft.add"},{"kind",kind},{"x",x},{"y",y}});}
    Q_INVOKABLE bool removeNode(QString id){return request({{"action","draft.remove"},{"node",id}});}
    Q_INVOKABLE bool unit(QString id,QString value){return request({{"action","unit"},{"node",id},{"unit",value}});}
    Q_INVOKABLE bool setNodeProperty(QString id,QString field,QVariant value){return request({{"action","property"},{"node",id},{"field",field},{"value",value}});}
    Q_INVOKABLE bool curve(QString id,QString operation,int index=-1){return request({{"action","curve"},{"node",id},{"operation",operation},{"index",index}});}
signals:void changed();
private:
    bool request(QVariantMap command){
        if(m_busy)return false;
        m_action=command.value("action").toString();
        if(m_process.state()==QProcess::NotRunning){
            if(command["action"]!="open"){fail("GRAPH_WORKER_LOST_REOPEN_REQUIRED");return false;}
            m_output.clear();m_process.setWorkingDirectory(QFileInfo(m_worker).absolutePath());m_process.setProgram("python");m_process.setArguments({m_worker,m_project,m_compiled});m_process.start();
        }
        command["revision"]=m_snapshot.value("state").toMap().value("revision").toInt();
        command["draft_revision"]=m_snapshot.value("draft").toMap().value("revision").toInt();
        m_busy=true;m_message="Проверка графа…";m_timeout.start();
        const auto bytes=QJsonDocument::fromVariant(command).toJson(QJsonDocument::Compact)+'\n';
        if(m_process.write(bytes)!=bytes.size()){fail("GRAPH_REQUEST_WRITE_FAILED");m_process.kill();return false;}
        emit changed();return true;
    }
    void saveReceipt(QJsonObject reply){
        reply["OWNER"]="UI_GRAPH_TRANSPORT";reply["ACTION_TAKEN"]="KEEP_CANONICAL_OWNER_TRUTH";
        QSaveFile file(m_receipt);auto bytes=QJsonDocument(reply).toJson();
        if(file.open(QIODevice::WriteOnly)&&file.write(bytes)==bytes.size())file.commit();
    }
    void fail(QString reason){m_timeout.stop();m_busy=false;m_reason=std::move(reason);m_message="Граф недоступен: "+m_reason;
        saveReceipt({{"accepted",false},{"REASON_CODE",m_reason},{"EXPECTED","BOUNDED_OWNER_RESPONSE"},{"ACTUAL","TRANSPORT_UNAVAILABLE"},{"INPUT_STATE",QJsonObject{{"action",m_action},{"revision",m_snapshot.value("state").toMap().value("revision").toInt()},{"last_compiled_sha256",m_snapshot.value("compiled_sha256").toString()}}},{"backend","HOST_STDIO_GRAPH_SESSION"}});emit changed();}
    QString m_worker,m_project,m_compiled,m_receipt,m_message="Откройте граф",m_reason,m_action;
    QProcess m_process;QTimer m_timeout;QByteArray m_output;QVariantMap m_snapshot;bool m_busy=false;
};
