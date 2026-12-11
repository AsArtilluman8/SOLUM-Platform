#pragma once
#include <QObject>
#include <QDir>
#include <QDirIterator>
#include <QFileInfo>
#include <QImageReader>
#include <QUrl>
#include <QDateTime>
#include <QStringList>
#include <QVariantList>
#include <QVariantMap>
#include <QSaveFile>
#include <QJsonDocument>
#include <QJsonObject>
#include <QJsonArray>
#include <QRegularExpression>
#include <QUuid>
#include <QGuiApplication>
#include <QClipboard>
#include <QSet>
#include <functional>
#include <algorithm>
#include <memory>
#include <QThread>
#include <QCryptographicHash>
#include "../../apps/engine/src/main/cpp/creator/SolumCreatorContract.h"

// Disposable filesystem presentation, NOT the engine asset registry or importer.
// Only one explicitly provided resource root; no phone/repository discovery scan.
class UiFileBrowser final : public QObject {
    Q_OBJECT
    Q_PROPERTY(QVariantList rows READ rows NOTIFY changed)
    Q_PROPERTY(QVariantList treeRows READ treeRows NOTIFY changed)
    Q_PROPERTY(QString folder READ folder NOTIFY changed)
    Q_PROPERTY(QString query READ query NOTIFY changed)
    Q_PROPERTY(QString filter READ filter NOTIFY changed)
    Q_PROPERTY(QString sort READ sort NOTIFY changed)
    Q_PROPERTY(QVariantMap selected READ selected NOTIFY selectionChanged)
    Q_PROPERTY(QString state READ state NOTIFY changed)
    Q_PROPERTY(QString message READ message NOTIFY changed)
    Q_PROPERTY(bool truncated READ truncated NOTIFY changed)
    Q_PROPERTY(bool writable READ writable NOTIFY changed)
    Q_PROPERTY(QString scope READ scope NOTIFY scopeChanged)
    Q_PROPERTY(bool canRestore READ canRestore NOTIFY changed)
public:
    class PreparedScope final {
        friend class UiFileBrowser;
        QString owner,fromScope;QByteArray before,targetMetadata;
        std::unique_ptr<UiFileBrowser> candidate;
    };
    explicit UiFileBrowser(QString root,QObject *parent=nullptr,QString metadata={}):QObject(parent),m_root(QFileInfo(root).canonicalFilePath()),m_metadata(std::move(metadata)) {
        if(!m_metadata.isEmpty())loadMetadata();refresh();
    }
    bool writable() const {return !m_metadata.isEmpty();}
    QString scope()const{return m_scope;}
    QString root()const{return m_root;}
    PreparedScope prepareScope(QString root,QString metadata={}){
        solum::creator::require(QThread::currentThread()==thread(),"UI_BROWSER_SCOPE_WRONG_THREAD");
        solum::creator::require(!m_previousScope,"UI_BROWSER_SCOPE_ACTIVE");
        const QFileInfo directory(root);
        solum::creator::require(directory.isDir()&&!directory.isSymLink(),"UI_BROWSER_SCOPE_ROOT_INVALID");
        PreparedScope result;result.owner=m_owner;result.fromScope=m_scope;result.before=scopeState();
        result.targetMetadata=metadataBytes(metadata);
        result.candidate=std::make_unique<UiFileBrowser>(directory.canonicalFilePath(),nullptr,std::move(metadata));
        solum::creator::require(result.candidate->m_healthy,"UI_BROWSER_SCOPE_METADATA_INVALID");return result;
    }
    bool preparedScopeCurrent(const PreparedScope& value)const{
        if(QThread::currentThread()!=thread()||m_previousScope||value.owner!=m_owner||value.fromScope!=m_scope
            ||!value.candidate||value.before!=scopeState())return false;
        const auto& candidate=*value.candidate;
        if(QFileInfo(candidate.m_root).isSymLink()||QFileInfo(candidate.m_root).canonicalFilePath()!=candidate.m_root)return false;
        try{return metadataBytes(candidate.m_metadata)==value.targetMetadata;}catch(const solum::creator::ContractError&){return false;}
    }
    void activateScope(PreparedScope&& value){
        solum::creator::require(preparedScopeCurrent(value),"UI_BROWSER_SCOPE_STALE");
        swapScope(*value.candidate);m_previousScope=std::move(value.candidate);m_activatedState=scopeState();
        emit scopeChanged();emit selectionChanged();emit changed();
    }
    bool canRollbackScope()const{return QThread::currentThread()==thread()&&m_previousScope&&scopeState()==m_activatedState;}
    void rollbackScope(){
        solum::creator::require(canRollbackScope(),"UI_BROWSER_SCOPE_ROLLBACK_STALE");
        swapScope(*m_previousScope);m_previousScope.reset();m_activatedState.clear();
        emit scopeChanged();emit selectionChanged();emit changed();
    }
    void finishScope(){
        solum::creator::require(QThread::currentThread()==thread()&&m_previousScope,"UI_BROWSER_SCOPE_NOT_ACTIVE");
        m_previousScope.reset();m_activatedState.clear();
    }
    bool canRestore() const {return !m_trash.isEmpty();}
    void setReferencedFolderCheck(std::function<bool(const QString&)> check){m_referencedFolder=std::move(check);}
    Q_INVOKABLE bool copyPath(QString relative) {
        const auto path=resolve(relative);if(path.isEmpty()||!QGuiApplication::clipboard())return refuse("COPY_PATH_UNAVAILABLE","Путь недоступен");
        QGuiApplication::clipboard()->setText(QDir::toNativeSeparators(path));
        m_message="Путь скопирован";emit changed();return true;
    }
    Q_INVOKABLE bool createFolder(QString name) {
        if(!editable()||!validName(name))return refuse("FOLDER_NAME_INVALID","Название: 1–64 знака, без /, \\, точек в начале и конце");
        const auto relative=child(name),path=QDir(m_root).filePath(relative);
        if(QFileInfo::exists(path))return refuse("FOLDER_EXISTS","Такое имя уже занято");
        if(!QDir().mkdir(path))return refuse("FOLDER_CREATE_FAILED","Не удалось создать папку");
        ++m_mutationSerial;refresh();m_message="Папка создана";emit changed();return true;
    }
    Q_INVOKABLE bool renameFolder(QString relative,QString name) {
        return updateFolder(std::move(relative),std::move(name),{});
    }
    Q_INVOKABLE bool updateFolder(QString relative,QString name,QString color) {
        if(!editable()||!validName(name)||!mutableFolder(relative))return refuse("FOLDER_RENAME_INVALID","Выберите доступную папку и корректное имя");
        if(!color.isEmpty()&&!QRegularExpression("^#[0-9A-Fa-f]{6}$").match(color).hasMatch())return refuse("FOLDER_COLOR_INVALID","Цвет: #RRGGBB");
        const QString next=child(name);if(relative==next)return color.isEmpty()?true:setFolderColor(relative,color);
        if(m_referencedFolder&&m_referencedFolder(relative))return refuse("FOLDER_RESOURCE_REFERENCES","Папка содержит ресурсы проекта. Перемещение с обновлением ссылок пока недоступно; цвет можно менять.");
        if(QFileInfo::exists(QDir(m_root).filePath(next)))return refuse("FOLDER_EXISTS","Такое имя уже занято");
        auto colors=relocatedColors(relative,next);auto trash=m_trash;
        for(int i=0;i<trash.size();++i){auto entry=trash[i].toMap();const auto source=entry["from"].toString();
            if(source.startsWith(relative+"/")){entry["from"]=next+source.mid(relative.size());trash[i]=entry;}}
        if(!color.isEmpty())colors[next]=color.toLower();
        if(!QDir(m_root).rename(relative,next))return refuse("FOLDER_RENAME_FAILED","Не удалось переименовать папку");
        if(!saveMetadata(colors,trash)){
            if(!QDir(m_root).rename(next,relative))m_healthy=false;
            return refuse("FOLDER_METADATA_SAVE_FAILED","Не удалось сохранить изменение. Обновите список и проверьте папку.");
        }
        refresh();m_message="Папка переименована";emit changed();return true;
    }
    Q_INVOKABLE bool setFolderColor(QString relative,QString color) {
        if(!editable()||!mutableFolder(relative)||!QRegularExpression("^#[0-9A-Fa-f]{6}$").match(color).hasMatch())return refuse("FOLDER_COLOR_INVALID","Выберите папку и цвет в формате #RRGGBB");
        auto colors=m_colors;colors[relative]=color.toLower();
        if(!saveMetadata(colors,m_trash))return false;
        refresh();m_message="Цвет папки сохранён";emit changed();return true;
    }
    // Deletion is a same-root rename, never recursive erase. User data stays recoverable.
    Q_INVOKABLE bool trashFolder(QString relative) {
        if(!editable()||!mutableFolder(relative))return refuse("FOLDER_DELETE_INVALID","Корневую папку и ссылки нельзя удалить");
        if(m_referencedFolder&&m_referencedFolder(relative))return refuse("FOLDER_RESOURCE_REFERENCES","Папка содержит ресурсы проекта. Сначала удалите или перенесите их через владельца ресурса.");
        if(m_trash.size()>=32)return refuse("TRASH_FULL","В корзине 32 папки. Восстановите нужные; автоматического удаления нет.");
        const QString id=QUuid::createUuid().toString(QUuid::WithoutBraces),next=".solum-trash/"+id;
        const QFileInfo bin(QDir(m_root).filePath(".solum-trash"));
        if(bin.isSymLink()||(bin.exists()&&!bin.isDir())||!QDir(m_root).mkpath(".solum-trash"))return refuse("TRASH_UNAVAILABLE","Корзина недоступна");
        auto trash=m_trash;trash<<QVariantMap{{"from",relative},{"to",next}};
        auto colors=relocatedColors(relative,next);
        if(!QDir(m_root).rename(relative,next))return refuse("TRASH_MOVE_FAILED","Не удалось переместить папку в корзину");
        if(!saveMetadata(colors,trash)){
            if(!QDir(m_root).rename(next,relative))m_healthy=false;
            return false;
        }
        refresh();m_message="Папка в корзине. Её можно восстановить.";emit changed();return true;
    }
    Q_INVOKABLE bool restoreLastFolder() {
        if(!editable()||m_trash.isEmpty())return refuse("TRASH_EMPTY","Корзина пуста");
        if(QFileInfo(QDir(m_root).filePath(".solum-trash")).isSymLink())return refuse("TRASH_UNAVAILABLE","Корзина заменена ссылкой; восстановление заблокировано");
        auto trash=m_trash;const auto item=trash.last().toMap();const QString from=item["from"].toString(),to=item["to"].toString();
        const QFileInfo destination(QDir(m_root).filePath(from));
        if(destination.exists()||destination.isSymLink()||resolve(QFileInfo(from).path()=="."?QString():QFileInfo(from).path()).isEmpty()
            ||!safeRelative(to)||QFileInfo(QDir(m_root).filePath(to)).isSymLink()||resolve(to).isEmpty())return refuse("RESTORE_CONFLICT","Исходное место занято или недоступно. Файлы в корзине сохранены.");
        auto colors=relocatedColors(to,from);trash.removeLast();
        if(!QDir(m_root).rename(to,from))return refuse("RESTORE_FAILED","Не удалось восстановить папку");
        if(!saveMetadata(colors,trash)){if(!QDir(m_root).rename(from,to))m_healthy=false;return false;}
        refresh();m_message="Папка восстановлена вместе с содержимым и цветом";emit changed();return true;
    }
    QVariantList rows() const { return m_rows; }
    QVariantList treeRows() const { return m_tree; }
    Q_INVOKABLE bool toggleTree(QString relative) {
        if(resolve(relative).isEmpty()||!QFileInfo(resolve(relative)).isDir())return refuse("FOLDER_UNAVAILABLE","Папка недоступна");
        if(m_expanded.contains(relative))m_expanded.remove(relative);
        else {if(m_expanded.size()>=32)return refuse("TREE_EXPANSION_BUDGET","Сверните другую ветку дерева");m_expanded.insert(relative);}
        refresh();return true;
    }
    QString folder() const { return m_folder; }
    QString query() const { return m_query; }
    QString filter() const { return m_filter; }
    QString sort() const { return m_sort; }
    QVariantMap selected() const { return m_selected; }
    QString state() const { return m_state; }
    QString message() const { return m_message; }
    bool truncated() const { return m_truncated; }
    Q_INVOKABLE bool setQuery(QString value) {
        if(value.size()>128)return refuse("QUERY_TOO_LONG","Поиск ограничен 128 символами");
        if(value==m_query)return true;m_query=std::move(value);refresh(false);return true;
    }
    Q_INVOKABLE bool setFilter(QString value) {
        if(value!="all"&&value!="images"&&value!="models"&&value!="folders")return refuse("FILTER_UNKNOWN","Неизвестный фильтр");
        m_filter=std::move(value);refresh(false);return true;
    }
    Q_INVOKABLE bool setSort(QString value) {
        if(value!="name"&&value!="size"&&value!="recent")return refuse("SORT_UNKNOWN","Неизвестная сортировка");
        m_sort=std::move(value);refresh(false);return true;
    }
    Q_INVOKABLE bool navigate(QString relative) {
        if(relative==".solum-trash"||relative.startsWith(".solum-trash/"))return refuse("TRASH_PRIVATE","Для восстановления используйте «Вернуть папку»");
        QString canonical=resolve(relative);
        if(canonical.isEmpty()||!QFileInfo(canonical).isDir())return refuse("FOLDER_UNAVAILABLE","Папка недоступна или вне разрешённого корня");
        m_folder=relativeToRoot(canonical);m_query.clear();m_selected.clear();
        QString ancestor=m_folder;while(!ancestor.isEmpty()){ancestor=QFileInfo(ancestor).path();if(ancestor==".")ancestor.clear();if(m_expanded.size()<32)m_expanded.insert(ancestor);}
        emit selectionChanged();refresh();return true;
    }
    Q_INVOKABLE bool up() {
        if(m_folder.isEmpty())return false;
        return navigate(QFileInfo(m_folder).path()=="."?QString():QFileInfo(m_folder).path());
    }
    Q_INVOKABLE bool activate(QString relative) {
        const QString canonical=resolve(relative);
        if(canonical.isEmpty())return refuse("FILE_UNAVAILABLE","Файл удалён или ссылка ведёт за пределы папки");
        QFileInfo info(canonical);
        if(info.isDir())return navigate(relative);
        if(!info.isFile()||!info.isReadable())return refuse("FILE_UNREADABLE","Нет доступа к файлу");
        m_selected=describe(info,relativeToRoot(canonical));
        const QString preview=imagePreview(info);
        m_selected["previewUrl"]=preview;
        m_selected["status"]=preview.isEmpty()?"FILE_SELECTED_NO_RENDER_PREVIEW":"SOURCE_IMAGE_PREVIEW";
        m_message="Исходный файл; не импортирован в реестр движка";
        emit selectionChanged();emit changed();return true;
    }
    Q_INVOKABLE void refresh(bool updateTree=true) {
        if(updateTree)refreshTree();
        m_rows.clear();m_truncated=false;
        const QString current=resolve(m_folder);
        if(current.isEmpty()||!QFileInfo(current).isDir()||!QFileInfo(current).isReadable()) {
            m_state="FOLDER_UNAVAILABLE";m_message="Папка недоступна. Вернитесь в корень ресурсов.";emit changed();return;
        }
        QDirIterator iterator(current,QDir::AllEntries|QDir::NoDotAndDotDot|QDir::Hidden,QDirIterator::NoIteratorFlags);
        int scanned=0;
        while(iterator.hasNext()) {
            if(scanned++>=256) {m_truncated=true;break;}
            iterator.next();const QFileInfo info=iterator.fileInfo();
            const QString relative=QDir(m_root).relativeFilePath(info.absoluteFilePath());
            if(info.fileName()==".solum-trash")continue;
            const QString canonical=resolve(relative);
            const bool safe=!canonical.isEmpty();
            const QString type=kind(info);
            if(!m_query.isEmpty()&&!info.fileName().contains(m_query,Qt::CaseInsensitive))continue;
            if(m_filter=="folders"&&!info.isDir())continue;
            if(m_filter=="images"&&!info.isDir()&&type!="image"&&type!="vector")continue;
            if(m_filter=="models"&&!info.isDir()&&type!="model")continue;
            auto row=describe(info,relative);row["safe"]=safe;row["editable"]=writable()&&mutableFolder(relative);
            row["folderColor"]=m_colors.value(relative,"#247581");row["status"]=safe?"SOURCE_FILE":"BROKEN_OR_EXTERNAL_LINK";
            // Bounded presentation metadata, never decode pixels or recurse on a UI frame.
            if(safe){
                const QFileInfo source(canonical);
                row["previewUrl"]=imagePreview(source);
                if(source.isDir()&&source.isReadable()){
                    QDirIterator children(canonical,QDir::AllEntries|QDir::NoDotAndDotDot|QDir::Hidden,QDirIterator::NoIteratorFlags);
                    bool contents=false;
                    while(children.hasNext()){children.next();if(children.fileName()!=".solum-trash"){contents=true;break;}}
                    row["hasContents"]=contents;
                }
            }
            m_rows<<row;
        }
        std::sort(m_rows.begin(),m_rows.end(),[&](const QVariant &a,const QVariant &b){
            const auto x=a.toMap(),y=b.toMap();
            if(x["directory"].toBool()!=y["directory"].toBool())return x["directory"].toBool();
            if(m_sort=="size"&&x["bytes"]!=y["bytes"])return x["bytes"].toLongLong()>y["bytes"].toLongLong();
            if(m_sort=="recent"&&x["modified"]!=y["modified"])return x["modified"].toLongLong()>y["modified"].toLongLong();
            return QString::compare(x["name"].toString(),y["name"].toString(),Qt::CaseInsensitive)<0;
        });
        if(!m_selected.isEmpty()&&resolve(m_selected["path"].toString()).isEmpty()) {m_selected.clear();emit selectionChanged();}
        m_state=m_rows.isEmpty()?"EMPTY":"READY";
        m_message=m_truncated?"Показана часть папки: предел 256 записей. Уточните папку.":m_rows.isEmpty()?"Ничего не найдено. Измените поиск или фильтр.":QString::number(m_rows.size())+" элементов · поиск в текущей папке";
        emit changed();
    }
 signals:
    void scopeChanged();
    void changed();
    void selectionChanged();
 private:
    static QByteArray metadataBytes(const QString& path){
        if(path.isEmpty())return "READ_ONLY";
        const QFileInfo info(path);
        solum::creator::require(!info.isSymLink()&&info.dir().exists()&&info.dir().canonicalPath()==info.dir().absolutePath(),"UI_BROWSER_SCOPE_METADATA_PATH");
        if(!info.exists())return "ABSENT";
        QFile file(path);solum::creator::require(info.isFile()&&file.open(QIODevice::ReadOnly)&&file.size()<=131072,"UI_BROWSER_SCOPE_METADATA_INVALID");
        const auto bytes=file.read(131073);solum::creator::require(bytes.size()<=131072&&file.atEnd(),"UI_BROWSER_SCOPE_METADATA_INVALID");return "FILE:"+bytes;
    }
    QByteArray scopeState()const{
        auto expanded=m_expanded.values();std::sort(expanded.begin(),expanded.end());
        const auto raw=QJsonDocument(QJsonObject{{"scope",m_scope},{"root",m_root},{"metadata",m_metadata},{"folder",m_folder},
            {"query",m_query},{"filter",m_filter},{"sort",m_sort},{"selected",QJsonObject::fromVariantMap(m_selected)},
            {"colors",QJsonObject::fromVariantMap(m_colors)},{"trash",QJsonArray::fromVariantList(m_trash)},
            {"expanded",QJsonArray::fromStringList(expanded)},{"healthy",m_healthy},{"mutation",QString::number(m_mutationSerial)}}).toJson(QJsonDocument::Compact);
        return QCryptographicHash::hash(raw,QCryptographicHash::Sha256);
    }
    void swapScope(UiFileBrowser& other){
        using std::swap;swap(m_root,other.m_root);swap(m_folder,other.m_folder);swap(m_query,other.m_query);
        swap(m_filter,other.m_filter);swap(m_sort,other.m_sort);swap(m_state,other.m_state);swap(m_message,other.m_message);
        swap(m_metadata,other.m_metadata);swap(m_tree,other.m_tree);swap(m_expanded,other.m_expanded);swap(m_colors,other.m_colors);
        swap(m_trash,other.m_trash);swap(m_healthy,other.m_healthy);swap(m_rows,other.m_rows);swap(m_selected,other.m_selected);
        swap(m_truncated,other.m_truncated);swap(m_scope,other.m_scope);swap(m_mutationSerial,other.m_mutationSerial);
    }
    static bool validName(const QString &name){
        if(name.isEmpty()||name.size()>64||name!=name.trimmed()||name.startsWith('.')||name.endsWith('.')||name.contains('/')||name.contains('\\'))return false;
        for(const auto c:name)if(c.unicode()<32)return false;return true;
    }
    static bool safeRelative(const QString &path){return !path.isEmpty()&&!QDir::isAbsolutePath(path)&&QDir::cleanPath(path)==path&&!path.split('/').contains("..");}
    QString child(const QString &name) const {return m_folder.isEmpty()?name:m_folder+"/"+name;}
    bool mutableFolder(const QString &relative) const {
        if(!safeRelative(relative)||QFileInfo(relative).path()!=(m_folder.isEmpty()?".":m_folder)||relative.startsWith(".solum-trash"))return false;
        const QFileInfo info(QDir(m_root).filePath(relative));
        return !info.isSymLink()&&info.isDir()&&resolve(relative)==info.absoluteFilePath();
    }
    bool editable(){if(!writable()||!m_healthy||m_root.isEmpty()||resolve(m_folder).isEmpty())return refuse("FOLDER_READ_ONLY","Папка только для чтения или файл оформления повреждён");return true;}
    QVariantMap relocatedColors(const QString &from,const QString &to) const {
        auto colors=m_colors;
        for(auto it=m_colors.cbegin();it!=m_colors.cend();++it)if(it.key()==from||it.key().startsWith(from+"/")){colors.remove(it.key());colors[to+it.key().mid(from.size())]=it.value();}
        return colors;
    }
    bool saveMetadata(const QVariantMap &colors,const QVariantList &trash) {
        const auto bytes=QJsonDocument(QJsonObject{{"schema",1},{"owner","SOLUM_UI_FOLDER_METADATA"},{"colors",QJsonObject::fromVariantMap(colors)},{"trash",QJsonArray::fromVariantList(trash)}}).toJson();
        if(bytes.size()>128*1024)return refuse("FOLDER_METADATA_BUDGET","Лимит оформления папок достигнут");
        QSaveFile file(m_metadata);if(!file.open(QIODevice::WriteOnly)||file.write(bytes)!=bytes.size()||!file.commit())return refuse("FOLDER_METADATA_WRITE","Не удалось сохранить оформление папок");
        m_colors=colors;m_trash=trash;++m_mutationSerial;return true;
    }
    void loadMetadata() {
        if(!QFileInfo::exists(m_metadata))return;
        QFile file(m_metadata);QJsonParseError error;
        if(!file.open(QIODevice::ReadOnly)||file.size()>128*1024){m_healthy=false;return;}
        const auto obj=QJsonDocument::fromJson(file.readAll(),&error).object();
        if(error.error!=QJsonParseError::NoError||obj["schema"]!=1||obj["owner"]!="SOLUM_UI_FOLDER_METADATA"||!obj["colors"].isObject()||!obj["trash"].isArray()){m_healthy=false;return;}
        const auto colors=obj["colors"].toObject().toVariantMap();const auto trash=obj["trash"].toArray().toVariantList();
        for(auto it=colors.cbegin();it!=colors.cend();++it)if(!safeRelative(it.key())||!QRegularExpression("^#[0-9a-f]{6}$").match(it.value().toString()).hasMatch()){m_healthy=false;return;}
        if(trash.size()>32){m_healthy=false;return;}
        for(const auto &v:trash){const auto entry=v.toMap();if(!safeRelative(entry["from"].toString())||entry["from"].toString().startsWith(".solum-trash")||!QRegularExpression("^\\.solum-trash/[0-9a-f-]{36}$").match(entry["to"].toString()).hasMatch()){m_healthy=false;return;}}
        m_colors=colors;m_trash=trash;
    }
    QString resolve(QString relative) const {
        if(m_root.isEmpty()||QDir::isAbsolutePath(relative))return {};
        const QString candidate=QFileInfo(QDir(m_root).filePath(relative)).canonicalFilePath();
        if(candidate==m_root||candidate.startsWith(m_root+QDir::separator()))return candidate;
        return {};
    }
    QString relativeToRoot(QString canonical) const { return canonical==m_root?QString():QDir(m_root).relativeFilePath(canonical); }
    static QString kind(const QFileInfo &info) {
        if(info.isDir())return "folder";
        const QString ext=info.suffix().toLower();
        if(QStringList{"png","jpg","jpeg","webp"}.contains(ext))return "image";
        if(ext=="svg")return "vector";
        if(QStringList{"glb","gltf","obj","fbx"}.contains(ext))return "model";
        return "file";
    }
    static QString imagePreview(const QFileInfo &info) {
        if(kind(info)!="image"||!info.isFile()||!info.isReadable()||info.size()>8*1024*1024)return {};
        QImageReader reader(info.absoluteFilePath());const QSize size=reader.size();
        if(!size.isValid()||qint64(size.width())*size.height()>16*1024*1024)return {};
        return QUrl::fromLocalFile(info.absoluteFilePath()).toString();
    }
    static QVariantMap describe(const QFileInfo &info,const QString &relative) {
        return {{"name",info.fileName()},{"path",relative},{"directory",info.isDir()},{"kind",kind(info)},
            {"bytes",info.isDir()?qint64(0):info.size()},{"modified",info.lastModified().toMSecsSinceEpoch()}};
    }
    bool refuse(QString reason,QString human) {m_state=std::move(reason);m_message=std::move(human);emit changed();return false;}
    void refreshTree() {
        m_tree.clear();if(m_root.isEmpty())return;
        int scanned=0;
        std::function<void(const QString&,int)> visit=[&](const QString& relative,int depth){
            if(m_tree.size()>=128||depth>8)return;
            const auto path=resolve(relative);if(path.isEmpty())return;
            QDirIterator children(path,QDir::Dirs|QDir::NoDotAndDotDot|QDir::NoSymLinks|QDir::Readable,QDirIterator::NoIteratorFlags);
            const bool hasChildren=children.hasNext();
            m_tree.push_back(QVariantMap{{"path",relative},{"name",relative.isEmpty()?QString::fromUtf8("Файлы проекта"):QFileInfo(path).fileName()},{"depth",depth},{"expanded",m_expanded.contains(relative)},{"hasChildren",hasChildren},{"folderColor",m_colors.value(relative,"#247581")}});
            if(!m_expanded.contains(relative))return;
            QStringList paths;while(children.hasNext()&&scanned<256){children.next();++scanned;const auto child=QDir(m_root).relativeFilePath(children.filePath());if(child!=".solum-trash"&&!child.startsWith(".solum-trash/"))paths.push_back(child);}
            std::sort(paths.begin(),paths.end(),[](const auto& a,const auto& b){return QString::compare(a,b,Qt::CaseInsensitive)<0;});
            for(const auto& child:paths)visit(child,depth+1);
        };
        visit("",0);
    }
    QString m_root,m_folder,m_query,m_filter="all",m_sort="name",m_state,m_message,m_metadata;
    QVariantList m_tree;QSet<QString> m_expanded{QString()};
    QVariantMap m_colors;
    QVariantList m_trash;
    bool m_healthy=true;
    QVariantList m_rows;
    QVariantMap m_selected;
    bool m_truncated=false;
    QString m_scope=QUuid::createUuid().toString(QUuid::WithoutBraces),m_owner=QUuid::createUuid().toString(QUuid::WithoutBraces);
    QByteArray m_activatedState;std::unique_ptr<UiFileBrowser> m_previousScope;
    quint64 m_mutationSerial=0;
    std::function<bool(const QString&)> m_referencedFolder;
};
