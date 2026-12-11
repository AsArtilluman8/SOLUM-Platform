#pragma once
// Cold authoring/presentation adapter. Semantics, validation, codec and execution remain
// SolumGameplayDocument/Program/Runtime. No Python worker, Java VM or world mirror.
#pragma push_macro("slots")
#pragma push_macro("signals")
#pragma push_macro("emit")
#undef slots
#undef signals
#undef emit
#include "../../apps/engine/src/main/cpp/creator/SolumGameplayDocument.h"
#include "../../apps/engine/src/main/cpp/creator/SolumCreatorEngineBindings.h"
#pragma pop_macro("emit")
#pragma pop_macro("signals")
#pragma pop_macro("slots")
#include <QObject>
#include <QVariantMap>
#include <QJsonDocument>
#include <QJsonObject>
#include <QJsonArray>
#include <QSaveFile>
#include <QFile>
#include <QFileInfo>
#include <QThread>
#include <QPointF>
#include <QRegularExpression>
#include <QCryptographicHash>
#include <QTimer>
#include <QElapsedTimer>
#include <QUuid>
#include <QGuiApplication>
#include <QJSValue>
#include <QClipboard>
#include <QMimeData>
#include <memory>
#include <limits>
#include <QJsonArray>

namespace ui_game = solum::creator::game;
class UiGameplayDocument final : public QObject {
    Q_OBJECT
    Q_PROPERTY(QVariantMap snapshot READ snapshot NOTIFY changed)
    Q_PROPERTY(bool busy READ busy CONSTANT)
    Q_PROPERTY(bool ready READ ready NOTIFY changed)
    Q_PROPERTY(QString message READ message NOTIFY changed)
    Q_PROPERTY(QString reason READ reason NOTIFY changed)
    Q_PROPERTY(bool previewActive READ previewActive NOTIFY changed)
    Q_PROPERTY(QVariantList previewProperties READ previewProperties NOTIFY changed)
public:
    // Cold prepared authoring save. Copies share immutable QByteArray storage;
    // there is no retained second Program/history or per-frame serialization.
    class PreparedDocument final {
    public:
        const QByteArray& authoring() const{return m_authoring;}
        const QByteArray& layout() const{return m_layout;}
        const QByteArray& executable() const{return m_executable;}
        const QString& documentId() const{return m_documentId;}
    private:
        friend class UiGameplayDocument;
        QString m_nonce,m_fingerprint,m_documentId;
        QByteArray m_authoring,m_layout,m_executable;
        quint64 m_serial=0;int m_revision=0;
    };
    explicit UiGameplayDocument(QString path,QObject* parent=nullptr,QString savedAuthoring={},QString savedLayout={})
        :QObject(parent),m_path(std::move(path)),m_savedAuthoringPath(std::move(savedAuthoring)),m_savedLayoutPath(std::move(savedLayout)) {
        ui_game::Graph graph;graph.id="Blueprint";
        graph.variables.push_back({"value",0.0,ui_game::Access::Public,false});
        ui_game::Function function;function.name="begin";
        ui_game::Node begin;begin.op=ui_game::Op::Sequence;begin.branches={1};
        function.nodes={begin,ui_game::Node{}};graph.functions.push_back(function);graph.events["BeginPlay"]="begin";
        m_program.graphs.push_back(graph);
        const bool authoring=!m_savedAuthoringPath.isEmpty()||QFile::exists(m_path+".authoring.json");
        if(authoring||QFile::exists(m_path)) {
            try {QFile file(authoring?(m_savedAuthoringPath.isEmpty()?m_path+".authoring.json":m_savedAuthoringPath):m_path);check(file.open(QIODevice::ReadOnly)&&file.size()<=131072,"GAME_UI_DOCUMENT_BUDGET");
                const auto raw=file.readAll().toStdString();
                m_program=authoring?ui_game::Document::decodeAuthoring(raw):ui_game::Document::decode(raw,ui_game::enginePureBindings());
                check(m_program.graphs.size()==1,"GAME_UI_SINGLE_DOCUMENT_REQUIRED");
                checkEditable(m_program);
                ensureIdentities(m_program,QString::fromStdString(raw));
                const bool layoutLoaded=loadLayout(raw);
                check(m_savedLayoutPath.isEmpty()||layoutLoaded,"GAME_UI_PROJECT_LAYOUT_INVALID");
            }catch(const std::exception& e){m_ready=false;fail(e);}
        }
        if(m_ready){ensureIdentities(m_program);ensurePositions(m_program);m_programPositions=m_positions;m_savedFingerprint=m_currentFingerprint=fingerprint();}
        m_previewTimer.setInterval(32);
        connect(&m_previewTimer,&QTimer::timeout,this,[this]{
            if(QGuiApplication::applicationState()!=Qt::ApplicationActive){stopObjectPreview();return;}
            const double dt=std::min(.1,double(m_previewClock.restart())/1000.0);advanceObjectPreview(dt);
        });
        connect(qGuiApp,&QGuiApplication::applicationStateChanged,this,[this](Qt::ApplicationState state){if(state!=Qt::ApplicationActive&&m_previewActive)stopObjectPreview();});
    }
    bool busy()const{return false;} bool ready()const{return m_ready;}
    bool dirty()const{return m_currentFingerprint!=m_savedFingerprint;}
    bool previewActive()const{return m_previewActive;}
    QVariantList previewProperties()const{
        QVariantList rows;if(!m_previewRuntime||m_previewActive)return rows;
        for(const auto& property:m_previewRuntime->instanceProperties(m_previewInstance)){
            auto object=valueJson(property.value);auto initial=valueJson(property.defaultValue);
            rows.push_back(QVariantMap{{"name",QString::fromStdString(property.name)},
                {"type",typeName(ui_game::type(property.value))},{"value",object["value"].toVariant()},
                {"defaultValue",initial["value"].toVariant()},{"overridden",property.overridden}});
        }return rows;
    }
    Q_INVOKABLE bool preparePreviewInstance(){return guarded([&]{
        check(!m_previewActive,"GAME_UI_PREVIEW_ACTIVE");
        auto fingerprint=ui_game::Document::encode(current(),ui_game::enginePureBindings());
        if(m_previewRuntime&&m_previewProgram==fingerprint)return;
        auto runtime=std::make_unique<ui_game::Runtime>(current(),ui_game::enginePureBindings());
        auto instance=runtime->create(current().graphs[0].id);
        m_previewRuntime=std::move(runtime);m_previewInstance=instance;m_previewProgram=std::move(fingerprint);
    });}
    Q_INVOKABLE bool configurePreviewInstance(QString name,QString raw,bool reset=false){return guarded([&]{
        check(m_previewRuntime&&!m_previewActive,"GAME_UI_PREVIEW_NOT_CONFIGURABLE");
        if(reset){auto receipt=m_previewRuntime->resetInstance(m_previewInstance,name.toStdString());check(receipt.accepted,receipt.reason.c_str());return;}
        auto properties=m_previewRuntime->instanceProperties(m_previewInstance);
        const auto found=std::find_if(properties.begin(),properties.end(),[&](const auto& p){return p.name==name.toStdString();});
        check(found!=properties.end(),"GAME_VARIABLE_NOT_INSTANCE_EDITABLE");
        auto value=valueJson(found->value);const auto kind=ui_game::type(found->value);
        check(raw.size()<=8192,"GAME_UI_VARIABLE_VALUE");
        if(kind==ui_game::Type::String||kind==ui_game::Type::Integer)value["value"]=raw;
        else {QJsonParseError error;auto data=QJsonDocument::fromJson(("["+raw+"]").toUtf8(),&error);check(error.error==QJsonParseError::NoError&&data.isArray()&&data.array().size()==1,"GAME_UI_VARIABLE_VALUE");value["value"]=data.array()[0];}
        auto document=solum::creator::parse(QJsonDocument(value).toJson(QJsonDocument::Compact).toStdString());
        auto receipt=m_previewRuntime->configureInstance(m_previewInstance,name.toStdString(),ui_game::Document::decodeValue(document));check(receipt.accepted,receipt.reason.c_str());
    });}
    Q_INVOKABLE bool startObjectPreview(QString output){
        if(!guarded([&]{check(!m_previewRuntime||m_previewProgram==ui_game::Document::encode(current(),ui_game::enginePureBindings()),"GAME_UI_PREVIEW_SOURCE_CHANGED");}))return false;
        if(!preparePreviewInstance())return false;
        return guarded([&]{
            const auto& graph=current().graphs[0];const auto index=ui_game::Program::variable(graph,output.toStdString());
            check(graph.variables[index].access==ui_game::Access::Public&&ui_game::type(graph.variables[index].initial)==ui_game::Type::Float,"GAME_UI_PREVIEW_OUTPUT_FLOAT_PUBLIC");
            auto receipt=m_previewRuntime->start(m_previewInstance);
            if(!receipt.accepted){m_previewRuntime.reset();m_previewProgram.clear();check(false,receipt.reason.c_str());}
            m_previewOutput=output.toStdString();m_previewActive=true;m_previewClock.start();m_previewTimer.start();
            emit previewValue(std::get<double>(m_previewRuntime->readPublic(m_previewInstance,m_previewOutput)));
        });
    }
    Q_INVOKABLE bool advanceObjectPreview(double seconds){
        if(!m_previewActive)return false;
        try {auto receipt=m_previewRuntime->tick(m_previewInstance,seconds);check(receipt.accepted,receipt.reason.c_str());
            emit previewValue(std::get<double>(m_previewRuntime->readPublic(m_previewInstance,m_previewOutput)));return true;
        }catch(const std::exception& error){fail(error);stopObjectPreview();return false;}
    }
    Q_INVOKABLE void stopObjectPreview(){
        const bool active=m_previewActive;m_previewTimer.stop();m_previewActive=false;
        if(m_previewRuntime){if(active)m_previewRuntime->stop(m_previewInstance);m_previewRuntime->destroy(m_previewInstance);m_previewRuntime.reset();}
        m_previewProgram.clear();if(active){emit changed();emit previewFinished();}
    }
    void markUnsaved(){m_savedFingerprint.clear();emit changed();}
    // Sticky host policy: fresh assets in a project must join the enclosing
    // checkpoint too, not bypass it merely because they have no saved blob yet.
    void requireProjectSave(){check(QThread::currentThread()==thread(),"GAME_UI_SAVE_WRONG_THREAD");m_projectManaged=true;}
    PreparedDocument prepareDocument(bool includeExecutable=false){
        check(QThread::currentThread()==thread(),"GAME_UI_SAVE_WRONG_THREAD");
        check(m_ready&&!m_previewActive,"GAME_UI_SAVE_NOT_READY");
        check(m_preparedSerial<std::numeric_limits<quint64>::max(),"GAME_UI_SAVE_SERIAL_EXHAUSTED");
        PreparedDocument result;result.m_nonce=m_ownerNonce;result.m_revision=m_revision;
        result.m_fingerprint=fingerprint();result.m_documentId=QString::fromStdString(current().graphs.at(0).authoringId);
        const auto raw=ui_game::Document::encodeAuthoring(current());
        check(raw.size()<=131072,"GAME_UI_DOCUMENT_BUDGET");
        result.m_authoring=QByteArray::fromStdString(raw);result.m_layout=layoutBytes(raw);
        // An unfinished graph is still a valid authoring save, never a runtime
        // admission. Do not copy an old executable cache into a project commit.
        if(includeExecutable)try{result.m_executable=QByteArray::fromStdString(ui_game::Document::encode(current(),ui_game::enginePureBindings()));}
            catch(const solum::creator::ContractError&){}
        check(result.m_executable.size()<=131072,"GAME_UI_DOCUMENT_BUDGET");
        result.m_serial=++m_preparedSerial;return result;
    }
    bool preparedCurrent(const PreparedDocument& value)const{
        return QThread::currentThread()==thread()&&m_ready&&!m_previewActive&&value.m_nonce==m_ownerNonce&&value.m_serial>=m_acknowledgedSerial
            &&value.m_revision==m_revision&&value.m_fingerprint==fingerprint();
    }
    // Host capability paths only, not QML-callable. A coordinator must publish
    // its manifest BEFORE invoking this ack. Exact durable files become the
    // reload/discard anchor, even when they are immutable project blobs.
    void validatePreparedDocument(const PreparedDocument& value,const QString& authoringPath,const QString& layoutPath)const{
        check(QThread::currentThread()==thread(),"GAME_UI_SAVE_WRONG_THREAD");
        check(m_ready&&!m_previewActive,"GAME_UI_SAVE_NOT_READY");
        check(value.m_nonce==m_ownerNonce&&value.m_serial>=m_acknowledgedSerial,"GAME_UI_SAVE_FOREIGN_OR_SUPERSEDED");
        check(repeatedSave(value,authoringPath,layoutPath)||preparedCurrent(value),"GAME_UI_SAVE_STALE");
        check(savedBytes(authoringPath)==value.m_authoring&&savedBytes(layoutPath)==value.m_layout,"GAME_UI_SAVE_BYTES_MISMATCH");
    }
    void acknowledgePreparedDocument(const PreparedDocument& value,const QString& authoringPath,const QString& layoutPath){
        validatePreparedDocument(value,authoringPath,layoutPath);
        if(repeatedSave(value,authoringPath,layoutPath))return;
        if(m_editing){m_program=m_draft;m_captions=m_draftCaptions;m_editing=false;}
        m_programPositions=m_positions;m_savedFingerprint=value.m_fingerprint;m_currentFingerprint=m_savedFingerprint;
        m_savedAuthoringPath=authoringPath;m_savedLayoutPath=layoutPath;m_acknowledgedSerial=value.m_serial;
        emit changed();
    }
    bool reloadSaved(){
        if(m_previewActive){m_reason="GAME_UI_PREVIEW_ACTIVE";emit changed();return false;}
        UiGameplayDocument replacement(m_path,nullptr,m_savedAuthoringPath,m_savedLayoutPath);
        if(!replacement.ready()){m_reason=replacement.reason();m_message=replacement.message();emit changed();return false;}
        m_program=std::move(replacement.m_program);m_draft={};m_editing=false;m_function=0;m_undo.clear();m_redo.clear();
        m_previewRuntime.reset();m_previewProgram.clear();
        m_positions=std::move(replacement.m_positions);m_programPositions=m_positions;
        m_captions=std::move(replacement.m_captions);m_draftCaptions.clear();
        m_currentFingerprint=fingerprint();m_savedFingerprint=m_currentFingerprint;m_reason.clear();m_message.clear();++m_revision;emit changed();return true;
    }
    QString message()const{return m_message;} QString reason()const{return m_reason;}
    Q_INVOKABLE bool open(){emit changed();return m_ready;}
    QVariantMap snapshot() const {
        if(!m_ready)return {{"domain","GAME"},{"owner","SolumGameplayDocument"},{"nodes",QVariantList{}}};
        const auto& program=current();const auto& graph=program.graphs.at(0);const auto& f=graph.functions.at(m_function);
        QVariantList nodes,links,catalogue,functions,events,structureFunctions,variables;QVariantMap labels{
            {"BeginPlay","Начало игры"},{"Number","Дробное число"},{"Integer","Целое число"},{"Boolean","Логическое значение"},{"String","Строка"},{"Vector","Вектор"},{"Transform","Трансформация"},
            {"Add","Сложить"},{"Subtract","Вычесть"},{"Multiply","Умножить"},{"Less","Меньше"},
            {"Equal","Равно"},{"Branch","Условие"},{"Sequence","Последовательно"},
            {"Read","Получить переменную"},{"Write","Задать переменную"},{"Call","Вызвать функцию"},{"Return","Вернуть результат"},{"End","Завершить"}};
        const QMap<QString,QVariantList> aliases{{"Number",{"float","constant","константа"}},{"Integer",{"int","integer"}},{"Boolean",{"bool","boolean"}},{"Read",{"get"}},{"Write",{"set"}},{"Branch",{"if"}}};
        for(const auto& kind:{"Number","Integer","Boolean","String","Vector","Transform","Add","Subtract","Multiply","Less","Equal","Branch","Sequence","End"})
            catalogue.push_back(QVariantMap{{"kind",kind},{"label",labels[kind]},{"aliases",aliases.value(kind)},{"creatable",true}});
        catalogue.push_back(QVariantMap{{"kind","Return"},{"label",labels["Return"]},{"aliases",QVariantList{"return","результат","возврат"}},{"category","function"},{"creatable",true}});
        for(const auto& variable:graph.variables)for(const auto& kind:{"Read","Write"})catalogue.push_back(QVariantMap{
            {"kind",kind},{"target",QString::fromStdString(variable.name)},{"label",labels[kind].toString()+" · "+QString::fromStdString(variable.name)},
            {"aliases",QVariantList{QString::fromStdString(variable.name),kind==QString("Read")?"get":"set",typeName(ui_game::type(variable.initial))}},{"category","variable"},{"creatable",true}});
        for(const auto& event:graph.events)events.push_back(QVariantMap{{"name",QString::fromStdString(event.first)},{"function",QString::fromStdString(event.second)},{"label",event.first=="BeginPlay"?QString::fromUtf8("Начало игры"):QString::fromStdString(event.first)}});
        for(const auto& fn:graph.functions){
            const auto name=QString::fromStdString(fn.name);functions.push_back(name);bool isEvent=false;
            for(const auto& event:graph.events)isEvent|=event.second==fn.name;
            if(!isEvent)structureFunctions.push_back(name);
            if(fn.name!=f.name)catalogue.push_back(QVariantMap{{"kind","Call"},{"target",name},{"label",name},{"category","function"},{"creatable",true}});
        }
        for(const auto& variable:graph.variables){
            QVariant initial=std::visit([](const auto& v)->QVariant {
                using T=std::decay_t<decltype(v)>;
                if constexpr(std::is_same_v<T,double>||std::is_same_v<T,bool>)return v;
                else if constexpr(std::is_same_v<T,int64_t>)return QString::number(qlonglong(v)); // No JS double truncation in the editor.
                else if constexpr(std::is_same_v<T,std::string>)return QString::fromStdString(v);
                else {QVariantList parts;if constexpr(std::is_same_v<T,ui_game::Vector>){for(double x:v.xyz)parts.push_back(x);}else{for(double x:v.trs)parts.push_back(x);}return parts;}
            },variable.initial);
            variables.push_back(QVariantMap{{"name",QString::fromStdString(variable.name)},{"type",typeName(ui_game::type(variable.initial))},
                {"initial",initial},{"public",variable.access==ui_game::Access::Public},{"exposed",variable.instanceEditable}});
        }
        for(std::size_t i=0;i<f.nodes.size();++i){const auto& n=f.nodes[i];const auto id=nodeId(f,i);
            const auto position=m_positions.value(functionKey()+":"+id,QPointF(50+(i%3)*255,70+(i/3)*200)).toPointF();
            auto kind=kindFor(n);if(i==0&&f.name=="begin"&&n.op==ui_game::Op::Sequence)kind="BeginPlay";
            QVariantList pins;auto pin=[&](QString suffix,QString name,bool output,int row,QString type){
                pins.push_back(QVariantMap{{"id",id+":"+suffix},{"name",name},{"output",output},{"row",row},{"types",QVariantList{type}},{"connected",false}});};
            if(i>0)pin("exec.in","",false,0,"exec");
            if(i==0)for(std::size_t a=0;a<f.inputs.size();++a)pin("input."+QString::number(a),"Аргумент "+QString::number(a+1),true,int(a)+1,typeName(f.inputs[a]));
            if(n.op==ui_game::Op::Branch||n.op==ui_game::Op::Sequence){
                for(std::size_t b=0;b<n.branches.size();++b){pin("exec."+QString::number(b),n.op==ui_game::Op::Branch?(b?"Нет":"Да"):QString::number(b+1),true,int(b),"exec");
                    if(n.branches[b]!=ui_game::End)links.push_back(QVariantMap{{"from",id+":exec."+QString::number(b)},{"to",nodeId(f,n.branches[b])+":exec.in"}});}
            }else if(n.op!=ui_game::Op::EndPath&&n.op!=ui_game::Op::Return){pin("exec.next","",true,0,"exec");
                if(n.next!=ui_game::End)links.push_back(QVariantMap{{"from",id+":exec.next"},{"to",nodeId(f,n.next)+":exec.in"}});}
            for(std::size_t a=0;a<n.args.size();++a){QString t=typeName(inputType(graph,f,n,a));
                pin("arg."+QString::number(a),QString::number(a+1),false,int(a)+1,t);
                if(n.args[a]<f.inputs.size())links.push_back(QVariantMap{{"from",nodeId(f,0)+":input."+QString::number(n.args[a])},{"to",id+":arg."+QString::number(a)}});
                else if(n.args[a]!=ui_game::End)for(std::size_t p=0;p<f.nodes.size();++p)
                    if(f.nodes[p].out==n.args[a]){links.push_back(QVariantMap{{"from",nodeId(f,p)+":value"},{"to",id+":arg."+QString::number(a)}});break;}}
            if(n.out<f.registers.size())pin("value","Значение",true,int(std::max(n.args.size(),n.branches.size()))+1,typeName(f.registers[n.out]));
            const auto caption=(m_editing?m_draftCaptions:m_captions).value(functionKey()+":"+id).toString();
            QVariantMap params,values{{id+":caption",caption}};
            QVariantList schema{QVariantMap{{"id",id+":caption"},{"field","caption"},{"label","Название узла"},{"type","text"}}};
            if(n.op==ui_game::Op::Sequence&&i>0){schema.push_back(QVariantMap{{"id",id+":outputs"},{"field","outputs"},{"label","Выходы"},{"type","number"},{"min",1},{"max",16},{"step",1},{"presentations",QVariantList{"number"}}});values[id+":outputs"]=int(n.branches.size());}
            if(n.op==ui_game::Op::Constant){
                if(auto value=std::get_if<double>(&n.literal)){params["value"]=*value;params["unit"]="unitless";
                    schema.push_back(QVariantMap{{"id",id+":literal"},{"field","literal"},{"label","Значение"},{"type","number"},{"min",-1000000},{"max",1000000},{"presentations",QVariantList{"number"}}});values[id+":literal"]=*value;}
                else if(auto value=std::get_if<bool>(&n.literal)){schema.push_back(QVariantMap{{"id",id+":literal"},{"field","literal"},{"label","Значение"},{"type","bool"}});values[id+":literal"]=*value;}
                else if(auto value=std::get_if<int64_t>(&n.literal)){schema.push_back(QVariantMap{{"id",id+":literal"},{"field","literal"},{"label","Integer"},{"type","text"}});values[id+":literal"]=QString::number(qlonglong(*value));}
                else if(auto value=std::get_if<std::string>(&n.literal)){schema.push_back(QVariantMap{{"id",id+":literal"},{"field","literal"},{"label","Строка"},{"type","text"}});values[id+":literal"]=QString::fromStdString(*value);}
                else if(auto value=std::get_if<ui_game::Vector>(&n.literal)){schema.push_back(QVariantMap{{"id",id+":literal"},{"field","literal"},{"label","Вектор"},{"type","vector3"}});values[id+":literal"]=QVariantList{value->xyz[0],value->xyz[1],value->xyz[2]};}
                else if(auto value=std::get_if<ui_game::Transform>(&n.literal)){
                    for(const auto& field:{"translation","rotation","scale"}){const bool rotation=field==QString("rotation");const int offset=field==QString("translation")?0:rotation?3:7;const int count=rotation?4:3;QVariantList parts;for(int j=0;j<count;++j)parts.push_back(value->trs[offset+j]);
                        schema.push_back(QVariantMap{{"id",id+":"+field},{"field",field},{"label",field==QString("translation")?"Положение · м":rotation?"Вращение · xyzw":"Масштаб"},{"type",rotation?"text":"vector3"}});
                        values[id+":"+field]=rotation?QVariant(QString::fromUtf8(QJsonDocument(QJsonArray::fromVariantList(parts)).toJson(QJsonDocument::Compact))):QVariant(parts);
                    }
                }
            }
            if(n.op==ui_game::Op::Read||n.op==ui_game::Op::Write){QVariantList choices;
                for(const auto& variable:graph.variables)choices.push_back(QVariantMap{{"id",QString::fromStdString(variable.name)},{"label",QString::fromStdString(variable.name)}});
                schema.push_back(QVariantMap{{"id",id+":name"},{"field","name"},{"label","Переменная"},{"type","enum"},{"choices",choices}});values[id+":name"]=QString::fromStdString(n.name);}
            if(n.op==ui_game::Op::Call){QVariantList choices;
                for(const auto& fn:graph.functions)if(fn.name!=f.name)choices.push_back(QVariantMap{{"id",QString::fromStdString(fn.name)},{"label",QString::fromStdString(fn.name)}});
                schema.push_back(QVariantMap{{"id",id+":name"},{"field","name"},{"label","Функция"},{"type","enum"},{"choices",choices}});values[id+":name"]=QString::fromStdString(n.name);
            }
            QString entryRole,displayCaption=caption;
            if(i==0){entryRole="function";QString title=QString::fromStdString(f.name);for(const auto& event:graph.events)if(event.second==f.name){entryRole="event";title=event.first=="BeginPlay"?QString::fromUtf8("Начало игры"):QString::fromStdString(event.first);break;}if(displayCaption.isEmpty())displayCaption=title;}
            nodes.push_back(QVariantMap{{"id",id},{"runtimeSlot",int(i)},{"kind",kind},{"caption",displayCaption},{"entryRole",entryRole},{"x",position.x()},{"y",position.y()},{"params",params},{"pins",pins},{"property_schema",schema},{"property_values",values}});
        }
        for(auto& value:nodes){auto node=value.toMap();auto pins=node["pins"].toList();for(auto& value:pins){auto pin=value.toMap();
            for(const auto& link:links){const auto l=link.toMap();if(l["from"]==pin["id"]||l["to"]==pin["id"])pin["connected"]=true;}value=pin;}node["pins"]=pins;value=node;}
        return {{"owner","SolumGameplayDocument"},{"domain","GAME"},{"title",QString::fromStdString(graph.id)+" / "+QString::fromStdString(f.name)},
            {"activeFunction",QString::fromStdString(f.name)},{"graphId",functionKey()},{"documentId",QString::fromStdString(graph.authoringId)},
            {"functionIds",[&]{QVariantMap ids;for(const auto& fn:graph.functions)ids[QString::fromStdString(fn.name)]=QString::fromStdString(fn.authoringId);return ids;}()},
            {"functionInputs",[&]{QVariantList list;for(auto t:f.inputs)list.push_back(typeName(t));return list;}()},
            {"functionOutput",f.output?typeName(*f.output):QString()},
            {"labels",labels},{"functions",functions},{"events",events},{"structureFunctions",structureFunctions},{"variables",variables},{"dirty",m_currentFingerprint!=m_savedFingerprint},{"nodes",nodes},{"links",links},{"catalogue",catalogue},
            {"state",QVariantMap{{"revision",m_revision},{"undo_depth",int(m_undo.size())},{"redo_depth",int(m_redo.size())}}},
            {"draft",QVariantMap{{"active",m_editing},{"revision",m_revision}}},{"units",QVariantList{"unitless"}}};
    }
    Q_INVOKABLE bool action(QString name){return guarded([&]{
        check(!m_previewActive,"GAME_UI_PREVIEW_ACTIVE");
        if(name=="draft.begin"){if(!m_editing){m_draft=m_program;m_draftCaptions=m_captions;m_editing=true;}}
        else if(name=="draft.cancel"){m_editing=false;m_positions=m_programPositions;m_function=std::min(m_function,m_program.graphs[0].functions.size()-1);}
        else if(name=="draft.apply"){check(m_editing,"GAME_UI_NO_DRAFT");auto raw=ui_game::Document::encode(m_draft,ui_game::enginePureBindings());check(raw.size()<=131072,"GAME_UI_DOCUMENT_BUDGET");m_program=m_draft;m_captions=m_draftCaptions;m_programPositions=m_positions;m_editing=false;}
        else if(name=="undo"||name=="redo"){auto& from=name=="undo"?m_undo:m_redo;auto& to=name=="undo"?m_redo:m_undo;check(!from.empty(),"GAME_UI_HISTORY_EMPTY");push(to,current());m_draft=from.back().program;m_draftCaptions=from.back().captions;m_function=from.back().function;m_positions=from.back().positions;from.pop_back();m_editing=true;m_function=std::min(m_function,m_draft.graphs[0].functions.size()-1);}
        else if(name=="save"){
            check(!m_projectManaged&&(m_savedAuthoringPath.isEmpty()||m_savedAuthoringPath==m_path+".authoring.json"),"GAME_UI_PROJECT_SAVE_REQUIRED");
            const auto prepared=prepareDocument(true);
            writeSavedBytes(m_path+".authoring.json",prepared.authoring(),"GAME_UI_SAVE_COMMIT");
            writeSavedBytes(m_path+".layout.json",prepared.layout(),"GAME_UI_LAYOUT_SAVE_DOCUMENT_RETAINED");
            // Compiled cache is never accepted in lieu of the editable source.
            // Preserve the previous strict artifact when the new graph is incomplete.
            if(!prepared.executable().isEmpty())writeSavedBytes(m_path,prepared.executable(),"GAME_UI_COMPILED_SAVE_FAILED");
            acknowledgePreparedDocument(prepared,m_path+".authoring.json",m_path+".layout.json");
        }
        else if(name=="preview"){ui_game::Runtime runtime(current(),ui_game::enginePureBindings());auto instance=runtime.create(current().graphs[0].id);auto result=runtime.start(instance);check(result.accepted,result.reason.c_str());}
        else throw solum::creator::ContractError("GAME_UI_ACTION_UNKNOWN");
        m_message=name=="preview"?"Проверка C++ выполнена (без игровой сцены)":name=="save"?"Граф сохранён":"";
    });}
    Q_INVOKABLE bool addNode(QString kind,double x,double y,QString binding={}){return edit([&]{
        const auto id=appendNode(m_draft,m_function,kind,x,y,binding);m_positions[functionKey()+":"+id]=QPointF(x,y);
    });}
    Q_INVOKABLE bool link(QString from,QString to){return edit([&]{connectPins(m_draft,m_function,from,to);});}
    Q_INVOKABLE QVariantList connectionCatalogue(QString anchor)const{
        QVariantList rows;for(const auto& item:snapshot().value("catalogue").toList()){
            auto row=item.toMap();try{auto program=current();const auto id=appendNode(program,m_function,row["kind"].toString(),0,0,row["target"].toString());
                compatiblePin(program,m_function,anchor,id);rows.push_back(row);
            }catch(const solum::creator::ContractError&){}
        }return rows;
    }
    Q_INVOKABLE bool addConnectedNode(QString anchor,QString kind,double x,double y,QString binding={}){return edit([&]{
        const auto id=appendNode(m_draft,m_function,kind,x,y,binding);
        const auto peer=compatiblePin(m_draft,m_function,anchor,id);
        if(isOutputPin(anchor))connectPins(m_draft,m_function,anchor,peer);else connectPins(m_draft,m_function,peer,anchor);
        m_positions[functionKey()+":"+id]=QPointF(x,y);
    });}
    Q_INVOKABLE bool unlink(QString from,QString to){return edit([&]{auto& f=draftFunction();auto a=pinIndex(from,f),b=pinIndex(to,f);auto out=from.section(':',1),in=to.section(':',1);
        if(in=="exec.in"){if(out=="exec.next"){check(f.nodes[a].next==b,"GAME_UI_LINK_STALE");f.nodes[a].next=ui_game::End;}else{auto i=suffix(out);check(i<f.nodes[a].branches.size()&&f.nodes[a].branches[i]==b,"GAME_UI_LINK_STALE");f.nodes[a].branches[i]=ui_game::End;}}
        else{auto i=suffix(in);check(i<f.nodes[b].args.size()&&f.nodes[b].args[i]==outputSlot(from,f),"GAME_UI_LINK_STALE");f.nodes[b].args[i]=ui_game::End;}
    });}
    Q_INVOKABLE bool move(QString id,double x,double y){return edit([&]{check(std::isfinite(x)&&std::isfinite(y)&&std::abs(x)<=100000&&std::abs(y)<=100000,"GAME_UI_POSITION_BUDGET");pinIndex(id+":exec.in",current().graphs[0].functions[m_function]);m_positions[functionKey()+":"+id]=QPointF(x,y);});}
    Q_INVOKABLE bool number(QString id,double value){return setNodeProperty(id,"literal",value);}
    Q_INVOKABLE bool setNodeProperty(QString id,QString field,QVariant value){return edit([&]{auto& f=draftFunction();auto& n=f.nodes[pinIndex(id+":exec.in",f)];
        if(field=="caption"){
            check(value.metaType().id()==QMetaType::QString,"GAME_UI_CAPTION_TYPE");auto caption=value.toString().trimmed();
            check(caption.size()<=64&&!caption.contains(QRegularExpression("[\\x00-\\x1f\\x7f]")),"GAME_UI_CAPTION_BUDGET");
            m_draftCaptions[functionKey()+":"+id]=caption;
        }
        else if(field=="outputs"&&n.op==ui_game::Op::Sequence&&pinIndex(id+":exec.in",f)>0){bool ok=false;double count=value.toDouble(&ok);check(ok&&std::isfinite(count)&&std::trunc(count)==count&&count>=1&&count<=16,"GAME_UI_OUTPUT_COUNT");for(std::size_t i=std::size_t(count);i<n.branches.size();++i)check(n.branches[i]==ui_game::End,"GAME_UI_OUTPUT_IN_USE");n.branches.resize(std::size_t(count),ui_game::End);}
        else if(field=="literal"){
            check(n.op==ui_game::Op::Constant,"GAME_UI_PROPERTY_UNKNOWN");
            if(std::holds_alternative<bool>(n.literal)){check(value.metaType().id()==QMetaType::Bool,"GAME_UI_BOOLEAN_TYPE");n.literal=value.toBool();}
            else if(std::holds_alternative<int64_t>(n.literal)){bool ok=false;int64_t v;
                if(value.metaType().id()==QMetaType::QString)v=value.toString().toLongLong(&ok);
                else{double number=value.toDouble(&ok);check(ok&&std::isfinite(number)&&std::trunc(number)==number&&std::abs(number)<=9007199254740991.0,"GAME_UI_INTEGER_TYPE");v=int64_t(number);}
                check(ok,"GAME_UI_INTEGER_TYPE");n.literal=v;
            }else if(std::holds_alternative<std::string>(n.literal)){check(value.metaType().id()==QMetaType::QString,"GAME_UI_LITERAL_TYPE");auto text=value.toString();check(text.size()<=4096,"GAME_UI_LITERAL_BUDGET");n.literal=text.toStdString();}
            else if(std::holds_alternative<ui_game::Vector>(n.literal)){auto list=numericParts(value,3);n.literal=ui_game::Vector{{list[0],list[1],list[2]}};}
            else{bool ok=false;double v=value.toDouble(&ok);check(ok&&std::isfinite(v)&&std::abs(v)<=1000000,"GAME_UI_NUMBER_RANGE");n.literal=v;}
            ui_game::validate(n.literal);
        }else if((field=="translation"||field=="rotation"||field=="scale")&&std::holds_alternative<ui_game::Transform>(n.literal)){
            auto transform=std::get<ui_game::Transform>(n.literal);const int offset=field=="translation"?0:field=="rotation"?3:7,count=field=="rotation"?4:3;
            const auto parts=numericParts(value,count);for(int j=0;j<count;++j)transform.trs[offset+j]=parts[j];ui_game::validate(transform);n.literal=transform;
        }
        else if(field=="name"&&(n.op==ui_game::Op::Read||n.op==ui_game::Op::Write)){auto index=ui_game::Program::variable(m_draft.graphs[0],value.toString().toStdString());n.name=value.toString().toStdString();if(n.out<f.registers.size())f.registers[n.out]=ui_game::type(m_draft.graphs[0].variables[index].initial);}
        else if(field=="name"&&n.op==ui_game::Op::Call){const auto& graph=m_draft.graphs[0];const auto& fn=ui_game::Program::function(graph,value.toString().toStdString());const auto& old=ui_game::Program::function(graph,n.name);check(fn.name!=f.name&&fn.inputs==old.inputs&&fn.output==old.output,"GAME_UI_CALL_SIGNATURE_INCOMPATIBLE");n.name=fn.name;}
        else throw solum::creator::ContractError("GAME_UI_PROPERTY_UNKNOWN");
    });}
    Q_INVOKABLE bool removeNode(QString id){return removeNodes(QVariantList{id});}
    Q_INVOKABLE bool removeNodes(QVariantList ids){return edit([&]{
        auto& f=draftFunction();auto indices=selectionIndices(ids,f);
        check(!indices.count(0),"GAME_UI_ENTRY_PROTECTED");
        std::set<std::size_t> outputs;for(auto i:indices)if(f.nodes[i].out!=ui_game::End)outputs.insert(f.nodes[i].out);
        std::vector<std::size_t> remap(f.nodes.size(),ui_game::End);std::vector<ui_game::Node> kept;
        for(std::size_t i=0;i<f.nodes.size();++i)if(!indices.count(i)){remap[i]=kept.size();kept.push_back(f.nodes[i]);}
        auto edge=[&](std::size_t& i){if(i!=ui_game::End)i=remap.at(i);};
        for(auto& n:kept){edge(n.next);for(auto& i:n.branches)edge(i);for(auto& i:n.args)if(outputs.count(i))i=ui_game::End;if(outputs.count(n.receiver))n.receiver=ui_game::End;}
        for(auto i:indices){auto key=functionKey()+":"+nodeId(f,i);m_positions.remove(key);m_draftCaptions.remove(key);}
        f.nodes=std::move(kept);
    });}
    Q_INVOKABLE bool moveNodes(QVariantList rows){return edit([&]{
        check(!rows.empty()&&rows.size()<=128,"GAME_UI_SELECTION_BUDGET");std::set<QString> ids;
        for(const auto& item:rows){auto row=item.toMap();auto id=row["id"].toString();pinIndex(id+":exec.in",draftFunction());check(ids.insert(id).second,"GAME_UI_SELECTION_DUPLICATE");
            bool xok=false,yok=false;double x=row["x"].toDouble(&xok),y=row["y"].toDouble(&yok);
            check(xok&&yok&&std::isfinite(x)&&std::isfinite(y)&&std::abs(x)<=100000&&std::abs(y)<=100000,"GAME_UI_POSITION_BUDGET");
            m_positions[functionKey()+":"+id]=QPointF(x,y);
        }
    });}
    Q_INVOKABLE bool copyNodes(QVariantList ids){
        try{const auto& f=current().graphs[0].functions[m_function];auto selected=selectionIndices(ids,f);check(!selected.count(0),"GAME_UI_ENTRY_PROTECTED");
            QJsonArray nodes;for(auto i:selected)nodes.push_back(nodeId(f,i));QJsonObject positions;
            for(auto i:selected){auto p=m_positions.value(functionKey()+":"+nodeId(f,i),QPointF(50+(i%3)*255,70+(i/3)*200)).toPointF();positions[nodeId(f,i)]=QJsonArray{p.x(),p.y()};}
            const auto data=QJsonDocument(QJsonObject{{"schema","solum.gameplay.clipboard/v1"},{"program",QString::fromStdString(ui_game::Document::encodeAuthoring(current()))},{"function",int(m_function)},{"nodes",nodes},{"positions",positions},{"captions",QJsonObject::fromVariantMap(m_editing?m_draftCaptions:m_captions)}}).toJson(QJsonDocument::Compact);
            check(data.size()<=131072,"GAME_UI_CLIPBOARD_BUDGET");auto* mime=new QMimeData;mime->setData("application/x-solum-gameplay-nodes",data);QGuiApplication::clipboard()->setMimeData(mime);return true;
        }catch(const std::exception& error){fail(error);emit changed();return false;}
    }
    Q_INVOKABLE bool pasteNodes(double x,double y){return edit([&]{
        check(std::isfinite(x)&&std::isfinite(y),"GAME_UI_POSITION_BUDGET");
        const auto* mime=QGuiApplication::clipboard()->mimeData();check(mime,"GAME_UI_CLIPBOARD_EMPTY");const auto data=mime->data("application/x-solum-gameplay-nodes");check(!data.isEmpty()&&data.size()<=131072,"GAME_UI_CLIPBOARD_BUDGET");
        const auto object=QJsonDocument::fromJson(data).object();check(object["schema"]=="solum.gameplay.clipboard/v1","GAME_UI_CLIPBOARD_SCHEMA");
        const auto source=ui_game::Document::decodeAuthoring(object["program"].toString().toStdString());check(source.graphs.size()==1,"GAME_UI_SINGLE_DOCUMENT_REQUIRED");checkEditable(source);
        const int index=object["function"].toInt(-1);check(index>=0&&std::size_t(index)<source.graphs[0].functions.size(),"GAME_FUNCTION_MISSING");
        const auto& original=source.graphs[0].functions[index];auto selected=selectionIndices(object["nodes"].toArray().toVariantList(),original);check(!selected.count(0),"GAME_UI_ENTRY_PROTECTED");
        auto& graph=m_draft.graphs[0];auto& f=draftFunction();check(f.nodes.size()+selected.size()<=128,"GAME_UI_NODE_BUDGET");
        std::map<std::size_t,std::size_t> nodeMap,slotMap;const auto positions=object["positions"].toObject(),captions=object["captions"].toObject();double minX=100000,minY=100000;
        for(auto i:selected){auto xy=positions[nodeId(original,i)].toArray();check(xy.size()==2&&xy[0].isDouble()&&xy[1].isDouble()&&std::isfinite(xy[0].toDouble())&&std::isfinite(xy[1].toDouble()),"GAME_UI_POSITION_BUDGET");minX=std::min(minX,xy[0].toDouble());minY=std::min(minY,xy[1].toDouble());}
        for(auto i:selected){auto n=original.nodes[i];
            if(n.op==ui_game::Op::Read||n.op==ui_game::Op::Write){auto a=ui_game::Program::variable(source.graphs[0],n.name),b=ui_game::Program::variable(graph,n.name);check(ui_game::type(source.graphs[0].variables[a].initial)==ui_game::type(graph.variables[b].initial),"GAME_UI_PIN_TYPE");}
            if(n.op==ui_game::Op::Call){const auto& target=ui_game::Program::function(graph,n.name);const auto& old=ui_game::Program::function(source.graphs[0],n.name);check(target.inputs==old.inputs&&target.output==old.output&&target.name!=f.name,"GAME_UI_CALL_SIGNATURE_INCOMPATIBLE");}
            n.authoringId="n"+std::to_string(f.nextAuthoringNode++);nodeMap[i]=f.nodes.size();
            if(n.out!=ui_game::End){check(f.registers.size()<256,"GAME_UI_REGISTER_BUDGET");slotMap[n.out]=f.registers.size();f.registers.push_back(original.registers[n.out]);n.out=f.registers.size()-1;}
            const auto key=functionKey()+":"+QString::fromStdString(n.authoringId);auto xy=positions[nodeId(original,i)].toArray();double px=x+xy[0].toDouble()-minX,py=y+xy[1].toDouble()-minY;check(std::abs(px)<=100000&&std::abs(py)<=100000,"GAME_UI_POSITION_BUDGET");m_positions[key]=QPointF(px,py);
            auto caption=captions[QString::fromStdString(original.authoringId)+":"+nodeId(original,i)];if(!caption.isUndefined()){check(caption.isString()&&caption.toString().size()<=64&&!caption.toString().contains(QRegularExpression("[\\x00-\\x1f\\x7f]")),"GAME_UI_CAPTION_BUDGET");m_draftCaptions[key]=caption.toString();}f.nodes.push_back(n);
        }
        for(auto pair:nodeMap){auto& n=f.nodes[pair.second];auto edge=[&](std::size_t& i){auto found=nodeMap.find(i);i=found==nodeMap.end()?ui_game::End:found->second;};edge(n.next);for(auto& i:n.branches)edge(i);for(auto& i:n.args){auto found=slotMap.find(i);i=found==slotMap.end()?ui_game::End:found->second;}n.receiver=ui_game::End;}
    });}
    Q_INVOKABLE bool duplicateNodes(QVariantList ids,double dx=32,double dy=32){return edit([&]{
        auto& f=draftFunction();auto indices=selectionIndices(ids,f);check(!indices.count(0),"GAME_UI_ENTRY_PROTECTED");
        check(f.nodes.size()+indices.size()<=128&&std::isfinite(dx)&&std::isfinite(dy),"GAME_UI_NODE_BUDGET");
        std::map<std::size_t,std::size_t> nodeMap,slotMap;const auto original=f.nodes;
        for(auto i:indices){auto n=original[i];n.authoringId="n"+std::to_string(f.nextAuthoringNode++);nodeMap[i]=f.nodes.size();
            if(n.out!=ui_game::End){check(f.registers.size()<256,"GAME_UI_REGISTER_BUDGET");slotMap[n.out]=f.registers.size();f.registers.push_back(f.registers[n.out]);n.out=f.registers.size()-1;}
            auto p=m_positions.value(functionKey()+":"+nodeId(f,i),QPointF(50+(i%3)*255,70+(i/3)*200)).toPointF()+QPointF(dx,dy);
            check(std::abs(p.x())<=100000&&std::abs(p.y())<=100000,"GAME_UI_POSITION_BUDGET");
            const auto key=functionKey()+":"+QString::fromStdString(n.authoringId);m_positions[key]=p;
            auto caption=m_draftCaptions.value(functionKey()+":"+nodeId(f,i));if(caption.isValid())m_draftCaptions[key]=caption;f.nodes.push_back(n);
        }
        for(auto pair:nodeMap){auto& n=f.nodes[pair.second];auto edge=[&](std::size_t& i){auto found=nodeMap.find(i);i=found==nodeMap.end()?ui_game::End:found->second;};edge(n.next);for(auto& i:n.branches)edge(i);
            for(auto& i:n.args)if(slotMap.count(i))i=slotMap.at(i);if(slotMap.count(n.receiver))n.receiver=slotMap.at(n.receiver);
        }
    });}
    // Drop a data wire on entry/Return. Signature expansion and connection share the
    // existing edit transaction, including all local Call sites and register shifts.
    Q_INVOKABLE bool extendBoundary(QString anchor,QString boundary){return edit([&]{
        auto& graph=m_draft.graphs[0];auto& f=draftFunction();const auto target=pinIndex(boundary+":exec.in",f);
        if(target==0){
            check(!isOutputPin(anchor),"GAME_UI_BOUNDARY_DIRECTION");const auto a=pinIndex(anchor,f);const auto port=anchor.section(':',1);
            check(port.startsWith("arg."),"GAME_UI_PIN_TYPE");auto arg=suffix(port);check(arg<f.nodes[a].args.size(),"GAME_UI_PIN_RANGE");
            for(const auto& event:graph.events)if(event.second==f.name)check(event.first!="BeginPlay"&&event.first!="Tick","GAME_UI_FIXED_EVENT_SIGNATURE");
            check(f.inputs.size()<16&&f.registers.size()<256,"GAME_UI_FUNCTION_SIGNATURE_UNSUPPORTED");
            const auto type=inputType(graph,f,f.nodes[a],arg);const auto insert=f.inputs.size();
            for(auto& n:f.nodes){auto shift=[&](std::size_t& v){if(v!=ui_game::End&&v>=insert)++v;};shift(n.out);shift(n.receiver);for(auto& v:n.args)shift(v);}
            f.inputs.push_back(type);f.registers.insert(f.registers.begin()+insert,type);
            for(auto& caller:graph.functions)for(auto& n:caller.nodes)if(n.op==ui_game::Op::Call&&n.name==f.name)n.args.push_back(ui_game::End);
            connectPins(m_draft,m_function,nodeId(f,0)+":input."+QString::number(insert),anchor);
        }else{
            check(f.nodes[target].op==ui_game::Op::Return&&isOutputPin(anchor),"GAME_UI_BOUNDARY_DIRECTION");
            const auto type=f.registers[outputSlot(anchor,f)];
            if(!f.output){for(const auto& event:graph.events)check(event.second!=f.name,"GAME_UI_EVENT_SIGNATURE");f.output=type;
                for(auto& n:f.nodes)if(n.op==ui_game::Op::Return)n.args={ui_game::End};
                for(auto& caller:graph.functions)for(auto& n:caller.nodes)if(n.op==ui_game::Op::Call&&n.name==f.name){check(caller.registers.size()<256,"GAME_UI_REGISTER_BUDGET");n.out=caller.registers.size();caller.registers.push_back(type);}
            }else check(*f.output==type,"GAME_UI_PIN_TYPE");
            connectPins(m_draft,m_function,anchor,boundary+":arg.0");
        }
    });}
    Q_INVOKABLE QVariantList references(QString kind,QString name)const{
        QVariantList rows;const auto& graph=current().graphs[0];for(const auto& fn:graph.functions)for(std::size_t i=0;i<fn.nodes.size();++i){const auto& node=fn.nodes[i];
            if((kind=="variable"&&(node.op==ui_game::Op::Read||node.op==ui_game::Op::Write)&&node.name==name.toStdString())||(kind=="function"&&node.op==ui_game::Op::Call&&node.name==name.toStdString()))
                rows.push_back(QVariantMap{{"function",QString::fromStdString(fn.name)},{"graphId",QString::fromStdString(fn.authoringId)},{"nodeId",nodeId(fn,i)},{"label",QString::fromStdString(fn.name)+" · "+kindFor(node)}});
        }return rows;
    }
    Q_INVOKABLE bool selectFunction(QString name){return guarded([&]{bool found=false;for(std::size_t i=0;i<current().graphs[0].functions.size();++i)if(current().graphs[0].functions[i].name==name.toStdString()){m_function=i;found=true;}check(found,"GAME_FUNCTION_MISSING");});}
    // Cold editor mutations over the existing native graph. No second variable store.
    Q_INVOKABLE bool setVariable(QString previous,QString name,QString kind,QString initial,bool isPublic,bool exposed){return edit([&]{
        ui_game::identifier(name.toStdString());auto& g=m_draft.graphs[0];
        auto found=std::find_if(g.variables.begin(),g.variables.end(),[&](const auto& v){return v.name==previous.toStdString();});
        check(previous.isEmpty()||found!=g.variables.end(),"GAME_VARIABLE_MISSING");
        for(const auto& v:g.variables)check(v.name!=name.toStdString()||v.name==previous.toStdString(),"GAME_VARIABLE_DUPLICATE");
        ui_game::Value value;bool valid=false;
        if(kind=="float"){double v=initial.toDouble(&valid);check(valid&&std::isfinite(v),"GAME_UI_VARIABLE_VALUE");value=v;}
        else if(kind=="int"){auto v=initial.toLongLong(&valid);check(valid,"GAME_UI_VARIABLE_VALUE");value=int64_t(v);}
        else if(kind=="bool"){check(initial=="true"||initial=="false","GAME_UI_VARIABLE_VALUE");value=initial=="true";}
        else if(kind=="string"){check(initial.size()<=4096,"GAME_UI_VARIABLE_VALUE");value=initial.toStdString();}
        else if(kind=="vector"||kind=="transform"){
            const auto doc=QJsonDocument::fromJson(initial.toUtf8());check(doc.isArray(),"GAME_UI_VARIABLE_VALUE");const auto list=doc.array();
            const int count=kind=="vector"?3:10;check(list.size()==count,"GAME_UI_VARIABLE_VALUE");
            std::array<double,10> parts{};for(int i=0;i<count;++i){check(list[i].isDouble()&&std::isfinite(list[i].toDouble()),"GAME_UI_VARIABLE_VALUE");parts[i]=list[i].toDouble();}
            if(kind=="vector")value=ui_game::Vector{{parts[0],parts[1],parts[2]}};else value=ui_game::Transform{parts};
            ui_game::validate(value);
        }
        else throw solum::creator::ContractError("GAME_UI_VARIABLE_TYPE");
        if(found==g.variables.end()){check(g.variables.size()<128,"GAME_UI_VARIABLE_BUDGET");g.variables.push_back({name.toStdString(),value,isPublic?ui_game::Access::Public:ui_game::Access::Private,exposed});}
        else {
            for(auto& f:g.functions)for(auto& n:f.nodes)if((n.op==ui_game::Op::Read||n.op==ui_game::Op::Write)&&n.name==found->name){
                check(ui_game::type(found->initial)==ui_game::type(value),"GAME_UI_VARIABLE_TYPE_IN_USE");n.name=name.toStdString();
            }
            *found={name.toStdString(),value,isPublic?ui_game::Access::Public:ui_game::Access::Private,exposed};
        }
    });}
    Q_INVOKABLE bool removeVariable(QString name){return edit([&]{auto& g=m_draft.graphs[0];
        auto found=std::find_if(g.variables.begin(),g.variables.end(),[&](const auto& v){return v.name==name.toStdString();});
        check(found!=g.variables.end(),"GAME_VARIABLE_MISSING");
        for(const auto& f:g.functions)for(const auto& n:f.nodes)check(!((n.op==ui_game::Op::Read||n.op==ui_game::Op::Write)&&n.name==found->name),"GAME_UI_VARIABLE_IN_USE");
        g.variables.erase(found);
    });}
    Q_INVOKABLE bool addEvent(QString name,bool asEvent=true,QVariantList inputs={},QString result={}){return edit([&]{
        ui_game::identifier(name.toStdString());auto& g=m_draft.graphs[0];check(g.functions.size()<16&&!g.events.count(name.toStdString()),"GAME_UI_EVENT_CONFLICT");
        for(const auto& old:g.functions)check(old.name!=name.toStdString(),"GAME_UI_EVENT_CONFLICT");
        check(inputs.size()<=16&&(!asEvent||result.isEmpty()),"GAME_UI_EVENT_SIGNATURE");
        ui_game::Function f;f.name=name.toStdString();for(const auto& kind:inputs)f.inputs.push_back(parseType(kind.toString()));f.registers=f.inputs;
        if(!result.isEmpty())f.output=parseType(result);
        if(asEvent&&name=="Tick")check(f.inputs==std::vector<ui_game::Type>{ui_game::Type::Float},"GAME_TICK_SIGNATURE");
        ui_game::Node entry;entry.op=ui_game::Op::Sequence;entry.branches={1};ui_game::Node end;
        if(f.output){end.op=ui_game::Op::Return;end.args={ui_game::End};}
        f.nodes={entry,end};g.functions.push_back(f);if(asEvent)g.events[f.name]=f.name;m_function=g.functions.size()-1;
    });}
    Q_INVOKABLE QVariantMap functionDetails(QString name)const{
        const auto& graph=current().graphs[0];for(const auto& f:graph.functions)if(f.name==name.toStdString()){
            QVariantList inputs;for(auto type:f.inputs)inputs.push_back(typeName(type));QStringList events;
            for(const auto& event:graph.events)if(event.second==f.name)events.push_back(QString::fromStdString(event.first));
            return {{"name",name},{"graphId",QString::fromStdString(f.authoringId)},{"inputs",inputs},{"output",f.output?typeName(*f.output):QString()},
                {"public",f.access==ui_game::Access::Public},{"events",events},{"revision",m_revision},{"fixedSignature",events.contains("BeginPlay")||events.contains("Tick")}};
        }return {};
    }
    Q_INVOKABLE bool setFunction(QString previous,QString identity,int expectedRevision,QString name,QVariantList inputs,QString result,bool isPublic){return edit([&]{
        check(expectedRevision==m_revision,"GAME_UI_REVISION_STALE");ui_game::identifier(name.toStdString());auto& graph=m_draft.graphs[0];
        auto found=std::find_if(graph.functions.begin(),graph.functions.end(),[&](const auto& f){return f.name==previous.toStdString();});
        check(found!=graph.functions.end()&&QString::fromStdString(found->authoringId)==identity,"GAME_UI_FUNCTION_STALE");auto& f=*found;
        check(previous!="begin"||name==previous,"GAME_UI_ENTRY_PROTECTED");for(const auto& other:graph.functions)check(&other==&f||other.name!=name.toStdString(),"GAME_FUNCTION_DUPLICATE");
        check(inputs.size()<=16,"GAME_UI_FUNCTION_SIGNATURE_UNSUPPORTED");std::vector<ui_game::Type> types;for(const auto& input:inputs)types.push_back(parseType(input.toString()));
        std::optional<ui_game::Type> output;if(!result.isEmpty())output=parseType(result);
        for(const auto& event:graph.events)if(event.second==f.name){check(!output,"GAME_UI_EVENT_SIGNATURE");
            if(event.first=="BeginPlay"||event.first=="Tick")check(types==f.inputs,"GAME_UI_FIXED_EVENT_SIGNATURE");}
        const auto oldInputs=f.inputs;const auto oldOutput=f.output;const auto oldName=f.name;
        for(std::size_t i=0;i<oldInputs.size();++i)if(i>=types.size()||types[i]!=oldInputs[i]){
            for(const auto& node:f.nodes){check(node.out!=i&&node.receiver!=i,"GAME_UI_SIGNATURE_INPUT_IN_USE");for(auto arg:node.args)check(arg!=i,"GAME_UI_SIGNATURE_INPUT_IN_USE");}
            for(const auto& caller:graph.functions)for(const auto& node:caller.nodes)if(node.op==ui_game::Op::Call&&node.name==oldName)
                check(i>=node.args.size()||node.args[i]==ui_game::End,"GAME_UI_SIGNATURE_INPUT_IN_USE");
        }
        if(oldOutput!=output){
            for(const auto& node:f.nodes)if(node.op==ui_game::Op::Return)for(auto arg:node.args)check(arg==ui_game::End,"GAME_UI_SIGNATURE_OUTPUT_IN_USE");
            for(const auto& caller:graph.functions)for(const auto& node:caller.nodes)if(node.op==ui_game::Op::Call&&node.name==oldName&&node.out!=ui_game::End)
                for(const auto& peer:caller.nodes){check(&peer==&node||peer.out!=node.out,"GAME_UI_SIGNATURE_OUTPUT_IN_USE");check(peer.receiver!=node.out,"GAME_UI_SIGNATURE_OUTPUT_IN_USE");for(auto arg:peer.args)check(arg!=node.out,"GAME_UI_SIGNATURE_OUTPUT_IN_USE");}
        }
        check(f.registers.size()-oldInputs.size()+types.size()<=256,"GAME_UI_REGISTER_BUDGET");
        std::vector<ui_game::Type> registers=types;registers.insert(registers.end(),f.registers.begin()+oldInputs.size(),f.registers.end());
        auto shift=[&](std::size_t& slot){if(slot!=ui_game::End&&slot>=oldInputs.size())slot=slot-oldInputs.size()+types.size();};
        for(auto& node:f.nodes){shift(node.out);shift(node.receiver);for(auto& arg:node.args)shift(arg);}
        f.inputs=types;f.registers=std::move(registers);f.output=output;f.access=isPublic?ui_game::Access::Public:ui_game::Access::Private;
        if(oldOutput!=output){bool hasReturn=false;for(auto& node:f.nodes)if(node.op==ui_game::Op::Return){hasReturn=true;node.args=output?std::vector<std::size_t>{ui_game::End}:std::vector<std::size_t>{};}
            if(output&&!hasReturn&&f.nodes.size()>1&&f.nodes[1].op==ui_game::Op::EndPath){f.nodes[1].op=ui_game::Op::Return;f.nodes[1].args={ui_game::End};}}
        for(auto& caller:graph.functions)for(auto& node:caller.nodes)if(node.op==ui_game::Op::Call&&node.name==oldName){
            node.args.resize(types.size(),ui_game::End);
            if(oldOutput!=output){if(!output)node.out=ui_game::End;else if(node.out!=ui_game::End)caller.registers[node.out]=*output;else{check(caller.registers.size()<256,"GAME_UI_REGISTER_BUDGET");node.out=caller.registers.size();caller.registers.push_back(*output);}}
            node.name=name.toStdString();
        }
        f.name=name.toStdString();for(auto& event:graph.events)if(event.second==oldName)event.second=f.name;
    });}
    Q_INVOKABLE bool renameFunction(QString previous,QString name){return edit([&]{
        check(previous!="begin","GAME_UI_ENTRY_PROTECTED");ui_game::identifier(name.toStdString());auto& g=m_draft.graphs[0];
        for(const auto& fn:g.functions)check(fn.name!=name.toStdString()||fn.name==previous.toStdString(),"GAME_FUNCTION_DUPLICATE");
        bool found=false;for(auto& fn:g.functions){if(fn.name==previous.toStdString()){fn.name=name.toStdString();found=true;}
            for(auto& n:fn.nodes)if(n.op==ui_game::Op::Call&&n.name==previous.toStdString())n.name=name.toStdString();}
        check(found,"GAME_FUNCTION_MISSING");for(auto& event:g.events)if(event.second==previous.toStdString())event.second=name.toStdString();
    });}
    Q_INVOKABLE bool renameEvent(QString previous,QString name){return edit([&]{
        check(previous!="BeginPlay","GAME_UI_ENTRY_PROTECTED");ui_game::identifier(name.toStdString());auto& events=m_draft.graphs[0].events;
        auto found=events.find(previous.toStdString());check(found!=events.end(),"GAME_EVENT_MISSING");
        check(previous==name||!events.count(name.toStdString()),"GAME_UI_EVENT_CONFLICT");auto target=found->second;events.erase(found);events[name.toStdString()]=target;
    });}
    Q_INVOKABLE bool removeFunction(QString name){return edit([&]{
        check(name!="begin","GAME_UI_ENTRY_PROTECTED");auto& g=m_draft.graphs[0];check(g.functions.size()>1,"GAME_UI_LAST_FUNCTION");std::size_t index=0;
        while(index<g.functions.size()&&g.functions[index].name!=name.toStdString())++index;check(index<g.functions.size(),"GAME_FUNCTION_MISSING");
        for(std::size_t i=0;i<g.functions.size();++i)if(i!=index)for(const auto& n:g.functions[i].nodes)check(n.op!=ui_game::Op::Call||n.name!=name.toStdString(),"GAME_UI_FUNCTION_IN_USE");
        const auto prefix=QString::fromStdString(g.functions[index].authoringId)+":";
        for(auto* values:{&m_positions,&m_draftCaptions})for(auto it=values->begin();it!=values->end();)if(it.key().startsWith(prefix))it=values->erase(it);else ++it;
        g.functions.erase(g.functions.begin()+index);
        for(auto it=g.events.begin();it!=g.events.end();)if(it->second==name.toStdString())it=g.events.erase(it);else ++it;

        if(m_function==index)m_function=0;else if(m_function>index)--m_function;
    });}
    Q_INVOKABLE bool unit(QString,QString){return false;} Q_INVOKABLE bool curve(QString,QString,int){return false;}
signals:void changed();void previewValue(double value);void previewFinished();
private:
    static std::vector<double> numericParts(const QVariant& value,int count){
        QVariantList list;
        if(value.metaType().id()==qMetaTypeId<QJSValue>()){const auto js=value.value<QJSValue>();check(js.isArray(),"GAME_UI_LITERAL_TYPE");list=js.toVariant().toList();}
        else if(value.metaType().id()==QMetaType::QString){const auto document=QJsonDocument::fromJson(value.toString().toUtf8());check(document.isArray(),"GAME_UI_LITERAL_TYPE");list=document.array().toVariantList();}
        else list=value.toList();
        check(list.size()==count,"GAME_UI_LITERAL_ARITY");std::vector<double> result;for(const auto& part:list){const auto type=part.metaType().id();check(type==QMetaType::Double||type==QMetaType::Float||type==QMetaType::Int||type==QMetaType::UInt||type==QMetaType::LongLong||type==QMetaType::ULongLong,"GAME_UI_LITERAL_TYPE");bool ok=false;double n=part.toDouble(&ok);check(ok&&std::isfinite(n),"GAME_UI_NUMBER_RANGE");result.push_back(n);}return result;
    }
    static std::set<std::size_t> selectionIndices(const QVariantList& ids,const ui_game::Function& f){
        check(!ids.empty()&&ids.size()<=128,"GAME_UI_SELECTION_BUDGET");std::set<std::size_t> result;
        for(const auto& id:ids)check(result.insert(pinIndex(id.toString()+":exec.in",f)).second,"GAME_UI_SELECTION_DUPLICATE");return result;
    }
    static QString appendNode(ui_game::Program& program,std::size_t function,QString kind,double x,double y,QString binding){
        auto& f=program.graphs.at(0).functions.at(function);check(f.nodes.size()<128,"GAME_UI_NODE_BUDGET");check(std::isfinite(x)&&std::isfinite(y)&&std::abs(x)<=100000&&std::abs(y)<=100000,"GAME_UI_POSITION_BUDGET");
        ui_game::Node n;ui_game::Type output=ui_game::Type::Float;bool hasOutput=false;
        if(kind=="Number"||kind=="Integer"||kind=="Boolean"||kind=="String"||kind=="Vector"||kind=="Transform"){n.op=ui_game::Op::Constant;hasOutput=true;
            if(kind=="String"){n.literal=std::string();output=ui_game::Type::String;}else if(kind=="Vector"){n.literal=ui_game::Vector{};output=ui_game::Type::Vector;}else if(kind=="Transform"){n.literal=ui_game::Transform{};output=ui_game::Type::Transform;}else if(kind=="Number")n.literal=0.0;else if(kind=="Integer"){n.literal=int64_t(0);output=ui_game::Type::Integer;}else{n.literal=false;output=ui_game::Type::Boolean;}}
        else if(kind=="Read"||kind=="Write"){auto& g=program.graphs[0];check(!g.variables.empty(),"GAME_UI_VARIABLE_MISSING");const auto index=binding.isEmpty()?0:ui_game::Program::variable(g,binding.toStdString());n.name=g.variables[index].name;output=ui_game::type(g.variables[index].initial);n.op=kind=="Read"?ui_game::Op::Read:ui_game::Op::Write;hasOutput=kind=="Read";if(!hasOutput)n.args={ui_game::End};}
        else if(kind=="Branch"){n.op=ui_game::Op::Branch;n.args={ui_game::End};n.branches={ui_game::End,ui_game::End};}
        else if(kind=="Sequence"){n.op=ui_game::Op::Sequence;n.branches={ui_game::End,ui_game::End};}
        else if(kind=="End")n.op=ui_game::Op::EndPath;
        else if(kind=="Return"){n.op=ui_game::Op::Return;if(f.output)n.args={ui_game::End};}
        else if(kind=="Call"){const auto& functions=program.graphs[0].functions;bool found=false;
            for(const auto& fn:functions)if(fn.name!=f.name&&(binding.isEmpty()||fn.name==binding.toStdString())){n.op=ui_game::Op::Call;n.name=fn.name;n.args.resize(fn.inputs.size(),ui_game::End);hasOutput=bool(fn.output);if(fn.output)output=*fn.output;found=true;break;}
            check(found,binding.isEmpty()?"GAME_UI_CREATE_FUNCTION_FIRST":"GAME_FUNCTION_MISSING");}
        else {hasOutput=true;n.args={ui_game::End,ui_game::End};
            if(kind=="Add")n.op=ui_game::Op::Add;else if(kind=="Subtract")n.op=ui_game::Op::Subtract;else if(kind=="Multiply")n.op=ui_game::Op::Multiply;
            else if(kind=="Less"){n.op=ui_game::Op::Less;output=ui_game::Type::Boolean;}else if(kind=="Equal"){n.op=ui_game::Op::Equal;output=ui_game::Type::Boolean;}
            else throw solum::creator::ContractError("GAME_UI_KIND_UNKNOWN");}
        if(hasOutput){n.out=f.registers.size();f.registers.push_back(output);}auto id="n"+QString::number(f.nextAuthoringNode++);n.authoringId=id.toStdString();f.nodes.push_back(n);return id;
    }
    static void connectPins(ui_game::Program& program,std::size_t function,const QString& from,const QString& to){
        auto& f=program.graphs.at(0).functions.at(function);auto a=pinIndex(from,f),b=pinIndex(to,f);auto out=from.section(':',1),in=to.section(':',1);auto& src=f.nodes[a];auto& dst=f.nodes[b];
        if(in=="exec.in"){check(b>0,"GAME_UI_ENTRY_PIN_PROTECTED");if(out=="exec.next"){check(src.op!=ui_game::Op::Sequence&&src.op!=ui_game::Op::Branch&&src.op!=ui_game::Op::EndPath&&src.op!=ui_game::Op::Return,"GAME_UI_PIN_DIRECTION");src.next=b;}
            else if(out.startsWith("exec.")){auto i=suffix(out);check(i<src.branches.size(),"GAME_UI_PIN_RANGE");src.branches[i]=b;}else throw solum::creator::ContractError("GAME_UI_PIN_TYPE");}
        else {const auto slot=outputSlot(from,f);check(in.startsWith("arg."),"GAME_UI_PIN_TYPE");auto i=suffix(in);check(i<dst.args.size(),"GAME_UI_PIN_RANGE");
            check(f.registers[slot]==inputType(program.graphs[0],f,dst,i),"GAME_UI_PIN_TYPE");dst.args[i]=slot;}
    }
    static bool isOutputPin(const QString& pin){const auto port=pin.section(':',1);return port=="value"||port.startsWith("input.")||(port.startsWith("exec.")&&port!="exec.in");}
    static QString compatiblePin(const ui_game::Program& program,std::size_t function,const QString& anchor,const QString& id){
        const auto& graph=program.graphs[0];const auto& f=graph.functions[function];const auto a=pinIndex(anchor,f),b=pinIndex(id,f);const auto& node=f.nodes[b];const auto port=anchor.section(':',1);
        if(isOutputPin(anchor)){
            if(port.startsWith("exec.")){check(b>0,"GAME_UI_ENTRY_PIN_PROTECTED");return id+":exec.in";}
            const auto t=f.registers[outputSlot(anchor,f)];for(std::size_t i=0;i<node.args.size();++i)if(t==inputType(graph,f,node,i))return id+":arg."+QString::number(i);
        }else{
            if(port=="exec.in"){check(a>0,"GAME_UI_ENTRY_PIN_PROTECTED");if(!node.branches.empty())return id+":exec.0";if(node.op!=ui_game::Op::EndPath&&node.op!=ui_game::Op::Return)return id+":exec.next";}
            else if(port.startsWith("arg.")){const auto i=suffix(port);check(i<f.nodes[a].args.size(),"GAME_UI_PIN_RANGE");if(node.out<f.registers.size()&&f.registers[node.out]==inputType(graph,f,f.nodes[a],i))return id+":value";}
        }
        throw solum::creator::ContractError("GAME_UI_PIN_TYPE");
    }
    static QJsonObject valueJson(const ui_game::Value& value){rapidjson::StringBuffer buffer;solum::creator::JsonWriter writer(buffer);ui_game::Document::encodeValue(writer,value);return QJsonDocument::fromJson(QByteArray(buffer.GetString(),int(buffer.GetSize()))).object();}
    QTimer m_previewTimer;QElapsedTimer m_previewClock;std::unique_ptr<ui_game::Runtime> m_previewRuntime;
    ui_game::InstanceId m_previewInstance=0;bool m_previewActive=false;std::string m_previewOutput,m_previewProgram;
    QString fingerprint() const {
        QJsonObject layout;for(auto it=m_positions.cbegin();it!=m_positions.cend();++it){auto p=it.value().toPointF();layout[it.key()]=QJsonArray{p.x(),p.y()};}
        const auto raw=ui_game::Document::encodeAuthoring(current());
        const auto presentation=QJsonDocument(QJsonObject{{"positions",layout},{"captions",QJsonObject::fromVariantMap(m_editing?m_draftCaptions:m_captions)}}).toJson(QJsonDocument::Compact);
        return documentHash(raw+presentation.toStdString());
    }
    static QString documentHash(const std::string& raw){return QString::fromLatin1(QCryptographicHash::hash(QByteArray::fromStdString(raw),QCryptographicHash::Sha256).toHex());}
    QByteArray layoutBytes(const std::string& raw)const{
        QJsonObject positions;
        for(auto it=m_positions.cbegin();it!=m_positions.cend();++it){auto p=it.value().toPointF();positions[it.key()]=QJsonArray{p.x(),p.y()};}
        const auto bytes=QJsonDocument(QJsonObject{{"schema",3},{"documentSha256",documentHash(raw)},{"positions",positions},{"captions",QJsonObject::fromVariantMap(m_editing?m_draftCaptions:m_captions)}}).toJson(QJsonDocument::Compact);
        check(bytes.size()<=131072,"GAME_UI_LAYOUT_BUDGET");return bytes;
    }
    static QByteArray savedBytes(const QString& path){QFile file(path);check(!path.isEmpty()&&QFileInfo(path).isFile()&&!QFileInfo(path).isSymLink()&&file.open(QIODevice::ReadOnly)&&file.size()>0&&file.size()<=131072,"GAME_UI_SAVE_FILE_UNAVAILABLE");auto bytes=file.read(131073);check(bytes.size()<=131072&&file.atEnd(),"GAME_UI_SAVE_FILE_UNAVAILABLE");return bytes;}
    bool repeatedSave(const PreparedDocument& value,const QString& authoringPath,const QString& layoutPath)const{return value.m_serial==m_acknowledgedSerial&&m_savedFingerprint==value.m_fingerprint&&fingerprint()==value.m_fingerprint&&authoringPath==m_savedAuthoringPath&&layoutPath==m_savedLayoutPath;}
    static void writeSavedBytes(const QString& path,const QByteArray& bytes,const char* reason){QSaveFile file(path);file.setDirectWriteFallback(false);check(file.open(QIODevice::WriteOnly)&&file.write(bytes)==bytes.size()&&file.commit(),reason);}
    QString migrateLayoutKey(const QString& key,int schema)const{
        QString functionId=key.section(':',0,0);const auto node=key.section(':',1);
        if(schema!=3){bool ok=false;auto index=functionId.toULongLong(&ok);if(!ok||index>=m_program.graphs[0].functions.size())return {};
            functionId=QString::fromStdString(m_program.graphs[0].functions[index].authoringId);}
        for(const auto& fn:m_program.graphs[0].functions)if(QString::fromStdString(fn.authoringId)==functionId)
            for(const auto& n:fn.nodes)if(QString::fromStdString(n.authoringId)==node)return functionId+":"+node;
        return {};
    }
    bool loadLayout(const std::string& raw){
        // Optional layout must be validated completely before applying. A malformed
        // sidecar never invalidates the semantic source or partially changes layout.
        const auto path=m_savedLayoutPath.isEmpty()?m_path+".layout.json":m_savedLayoutPath;
        QFile file(path);if(QFileInfo(path).isSymLink()||!QFileInfo(path).isFile()||!file.open(QIODevice::ReadOnly)||file.size()>131072)return false;
        const auto object=QJsonDocument::fromJson(file.readAll()).object();const int schema=object["schema"].toInt();
        if((schema!=1&&schema!=2&&schema!=3)||object["documentSha256"].toString()!=documentHash(raw))return false;
        if(!object["positions"].isObject()||(object.contains("captions")&&!object["captions"].isObject()))return false;
        const auto positions=object["positions"].toObject(),captions=object["captions"].toObject();if(positions.size()>2048||captions.size()>2048)return false;
        const QRegularExpression pattern(schema==3?"^[A-Za-z_][A-Za-z0-9_]{0,127}:n[0-9]{1,10}$":"^[0-9]{1,2}:n[0-9]{1,3}$");
        QVariantMap nextPositions,nextCaptions;
        for(auto it=positions.constBegin();it!=positions.constEnd();++it){
            auto key=migrateLayoutKey(it.key(),schema);if(!pattern.match(it.key()).hasMatch()||key.isEmpty()||!it.value().isArray())return false;
            auto xy=it.value().toArray();if(xy.size()!=2||!xy[0].isDouble()||!xy[1].isDouble())return false;
            double x=xy[0].toDouble(),y=xy[1].toDouble();if(!std::isfinite(x)||!std::isfinite(y)||std::abs(x)>100000||std::abs(y)>100000)return false;
            nextPositions[key]=QPointF(x,y);
        }
        for(auto it=captions.constBegin();it!=captions.constEnd();++it){
            auto key=migrateLayoutKey(it.key(),schema);if(!pattern.match(it.key()).hasMatch()||key.isEmpty()||!it.value().isString())return false;
            const auto text=it.value().toString();if(text.size()>64||text.contains(QRegularExpression("[\\x00-\\x1f\\x7f]")))return false;
            nextCaptions[key]=text;
        }
        m_positions=nextPositions;m_captions=nextCaptions;return true;
    }
    // This initial UI palette is narrower than the core codec. Never silently project
    // unsupported core documents as editable Integer/float nodes or overwrite them.
    static void checkEditable(const ui_game::Program& p){
        check(p.graphs.size()==1,"GAME_UI_SINGLE_DOCUMENT_REQUIRED");
        const auto& g=p.graphs[0];check(g.functions.size()<=16,"GAME_UI_FUNCTION_BUDGET");
        for(const auto& f:g.functions){
            check(f.inputs.size()<=16&&f.nodes.size()<=128,"GAME_UI_FUNCTION_SIGNATURE_UNSUPPORTED");
            for(const auto& n:f.nodes){
                check(n.op!=ui_game::Op::Emit&&n.op!=ui_game::Op::HostCall,"GAME_UI_NODE_UNSUPPORTED");
                if(n.op==ui_game::Op::Call)check((n.graph.empty()||n.graph==g.id)&&n.receiver==ui_game::End,"GAME_UI_LOCAL_CALL_REQUIRED");
                if(n.op==ui_game::Op::Constant)ui_game::validate(n.literal);
            }
        }
    }
    static void check(bool ok,const char* reason){solum::creator::require(ok,reason);}
    static ui_game::Type parseType(const QString& kind){for(auto t:{ui_game::Type::Float,ui_game::Type::Integer,ui_game::Type::Boolean,ui_game::Type::String,ui_game::Type::Vector,ui_game::Type::Transform})if(typeName(t)==kind)return t;throw solum::creator::ContractError("GAME_UI_VARIABLE_TYPE");}
    static std::size_t outputSlot(const QString& from,const ui_game::Function& f){
        const auto index=pinIndex(from,f);const auto pin=from.section(':',1);
        if(index==0&&pin.startsWith("input.")){auto slot=suffix(pin);check(slot<f.inputs.size(),"GAME_UI_PIN_RANGE");return slot;}
        check(pin=="value"&&f.nodes[index].out<f.registers.size(),"GAME_UI_PIN_TYPE");return f.nodes[index].out;
    }
    static ui_game::Type inputType(const ui_game::Graph& graph,const ui_game::Function& f,const ui_game::Node& n,std::size_t index){
        if(n.op==ui_game::Op::Call){const auto& fn=ui_game::Program::function(graph,n.name);check(index<fn.inputs.size(),"GAME_UI_PIN_RANGE");return fn.inputs[index];}
        if(n.op==ui_game::Op::Return){check(index==0&&bool(f.output),"GAME_UI_PIN_RANGE");return *f.output;}
        if(n.op==ui_game::Op::Branch)return ui_game::Type::Boolean;
        if(n.op==ui_game::Op::Write)return ui_game::type(graph.variables[ui_game::Program::variable(graph,n.name)].initial);
        if(n.out<f.registers.size()&&n.op!=ui_game::Op::Less&&n.op!=ui_game::Op::Equal)return f.registers[n.out];
        for(auto slot:n.args)if(slot<f.registers.size())return f.registers[slot];
        return ui_game::Type::Float;
    }
    static QString typeName(ui_game::Type t){switch(t){case ui_game::Type::Float:return "float";case ui_game::Type::Integer:return "int";case ui_game::Type::Boolean:return "bool";case ui_game::Type::String:return "string";case ui_game::Type::Vector:return "vector";case ui_game::Type::Transform:return "transform";}return "";}
    static QString kindFor(const ui_game::Node& n){switch(n.op){case ui_game::Op::Constant:return std::holds_alternative<double>(n.literal)?"Number":std::holds_alternative<bool>(n.literal)?"Boolean":std::holds_alternative<int64_t>(n.literal)?"Integer":std::holds_alternative<std::string>(n.literal)?"String":std::holds_alternative<ui_game::Vector>(n.literal)?"Vector":"Transform";case ui_game::Op::Add:return "Add";case ui_game::Op::Subtract:return "Subtract";case ui_game::Op::Multiply:return "Multiply";case ui_game::Op::Less:return "Less";case ui_game::Op::Equal:return "Equal";case ui_game::Op::Branch:return "Branch";case ui_game::Op::Sequence:return "Sequence";case ui_game::Op::Read:return "Read";case ui_game::Op::Write:return "Write";case ui_game::Op::Return:return "Return";case ui_game::Op::Call:return "Call";case ui_game::Op::Emit:return "Emit";case ui_game::Op::HostCall:return "HostCall";case ui_game::Op::EndPath:return "End";}return "";}
    static std::size_t suffix(const QString& pin){bool ok=false;auto n=pin.section('.',1).toULongLong(&ok);check(ok,"GAME_UI_PIN_ID");return std::size_t(n);}
    static QString nodeId(const ui_game::Function& f,std::size_t index){check(index<f.nodes.size(),"GAME_UI_NODE_RANGE");return QString::fromStdString(f.nodes[index].authoringId);}
    static std::size_t pinIndex(const QString& id,const ui_game::Function& f){const auto node=id.section(':',0,0);for(std::size_t i=0;i<f.nodes.size();++i)if(node==QString::fromStdString(f.nodes[i].authoringId))return i;throw solum::creator::ContractError("GAME_UI_NODE_ID");}
    QString functionKey()const{return QString::fromStdString(current().graphs[0].functions[m_function].authoringId);}
    static void ensureIdentities(ui_game::Program& program,QString legacySource={}){
        auto id=[&](QString scope){return legacySource.isEmpty()?QUuid::createUuid().toString(QUuid::Id128).toStdString():documentHash((legacySource+scope).toStdString()).left(32).toStdString();};
        for(auto& graph:program.graphs){if(graph.authoringId.empty())graph.authoringId="g"+id(QString::fromStdString(graph.id));
            for(auto& f:graph.functions){if(f.authoringId.empty())f.authoringId="f"+id(QString::fromStdString(graph.id)+":"+QString::fromStdString(f.name));
                for(auto& n:f.nodes)if(n.authoringId.empty())n.authoringId="n"+std::to_string(f.nextAuthoringNode++);
            }
        }
    }
    void ensurePositions(const ui_game::Program& program){
        for(const auto& graph:program.graphs)for(const auto& f:graph.functions)for(std::size_t i=0;i<f.nodes.size();++i){
            const auto key=QString::fromStdString(f.authoringId)+":"+nodeId(f,i);
            if(!m_positions.contains(key))m_positions[key]=QPointF(50+(i%3)*255,70+(i/3)*200);
        }
    }
    const ui_game::Program& current()const{return m_editing?m_draft:m_program;}
    ui_game::Function& draftFunction(){check(m_editing,"GAME_UI_NO_DRAFT");return m_draft.graphs.at(0).functions.at(m_function);}
    struct EditorState {ui_game::Program program;QVariantMap captions;std::size_t function;QVariantMap positions;};
    void push(std::vector<EditorState>& history,const ui_game::Program& p){if(history.size()>=16)history.erase(history.begin());history.push_back({p,m_editing?m_draftCaptions:m_captions,m_function,m_positions});}
    template<class F>bool edit(F body){return guarded([&]{
        check(!m_previewActive,"GAME_UI_PREVIEW_ACTIVE");
        const EditorState before{current(),m_editing?m_draftCaptions:m_captions,m_function,m_positions};const auto positions=m_positions;const bool wasEditing=m_editing;
        if(!m_editing){m_draft=m_program;m_draftCaptions=m_captions;m_editing=true;}
        try{body();ensureIdentities(m_draft);ensurePositions(m_draft);check(ui_game::Document::encodeAuthoring(m_draft).size()<=131072,"GAME_UI_DOCUMENT_BUDGET");}catch(...){m_draft=before.program;m_draftCaptions=before.captions;m_function=before.function;m_positions=positions;m_editing=wasEditing;throw;}
        if(m_undo.size()>=16)m_undo.erase(m_undo.begin());m_undo.push_back(before);m_redo.clear();
    });}
    void fail(const std::exception& e){auto contract=dynamic_cast<const solum::creator::ContractError*>(&e);m_reason=contract?QString::fromStdString(contract->code):"GAME_UI_DOCUMENT_FAILURE";
        const QMap<QString,QString> explanations{{"GAME_UI_PIN_TYPE","Эти пины имеют несовместимые типы"},
            {"GAME_UI_SIGNATURE_INPUT_IN_USE","Сначала отсоедините изменяемый аргумент в функции и её вызовах"},
            {"GAME_UI_SIGNATURE_OUTPUT_IN_USE","Сначала отсоедините изменяемый результат в функции и её вызовах"},
            {"GAME_UI_FIXED_EVENT_SIGNATURE","Сигнатура этого события задана движком"},
            {"GAME_UI_REVISION_STALE","Граф изменился. Откройте параметры заново"},
            {"GAME_UI_FUNCTION_STALE","Функция изменилась. Откройте параметры заново"},
            {"GAME_UI_EVENT_CONFLICT","Это имя уже занято. Выберите другое"},{"GAME_REGISTER_RANGE","Подключите незаполненные входы перед запуском"},
            {"GAME_UI_CREATE_FUNCTION_FIRST","Сначала создайте функцию в меню «Добавить»"},{"GAME_UI_ENTRY_PROTECTED","Начальный узел нельзя удалить"},
            {"GAME_UI_CAPTION_BUDGET","Название: не больше 64 знаков, без управляющих символов"},
            {"GAME_VARIABLE_DUPLICATE","Переменная с этим именем уже существует"},
            {"GAME_UI_VARIABLE_VALUE","Проверьте начальное значение и выбранный тип"},
            {"GAME_UI_VARIABLE_IN_USE","Сначала удалите узлы получения и записи этой переменной"},
            {"GAME_UI_VARIABLE_TYPE_IN_USE","Тип используется узлами графа. Сначала удалите эти узлы"},
            {"GAME_UI_FUNCTION_IN_USE","На эту функцию ссылаются другие узлы. Сначала удалите вызовы"},
            {"GAME_UI_OUTPUT_IN_USE","Сначала отсоедините удаляемые выходы"},
            {"GAME_FUNCTION_DUPLICATE","Функция с этим именем уже существует"}};
        m_message=explanations.value(m_reason,"Операция отклонена: "+m_reason);
    }
    template<class F>bool guarded(F body){if(!m_ready)return false;try{m_message.clear();body();m_currentFingerprint=fingerprint();m_reason.clear();++m_revision;emit changed();return true;}catch(const std::exception& e){fail(e);emit changed();return false;}}
    QString m_path,m_message,m_reason,m_savedFingerprint,m_currentFingerprint;
    bool m_projectManaged=false;
    QString m_savedAuthoringPath,m_savedLayoutPath,m_ownerNonce=QUuid::createUuid().toString(QUuid::WithoutBraces);
    quint64 m_preparedSerial=0,m_acknowledgedSerial=0;
    bool m_ready=true,m_editing=false;int m_revision=0;std::size_t m_function=0;
    ui_game::Program m_program,m_draft;std::vector<EditorState> m_undo,m_redo;QVariantMap m_positions,m_programPositions,m_captions,m_draftCaptions;
};
