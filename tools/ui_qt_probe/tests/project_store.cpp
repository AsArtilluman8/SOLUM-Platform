#include "../../../apps/engine/src/main/cpp/creator/SolumGameplayDocument.h"
#include "../UiProjectStore.h"
#include "../../../apps/engine/src/main/cpp/creator/SolumSceneDocument.h"
#include <QCoreApplication>
#include <QTemporaryDir>
#include <QJsonDocument>
#include <QJsonObject>
#include <iostream>

static int checks = 0;
static void expect(bool value, const char* why) {
    ++checks; if (!value) throw std::runtime_error(why);
}
static QByteArray bytesAt(const QString& path) {
    QFile file(path); if (!file.open(QIODevice::ReadOnly)) throw std::runtime_error("TEST_READ_FAILED");
    return file.readAll();
}
static void replace(const QString& path, const QByteArray& bytes) {
    QSaveFile file(path); if (!file.open(QIODevice::WriteOnly) || file.write(bytes) != bytes.size() || !file.commit())
        throw std::runtime_error("TEST_WRITE_FAILED");
}
template<class F> static void rejected(F run, const char* code) {
    try { run(); } catch (const solum::creator::ContractError& error) { expect(error.code == code, code); return; }
    throw std::runtime_error("EXPECTED_REJECTION");
}
static QByteArray graph(const std::string& id) {
    namespace game = solum::creator::game;
    game::Program program; game::Graph g; g.id = id;
    g.variables.push_back({"value", 3.0, game::Access::Public, false});
    game::Function f; f.name = "begin";
    game::Node start; start.op = game::Op::Sequence; start.branches = {1};
    f.nodes = {start, game::Node{}}; g.functions.push_back(f); g.events["BeginPlay"] = "begin";
    program.graphs.push_back(g);
    return QByteArray::fromStdString(game::Document::encodeAuthoring(program));
}
int main(int argc, char** argv) {
    QCoreApplication app(argc, argv);
    try {
        QTemporaryDir temp; expect(temp.isValid(), "TEMP_ROOT");
        UiProjectStore store(temp.path());
        solum::creator::SceneDocument meadow{"scene:12345678-1234-1234-1234-123456789abc",1,"meadow"};
        const auto mapBytes=meadow.encode();
        expect(solum::creator::SceneDocument::decode(mapBytes).mapProfile=="meadow","PACKAGED_MEADOW_NATIVE_ROUNDTRIP");
        auto wrongMap=meadow;wrongMap.mapProfile="custom_unknown";
        rejected([&]{wrongMap.encode();},"SCENE_MAP_PROFILE_UNSUPPORTED");
        auto wrongVersion=QJsonDocument::fromJson(QByteArray::fromStdString(mapBytes)).object();wrongVersion["version"]=3;
        rejected([&]{solum::creator::SceneDocument::decode(QJsonDocument(wrongVersion).toJson().toStdString());},"SCENE_VERSION_UNSUPPORTED");
        solum::creator::SceneDocument blank{meadow.id,1};
        const auto oldBlank=blank.encode();
        expect(solum::creator::SceneDocument::decode(oldBlank).encode()==oldBlank,"EMPTY_SCENE_V1_WIRE_PRESERVED");
        const auto key = UiProjectStore::newKey();
        UiProjectStore::Manifest manifest;
        manifest.projectId = "project:" + key.toStdString(); manifest.displayName = "Проект";
        manifest.createdAt = "2026-11-16T00:00:00Z"; manifest.createdBy = "editor";
        manifest.commitId = "commit:one"; manifest.revision = 1;
        // Scene participant is an explicit source-opaque fault-injection fixture.
        // The two Blueprint resources execute the real authoring codec, not a mock.
        std::vector<UiProjectStore::Payload> payloads{
            UiProjectStore::payload("scene:lab", "scene", "Laboratory", "{\"sceneFixture\":1}"),
            UiProjectStore::payload("graph:one", "blueprint.authoring", "Первый.json", graph("One")),
            UiProjectStore::payload("graph:two", "blueprint.authoring", "Второй.json", graph("Two"))};
        int acks = 0;
        auto guard = [] { return true; };
        auto ack = [&](const QString& path) { ++acks; return bytesAt(path) == payloads[0].bytes; };
        auto result = store.commit(key, manifest, payloads, {}, guard, ack);
        expect(result.published && result.acknowledged && acks == 1, "CREATE_COMPLETE");
        const auto first = store.read(key);
        expect(first.manifestHash == result.manifestHash && first.payloads.size() == 3, "READ_COMPLETE");
        expect(first.manifest.revision == 1 && first.manifest.schemaVersion == 2, "V2_REVISION");
        expect(QDir(store.contentRoot(key)+"/Maps").exists()&&QDir(store.contentRoot(key)+"/Blueprints").exists(),"STANDARD_PROJECT_DIRECTORIES_CREATED");
        auto nestedManifest=first.manifest;nestedManifest.resources[1].name="Blueprints/Ability.json";
        expect(UiProjectStore::Manifest::decode(nestedManifest.encode()).resources[1].name=="Blueprints/Ability.json","NESTED_AUTHORING_REFERENCE_ROUNDTRIP");
        nestedManifest.resources[1].name="Blueprints/../escape.json";
        rejected([&]{nestedManifest.encode();},"PROJECT_RESOURCE_NAME_INVALID");
        for (std::size_t i = 0; i < payloads.size(); ++i) expect(first.payloads[i].bytes == payloads[i].bytes, "BYTE_EXACT_REOPEN");
        for (std::size_t i = 1; i < first.payloads.size(); ++i) {
            auto program = solum::creator::game::Document::decodeAuthoring(first.payloads[i].bytes.toStdString());
            expect(program.graphs.at(0).id == (i == 1 ? "One" : "Two"), "REAL_GRAPH_REOPEN");
        }
        const auto manifestPath = temp.path() + "/" + key + "/project.json";
        const auto firstRaw = bytesAt(manifestPath);
        expect(first.manifest.mainMap.empty()&&first.manifest.mainMapId()=="scene:lab", "LEGACY_MAIN_MAP_RESOLVES_SOLE_SCENE");
        expect(QByteArray::fromStdString(first.manifest.encode())==firstRaw, "LEGACY_MANIFEST_WIRE_UNCHANGED");
        auto explicitMap=first.manifest;explicitMap.mainMap="scene:lab";
        expect(UiProjectStore::Manifest::decode(explicitMap.encode()).mainMap=="scene:lab", "EXPLICIT_MAIN_MAP_ROUNDTRIP");
        explicitMap.mainMap="graph:one";
        rejected([&]{explicitMap.encode();}, "PROJECT_MAIN_MAP_NOT_SCENE");
        explicitMap.mainMap="../MEADOW";
        rejected([&]{explicitMap.encode();}, "PROJECT_MAIN_MAP_NOT_SCENE");
        auto failed = store.commit(key, manifest, payloads, {}, guard, ack);
        expect(!failed.published && failed.reason == "PROJECT_ALREADY_EXISTS" && acks == 1, "CREATE_COLLISION");
        manifest.revision = 2; manifest.commitId = "commit:two";
        failed = store.commit(key, manifest, payloads, QString(64, '0'), guard, ack);
        expect(!failed.published && failed.reason == "PROJECT_MANIFEST_CONFLICT" && bytesAt(manifestPath) == firstRaw, "CONCURRENT_WRITER_CONFLICT");
        auto corrupt = payloads; corrupt[1].bytes.append('x');
        failed = store.commit(key, manifest, corrupt, first.manifestHash, guard, ack);
        expect(!failed.published && failed.reason == "PROJECT_PREPARED_BYTES_MISMATCH", "PREPARED_HASH_GUARD");
        failed = store.commit(key, manifest, payloads, first.manifestHash, [] { return false; }, ack);
        expect(!failed.published && failed.reason == "PROJECT_OWNER_STALE", "STALE_BEFORE_WRITE");
        int validations = 0;
        failed = store.commit(key, manifest, payloads, first.manifestHash, [&] { return ++validations < 2; }, ack);
        expect(!failed.published && failed.reason == "PROJECT_OWNER_STALE" && acks == 1 && bytesAt(manifestPath) == firstRaw, "STALE_BEFORE_PUBLICATION");
        QLockFile lock(temp.path() + "/" + key + "/.commit.lock"); lock.setStaleLockTime(0);
        expect(lock.tryLock(0), "TEST_LOCK");
        failed = store.commit(key, manifest, payloads, first.manifestHash, guard, ack);
        expect(!failed.published && failed.reason == "PROJECT_WRITER_BUSY", "WRITER_LOCK"); lock.unlock();
        // Failure during final publication, after all blob writes. Do not alter
        // the old live project: use a distinct create request and block its path.
        const auto blockedKey = UiProjectStore::newKey(); auto blocked = manifest;
        blocked.projectId = "project:" + blockedKey.toStdString(); blocked.revision = 1;
        int guards = 0;
        failed = store.commit(blockedKey, blocked, payloads, {}, [&] {
            if (++guards == 2) QDir().mkdir(temp.path() + "/" + blockedKey + "/project.json"); return true;
        }, ack);
        expect(!failed.published && failed.reason == "PROJECT_ALREADY_EXISTS" && acks == 1, "PUBLICATION_PATH_CONFLICT");
        expect(bytesAt(manifestPath) == firstRaw, "OLD_CHECKPOINT_UNCHANGED");
        // Throwing owner hooks must never turn publication into a false rollback.
        const auto throwingKey = UiProjectStore::newKey(); auto throwing = manifest;
        throwing.projectId = "project:" + throwingKey.toStdString(); throwing.revision = 1;
        auto thrown = store.commit(throwingKey, throwing, payloads, {}, guard, [](const QString&) -> bool {
            throw std::runtime_error("INJECTED_ACK_ERROR");
        });
        expect(thrown.published && !thrown.acknowledged && thrown.reason == "PROJECT_COMMITTED_ACK_PENDING", "THROWING_ACK_RETAINS_CHECKPOINT");
        expect(store.read(throwingKey).manifest.revision == 1, "THROWING_ACK_READABLE");
        failed = store.commit(key, manifest, payloads, first.manifestHash, []() -> bool {
            throw std::runtime_error("INJECTED_GUARD_ERROR");
        }, ack);
        expect(!failed.published && failed.reason == "PROJECT_HOST_OPERATION_FAILED", "THROWING_GUARD_NO_PUBLICATION");
        result = store.commit(key, manifest, payloads, first.manifestHash, guard, [](const QString&) { return false; });
        expect(result.published && !result.acknowledged && result.reason == "PROJECT_COMMITTED_ACK_PENDING", "ACK_FAILURE_IS_NOT_ROLLBACK");
        const auto second = store.read(key);
        expect(second.manifest.revision == 2 && second.manifestHash == result.manifestHash, "ACK_FAILURE_HAS_READABLE_CHECKPOINT");
        manifest.revision = 3; manifest.commitId = "commit:three";
        result = store.commit(key, manifest, payloads, second.manifestHash, guard, ack);
        expect(result.published && result.acknowledged && acks == 2, "NEXT_REVISION_AFTER_PENDING_ACK");
        const auto third = store.read(key);
        manifest.revision = 5;
        failed = store.commit(key, manifest, payloads, third.manifestHash, guard, ack);
        expect(!failed.published && failed.reason == "PROJECT_REVISION_CONFLICT", "SKIPPED_REVISION");
        manifest.revision = 4;
        failed = store.commit(key, manifest, payloads, third.manifestHash, guard, ack);
        expect(!failed.published && failed.reason == "PROJECT_COMMIT_ID_REUSED", "REUSED_COMMIT");
        manifest.commitId = "commit:four"; manifest.createdBy = "other";
        failed = store.commit(key, manifest, payloads, third.manifestHash, guard, ack);
        expect(!failed.published && failed.reason == "PROJECT_ORIGIN_CHANGED", "IMMUTABLE_ORIGIN");
        failed = store.commit(key, manifest, payloads, third.manifestHash, {}, ack);
        expect(!failed.published && failed.reason == "PROJECT_OWNER_HOOKS_REQUIRED", "NO_UNGUARDED_COMMIT");
        rejected([&] { store.read("../escape"); }, "PROJECT_STORAGE_KEY_INVALID");
        rejected([&] { store.read(key + "/../other"); }, "PROJECT_STORAGE_KEY_INVALID");
        const auto linked = UiProjectStore::newKey();
        expect(QFile::link(temp.path() + "/" + key, temp.path() + "/" + linked), "CREATE_LINK_FIXTURE");
        rejected([&] { store.read(linked); }, "PROJECT_PATH_LINK_REJECTED");
        auto edited = QJsonDocument::fromJson(bytesAt(manifestPath)).object();
        edited["projectId"] = "project:" + UiProjectStore::newKey();
        replace(manifestPath, QJsonDocument(edited).toJson(QJsonDocument::Compact));
        rejected([&] { store.read(key); }, "PROJECT_STORAGE_ID_MISMATCH");
        replace(manifestPath, QByteArray::fromStdString(third.manifest.encode()));
        const auto blobPath = temp.path() + "/" + key + "/blobs/" + QString::fromStdString(payloads[0].descriptor.sha256) + ".bin";
        auto bad = payloads[0].bytes; bad[0] = 'X'; replace(blobPath, bad);
        rejected([&] { store.read(key); }, "PROJECT_BLOB_CORRUPT");
        replace(blobPath, payloads[0].bytes);
        expect(store.read(key).manifest.revision == 3, "SOURCE_RECOVERY");
        const auto listBefore=store.listProjects();
        qint64 listedPayloadBytes=0;
        for(const auto& row:listBefore.items){qint64 expectedBytes=0;for(const auto& payload:store.read(row.key).payloads)expectedBytes+=payload.bytes.size();
            expect(row.modifiedMs>0&&row.checkpointBytes==expectedBytes,"LIST_REAL_CHECKPOINT_BYTES_AND_TIME");listedPayloadBytes+=expectedBytes;}
        expect(listBefore.checkpointBytes==listedPayloadBytes,"LIST_TOTAL_REFERENCED_BYTES_NOT_FAKE_DISK_SIZE");
        expect(listBefore.total==2&&listBefore.items.size()==2&&!listBefore.truncated,"LIST_PUBLISHED_ONLY_NO_ORPHANS_OR_LINKS");
        for(const auto& row:listBefore.items)expect(row.metadataValid&&row.version==2&&row.reason=="PROJECT_METADATA_VERIFIED_CONTENT_UNCHECKED","LIST_METADATA_NOT_CONTENT_PROOF");
        const auto pageOne=store.listProjects(1),pageTwo=store.listProjects(1,1,pageOne.generation);
        expect(pageOne.nextOffset==1&&pageTwo.nextOffset==-1&&pageOne.total==2&&pageTwo.total==2
            &&pageOne.items[0].key!=pageTwo.items[0].key,"LIST_PAGINATION_NO_DUPLICATES");
        rejected([&]{store.listProjects(1,1);},"PROJECT_LIST_GENERATION_REQUIRED");
        rejected([&]{store.listProjects(0);},"PROJECT_LIST_RANGE");
        rejected([&]{store.listProjects(65);},"PROJECT_LIST_RANGE");
        rejected([&]{store.listProjects(1,9,pageOne.generation);},"PROJECT_LIST_OFFSET_INVALID");
        auto changed=third.manifest;changed.displayName="Renamed project";
        replace(manifestPath,QByteArray::fromStdString(changed.encode()));
        rejected([&]{store.listProjects(1,1,pageOne.generation);},"PROJECT_LIST_GENERATION_STALE");
        bool renamed=false;for(const auto& row:store.listProjects().items)renamed=renamed||(row.key==key&&row.title=="Renamed project");
        expect(renamed,"LIST_FROM_REAL_CURRENT_MANIFEST");
        // Listing does not falsely claim to have read the particle/scene payload.
        const auto parked=blobPath+".parked";expect(QFile::rename(blobPath,parked),"PARK_OWN_TEST_BLOB");
        bool metadataVisible=false;for(const auto& row:store.listProjects().items)metadataVisible=metadataVisible||(row.key==key&&row.metadataValid);
        expect(metadataVisible,"LIST_CAN_SHOW_METADATA_WITH_MISSING_CONTENT");
        rejected([&]{store.read(key);},"PROJECT_FILE_INVALID");
        expect(QFile::rename(parked,blobPath),"RESTORE_OWN_TEST_BLOB");
        const auto legacyKey=UiProjectStore::newKey(),invalidKey=UiProjectStore::newKey(),orphanKey=UiProjectStore::newKey();
        expect(QDir(temp.path()).mkdir(legacyKey)&&QDir(temp.path()).mkdir(invalidKey)&&QDir(temp.path()).mkdir(orphanKey),"LIST_FIXTURE_DIRECTORIES");
        auto legacy=changed;legacy.projectId="project:"+legacyKey.toStdString();legacy.schemaVersion=1;legacy.commitId.clear();legacy.revision=0;legacy.resources.clear();
        replace(temp.path()+"/"+legacyKey+"/project.json",QByteArray::fromStdString(legacy.encode()));
        replace(temp.path()+"/"+invalidKey+"/project.json","{}");
        const auto mixed=store.listProjects();bool legacyFound=false,invalidFound=false,orphanFound=false;
        expect(mixed.checkpointBytes==-1,"LIST_UNKNOWN_TOTAL_FOR_LEGACY_OR_CORRUPT_METADATA");
        for(const auto& row:mixed.items){legacyFound=legacyFound||(row.key==legacyKey&&row.metadataValid&&row.version==1&&row.reason=="PROJECT_CHECKPOINT_MISSING");
            invalidFound=invalidFound||(row.key==invalidKey&&!row.metadataValid&&row.reason=="FIELD_MISSING");orphanFound=orphanFound||row.key==orphanKey;}
        expect(mixed.total==4&&legacyFound&&invalidFound&&!orphanFound,"LIST_LEGACY_AND_INVALID_NO_PHANTOM_PROJECT");
        const auto content=store.contentRoot(key);
        expect(content==temp.path()+"/"+key+"/content"&&QFileInfo(content).isDir(),"CONTENT_ROOT_SCOPED_TO_VALIDATED_PROJECT_KEY");
        expect(store.contentRoot(key)==content&&store.browserMetadata(key)==temp.path()+"/"+key+"/folders.json","CONTENT_SCOPE_REUSE_AND_METADATA_LOCATION");
        expect(QDir(temp.path()+"/"+throwingKey).rename("content","retained-content"),"RETAIN_CONTENT_BEFORE_LINK_FIXTURE");
        expect(QFile::link(temp.path(),temp.path()+"/"+throwingKey+"/content"),"CREATE_CONTENT_LINK_FIXTURE");
        rejected([&]{store.contentRoot(throwingKey);},"PROJECT_PATH_LINK_REJECTED");
        QTemporaryDir another;UiProjectStore differentRoot(another.path());
        rejected([&]{differentRoot.listProjects(1,0,mixed.generation);},"PROJECT_LIST_GENERATION_STALE");
        for (const auto& name : {"OWNER=", "REASON_CODE=", "INPUT_STATE=", "EXPECTED=", "ACTUAL=", "ACTION_TAKEN="})
            expect(failed.diagnostic().contains(name), "BOUNDED_CAUSAL_DIAGNOSTIC");
        std::cout << "PROJECT_STORE_CHECKS=" << checks << " PASS\n";
        return 0;
    } catch (const std::exception& error) {
        std::cerr << "PROJECT_STORE_FAIL=" << error.what() << " CHECK=" << checks << '\n'; return 2;
    }
}
