#pragma once
#include "../../apps/engine/src/main/cpp/creator/SolumProjectManifest.h"
#include <QCryptographicHash>
#include <QDir>
#include <QDirIterator>
#include <QDateTime>
#include <QFile>
#include <QFileInfo>
#include <QLockFile>
#include <QRegularExpression>
#include <QSaveFile>
#include <QUuid>
#include <functional>
#include <algorithm>

// Cold C++ project IO coordinator. ProjectManifest owns metadata semantics;
// scene/graph owners supply prepared bytes, validation and post-commit ack.
// This is NOT a scene serializer, AssetRegistry, workspace or runtime owner.
// Constructor root is a trusted private-storage capability, never a UI path.
class UiProjectStore final {
public:
    using Manifest = solum::creator::ProjectManifest;
    struct Payload { Manifest::Resource descriptor; QByteArray bytes; };
    struct Bundle { Manifest manifest; std::vector<Payload> payloads; QString manifestHash; };
    struct ProjectSummary {
        QString key,title,manifestHash,reason,mainMapId,mainMapName;
        quint64 revision=0;
        qint64 modifiedMs=0;
        qint64 checkpointBytes=-1;
        unsigned version=0;
        bool metadataValid=false;
    };
    struct ProjectPage {
        std::vector<ProjectSummary> items;
        QString generation;
        int total=0,nextOffset=-1;
        qint64 checkpointBytes=0;
        bool truncated=false;
        // Metadata listing NEVER reads/verifies scene/assets. Open calls read().
    };
    struct Result {
        bool published = false, acknowledged = false;
        QString reason, manifestHash;
        QString diagnostic() const {
            return "OWNER=UiProjectStore REASON_CODE=" + reason
                + " INPUT_STATE=PREPARED_PROJECT EXPECTED=COMPLETE_VERIFIED_COMMIT ACTUAL="
                + (published ? (acknowledged ? "COMMITTED_ACKNOWLEDGED" : "COMMITTED_ACK_PENDING") : "NOT_COMMITTED")
                + " ACTION_TAKEN=" + (published ? "KEEP_PUBLISHED_CHECKPOINT" : "KEEP_LAST_GOOD_CHECKPOINT");
        }
    };
    explicit UiProjectStore(QString trustedRoot) {
        QFileInfo root(trustedRoot);
        check(root.isDir() && !root.isSymLink(), "PROJECT_ROOT_CAPABILITY_INVALID");
        m_root = root.canonicalFilePath();
        check(!m_root.isEmpty(), "PROJECT_ROOT_CAPABILITY_INVALID");
    }
    static QString newKey() { return QUuid::createUuid().toString(QUuid::WithoutBraces); }
    static QString hash(const QByteArray& bytes) {
        return QString::fromLatin1(QCryptographicHash::hash(bytes, QCryptographicHash::Sha256).toHex());
    }
    static Payload payload(QString id, QString role, QString name, QByteArray bytes) {
        Manifest::Resource descriptor{id.toStdString(), role.toStdString(), name.toStdString(),
            hash(bytes).toStdString(), std::uint64_t(bytes.size())};
        return {std::move(descriptor), std::move(bytes)};
    }
    ProjectPage listProjects(int limit=32,int offset=0,const QString& expectedGeneration={})const{
        check(limit>0&&limit<=64&&offset>=0&&offset<=256,"PROJECT_LIST_RANGE");
        check(offset==0||!expectedGeneration.isEmpty(),"PROJECT_LIST_GENERATION_REQUIRED");
        check(QFileInfo(m_root).isDir()&&!QFileInfo(m_root).isSymLink()
            &&QFileInfo(m_root).canonicalFilePath()==m_root,"PROJECT_ROOT_CAPABILITY_CHANGED");
        ProjectPage page;std::vector<ProjectSummary> rows;
        QDirIterator directories(m_root,QDir::Dirs|QDir::NoDotAndDotDot|QDir::NoSymLinks);
        const QRegularExpression pattern("^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$");
        int scanned=0;
        while(directories.hasNext()&&scanned<256){
            directories.next();++scanned;
            const auto key=directories.fileName();if(!pattern.match(key).hasMatch())continue;
            const auto path=directories.filePath()+"/project.json";const QFileInfo file(path);
            // A failed create may leave staged blobs but no publication. Do not
            // invent a saved project from such a folder, including a directory
            // deliberately blocking the publication path.
            if(!file.exists()&&!file.isSymLink())continue;
            if(file.isDir()&&!file.isSymLink())continue;
            ProjectSummary row;row.key=key;row.title=key;row.modifiedMs=file.lastModified().toMSecsSinceEpoch();
            try{
                const auto directory=projectDirectory(key,false);
                const auto raw=readFile(directory+"/project.json",65536);row.manifestHash=hash(raw);
                const auto manifest=Manifest::decode(raw.toStdString());
                check(manifest.projectId=="project:"+key.toStdString(),"PROJECT_STORAGE_ID_MISMATCH");
                row.title=QString::fromStdString(manifest.displayName);row.version=manifest.schemaVersion;row.revision=manifest.revision;
                row.mainMapId=QString::fromStdString(manifest.mainMapId());
                for(const auto& resource:manifest.resources)if(resource.id==manifest.mainMapId())row.mainMapName=QString::fromStdString(resource.name);
                if(manifest.schemaVersion==2){row.checkpointBytes=0;for(const auto& resource:manifest.resources)row.checkpointBytes+=qint64(resource.bytes);}
                row.metadataValid=true;row.reason=row.version==2?"PROJECT_METADATA_VERIFIED_CONTENT_UNCHECKED":"PROJECT_CHECKPOINT_MISSING";
            }catch(const solum::creator::ContractError& error){row.reason=QString::fromStdString(error.code);}
            rows.push_back(std::move(row));
        }
        page.truncated=directories.hasNext();
        // Referenced checkpoint payload bytes, NOT recursive disk usage/assets.
        // Unknown/legacy metadata or a bounded scan cannot produce a false total.
        for(const auto& row:rows)if(row.checkpointBytes<0){page.checkpointBytes=-1;break;}else page.checkpointBytes+=row.checkpointBytes;
        if(page.truncated)page.checkpointBytes=-1;
        // Sort by stable key for the fingerprint, then recent-first for display.
        // Include exact manifest bytes' digest plus file time; stale pages reject
        // even when the same project count is retained after an atomic save.
        std::sort(rows.begin(),rows.end(),[](const auto& a,const auto& b){return a.key<b.key;});
        QByteArray fingerprint=m_root.toUtf8()+"\n";
        for(const auto& row:rows)fingerprint+=row.key.toUtf8()+":"+row.manifestHash.toUtf8()+":"+QByteArray::number(row.modifiedMs)+":"+row.reason.toUtf8()+"\n";
        fingerprint+=page.truncated?"TRUNCATED":"COMPLETE";
        page.generation=hash(fingerprint);page.total=int(rows.size());
        check(expectedGeneration.isEmpty()||expectedGeneration==page.generation,"PROJECT_LIST_GENERATION_STALE");
        check(offset<=page.total,"PROJECT_LIST_OFFSET_INVALID");
        std::sort(rows.begin(),rows.end(),[](const auto& a,const auto& b){return a.modifiedMs!=b.modifiedMs?a.modifiedMs>b.modifiedMs:a.key<b.key;});
        const auto end=std::min(page.total,offset+limit);
        for(int i=offset;i<end;++i)page.items.push_back(std::move(rows[std::size_t(i)]));
        if(end<page.total)page.nextOffset=end;return page;
    }
    QString blobPath(const QString& key,const QString& sha256)const{
        check(Manifest::digest(sha256.toStdString()),"PROJECT_RESOURCE_DIGEST_INVALID");
        const auto path=blobDirectory(projectDirectory(key,false),false)+"/"+sha256+".bin";
        check(QFileInfo(path).isFile()&&!QFileInfo(path).isSymLink(),"PROJECT_FILE_INVALID");return path;
    }
    QString contentRoot(const QString& key)const{
        const auto directory=projectDirectory(key,false),path=directory+"/content";
        check(!QFileInfo(path).isSymLink(),"PROJECT_PATH_LINK_REJECTED");
        if(!QFileInfo::exists(path))check(QDir(directory).mkdir("content"),"PROJECT_CONTENT_CREATE_FAILED");
        check(QFileInfo(path).isDir()&&QFileInfo(path).canonicalFilePath()==path,"PROJECT_CONTENT_UNAVAILABLE");return path;
    }
    QString browserMetadata(const QString& key)const{return projectDirectory(key,false)+"/folders.json";}
    QByteArray readPreparedBlob(const QString& key,const QString& sha256,qint64 bytes)const{
        check(bytes>0&&bytes<=1048576,"PROJECT_RESOURCE_BYTE_BUDGET");
        auto raw=readFile(blobPath(key,sha256),bytes);
        check(raw.size()==bytes&&hash(raw)==sha256,"PROJECT_BLOB_CORRUPT");return raw;
    }
    // Verifies all bytes before returning anything. Reading a project does not
    // pretend that its scene has been applied to the live world/workspace.
    Bundle read(const QString& key) const {
        const auto directory = projectDirectory(key, false);
        const auto raw = readFile(directory + "/project.json", 65536);
        Bundle result;
        result.manifest = Manifest::decode(raw.toStdString());
        check(result.manifest.schemaVersion == 2, "PROJECT_CHECKPOINT_MISSING");
        check(result.manifest.projectId == "project:" + key.toStdString(), "PROJECT_STORAGE_ID_MISMATCH");
        const auto blobs = blobDirectory(directory, false);
        for (const auto& resource : result.manifest.resources) {
            auto bytes = readFile(blobs + "/" + QString::fromStdString(resource.sha256) + ".bin", qint64(resource.bytes));
            check(std::uint64_t(bytes.size()) == resource.bytes
                && hash(bytes).toStdString() == resource.sha256, "PROJECT_BLOB_CORRUPT");
            result.payloads.push_back({resource, std::move(bytes)});
        }
        result.manifestHash = hash(raw);
        return result;
    }
    // expectedManifestHash is empty ONLY for creation. A serial host must supply
    // a current-owner/revision/lifetime guard and exact prepared-snapshot ack.
    // No optimistic dirty clearing. A failed ack after publication is reported
    // separately: rolling back a successfully published manifest would be a lie.
    Result commit(const QString& key, Manifest manifest, const std::vector<Payload>& payloads,
                  const QString& expectedManifestHash, const std::function<bool()>& stillCurrent,
                  const std::function<bool(const QString&)>& acknowledgeScene) const {
        Result result;
        try {
            check(bool(stillCurrent) && bool(acknowledgeScene), "PROJECT_OWNER_HOOKS_REQUIRED");
            check(stillCurrent(), "PROJECT_OWNER_STALE");
            check(expectedManifestHash.isEmpty() || Manifest::digest(expectedManifestHash.toStdString()), "PROJECT_EXPECTED_HASH_INVALID");
            check(manifest.projectId == "project:" + key.toStdString(), "PROJECT_STORAGE_ID_MISMATCH");
            manifest.schemaVersion = 2;
            manifest.resources.clear();
            check(!payloads.empty() && payloads.size() <= 128, "PROJECT_RESOURCE_COUNT_BUDGET");
            for (const auto& payload : payloads) manifest.resources.push_back(payload.descriptor);
            // Apply per-resource and aggregate budgets BEFORE hashing/copying
            // externally prepared bytes. All work remains bounded on rejection.
            manifest.validate();
            for (const auto& payload : payloads) {
                check(payload.bytes.size() > 0 && std::uint64_t(payload.bytes.size()) == payload.descriptor.bytes
                    && hash(payload.bytes).toStdString() == payload.descriptor.sha256, "PROJECT_PREPARED_BYTES_MISMATCH");
            }
            const auto directory = projectDirectory(key, expectedManifestHash.isEmpty());
            // A lock is per-project and held only for a bounded cold save. Never
            // wait on the render thread or steal a lock from a living writer.
            const QString lockPath = directory + "/.commit.lock";
            check(!QFileInfo(lockPath).isSymLink(), "PROJECT_LOCK_LINK_REJECTED");
            QLockFile lock(lockPath); lock.setStaleLockTime(0);
            check(lock.tryLock(0), "PROJECT_WRITER_BUSY");
            const auto manifestPath = directory + "/project.json";
            check(!QFileInfo(manifestPath).isSymLink(), "PROJECT_PATH_LINK_REJECTED");
            if (expectedManifestHash.isEmpty()) {
                check(!QFileInfo::exists(manifestPath), "PROJECT_ALREADY_EXISTS");
                check(manifest.revision == 1, "PROJECT_REVISION_CONFLICT");
            } else {
                const auto previous = read(key);
                check(previous.manifestHash == expectedManifestHash, "PROJECT_MANIFEST_CONFLICT");
                check(previous.manifest.revision < 9007199254740991ULL
                    && manifest.revision == previous.manifest.revision + 1, "PROJECT_REVISION_CONFLICT");
                check(manifest.commitId != previous.manifest.commitId, "PROJECT_COMMIT_ID_REUSED");
                check(manifest.createdAt == previous.manifest.createdAt && manifest.createdBy == previous.manifest.createdBy,
                    "PROJECT_ORIGIN_CHANGED");
            }
            const auto blobs = blobDirectory(directory, true);
            if(expectedManifestHash.isEmpty()){
                const auto content=contentRoot(key);
                for(const auto& name:QStringList{"Maps","Blueprints","Materials","Textures","Models","VFX","Animations","Audio","UI"}){
                    const QFileInfo folder(content+"/"+name);
                    check(!folder.isSymLink()&&(!folder.exists()||folder.isDir()),"PROJECT_FOLDER_CAPABILITY_INVALID");
                    if(!folder.exists())check(QDir(content).mkdir(name),"PROJECT_FOLDER_CREATE_FAILED");
                }
            }
            QString scenePath;
            for (const auto& payload : payloads) {
                const auto path = blobs + "/" + QString::fromStdString(payload.descriptor.sha256) + ".bin";
                check(!QFileInfo(path).isSymLink(), "PROJECT_PATH_LINK_REJECTED");
                if (QFileInfo::exists(path)) check(readFile(path, payload.bytes.size()) == payload.bytes, "PROJECT_BLOB_CORRUPT");
                else writeAtomic(path, payload.bytes);
                if (payload.descriptor.role == "scene") scenePath = path;
            }
            check(stillCurrent(), "PROJECT_OWNER_STALE");
            // Lock excludes cooperating writers; compare once more before the
            // ONLY publication point. Unreferenced new blobs are safe orphans,
            // never removed automatically and never visible as saved projects.
            if (!expectedManifestHash.isEmpty()) check(hash(readFile(manifestPath, 65536)) == expectedManifestHash, "PROJECT_MANIFEST_CONFLICT");
            else check(!QFileInfo::exists(manifestPath), "PROJECT_ALREADY_EXISTS");
            const auto raw = QByteArray::fromStdString(manifest.encode());
            check(raw.size() <= 65536, "PROJECT_MANIFEST_BYTE_BUDGET");
            writeAtomic(manifestPath, raw);
            result.published = true; result.manifestHash = hash(raw);
            result.acknowledged = stillCurrent() && acknowledgeScene(scenePath);
            result.reason = result.acknowledged ? "PROJECT_COMMITTED" : "PROJECT_COMMITTED_ACK_PENDING";
        } catch (const solum::creator::ContractError& error) {
            result.reason = result.published ? "PROJECT_COMMITTED_ACK_PENDING" : QString::fromStdString(error.code);
        } catch (...) {
            result.reason = result.published ? "PROJECT_COMMITTED_ACK_PENDING" : "PROJECT_HOST_OPERATION_FAILED";
        }
        return result;
    }
private:
    static void check(bool ok, const char* reason) { solum::creator::require(ok, reason); }
    QString projectDirectory(const QString& key, bool create) const {
        check(QRegularExpression("^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$").match(key).hasMatch(), "PROJECT_STORAGE_KEY_INVALID");
        check(QFileInfo(m_root).isDir() && !QFileInfo(m_root).isSymLink()
            && QFileInfo(m_root).canonicalFilePath() == m_root, "PROJECT_ROOT_CAPABILITY_CHANGED");
        const auto path = m_root + "/" + key;
        check(!QFileInfo(path).isSymLink(), "PROJECT_PATH_LINK_REJECTED");
        if (create && !QFileInfo::exists(path)) check(QDir(m_root).mkdir(key), "PROJECT_DIRECTORY_CREATE_FAILED");
        check(QFileInfo(path).isDir() && QFileInfo(path).canonicalFilePath() == path, "PROJECT_DIRECTORY_UNAVAILABLE");
        return path;
    }
    static QString blobDirectory(const QString& directory, bool create) {
        const auto path = directory + "/blobs";
        check(!QFileInfo(path).isSymLink(), "PROJECT_PATH_LINK_REJECTED");
        if (create && !QFileInfo::exists(path)) check(QDir(directory).mkdir("blobs"), "PROJECT_BLOBS_CREATE_FAILED");
        check(QFileInfo(path).isDir() && QFileInfo(path).canonicalFilePath() == path, "PROJECT_BLOBS_UNAVAILABLE");
        return path;
    }
    static QByteArray readFile(const QString& path, qint64 budget) {
        QFileInfo info(path);
        check(info.isFile() && !info.isSymLink() && info.size() > 0 && info.size() <= budget, "PROJECT_FILE_INVALID");
        QFile file(path); check(file.open(QIODevice::ReadOnly), "PROJECT_FILE_READ_FAILED");
        const auto bytes = file.read(budget + 1);
        check(bytes.size() == info.size() && file.atEnd(), "PROJECT_FILE_CHANGED");
        return bytes;
    }
    static void writeAtomic(const QString& path, const QByteArray& bytes) {
        check(!QFileInfo(path).isSymLink(), "PROJECT_PATH_LINK_REJECTED");
        QSaveFile file(path); file.setDirectWriteFallback(false);
        check(file.open(QIODevice::WriteOnly) && file.write(bytes) == bytes.size() && file.commit(), "PROJECT_ATOMIC_WRITE_FAILED");
    }
    QString m_root;
};
