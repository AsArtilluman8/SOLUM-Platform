// Host renderer integration witness, not the Android/Filament adapter.
#include "SolumMapSession.h"
#include "SolumSceneDocument.h"

#include <chrono>
#include <filesystem>
#include <fstream>
#include <functional>
#include <future>
#include <iostream>
#include <memory>
#include <stdexcept>
#include <thread>

namespace fs = std::filesystem;
using namespace solum::creator;
using Step = SolumMapSession::Step;
using State = SolumMapSession::State;

// Existing CPU light lab; one invocation per process (the lab owns globals).
int solumLightLab(int argc, char** argv);

struct Geometry {
    std::vector<float> positions;
    std::vector<std::uint16_t> materials;
};

static std::string read(const std::string& path) {
    std::ifstream in(path, std::ios::binary);
    require(bool(in), "HOST_MAP_READ");
    std::string bytes(SceneDocument::MaxBlockoutBytes + 1, '\0');
    in.read(bytes.data(), bytes.size());
    require(!in.bad() && in.eof(), "HOST_MAP_READ_BUDGET");
    bytes.resize(in.gcount());
    return bytes;
}

static Geometry build(const std::string& bytes) {
    const auto doc = SceneDocument::decode(bytes);
    require(doc.mapProfile == "blockout" && !doc.prisms.empty() &&
            doc.instances.empty() && doc.models.empty(), "HOST_MAP_PROFILE");
    Geometry geometry;
    for (const auto& prism : doc.prisms) {
        const auto mesh = prism.cook();
        for (const auto& tri : mesh.tris) {
            for (auto v : tri.vertices)
                for (auto c : mesh.points[v]) geometry.positions.push_back(float(c));
            geometry.materials.push_back(prism.role == "ground" ? 0 : 1);
        }
    }
    return geometry;
}

static void render(const Geometry& scene, const fs::path& out) {
    const auto mesh = out / "scene.bin", config = out / "camera.txt", frame = out / "frame.bin";
    {
        std::ofstream binary(mesh, std::ios::binary);
        binary.exceptions(std::ios::badbit | std::ios::failbit);
        const std::int64_t n = scene.materials.size();
        binary.write(reinterpret_cast<const char*>(&n), sizeof(n));
        binary.write(reinterpret_cast<const char*>(scene.positions.data()), scene.positions.size()*sizeof(float));
        binary.write(reinterpret_cast<const char*>(scene.materials.data()), n*sizeof(std::uint16_t));
        binary.close();
        std::ofstream txt(config);
        txt.exceptions(std::ios::badbit | std::ios::failbit);
        txt << "mat .16 .19 .16 0 .85 0\nmat .62 .48 .34 0 .76 0\n"
               "cam arcade 8 5 15 -.43 -.21 -.88 0 1 0 52 1.5\n"
               "light 0 1 .86 .69 0 0 0 .45 -.72 -.52 2 0 0 0\n"
               "sh .39 .49 .66 .13 .17 .22 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0\n";
        txt.close();
    }
    // The lab accepts trusted, locally generated input only.
    std::string args[] = {"light-lab", config.string(), mesh.string(), "0", "720", "8", frame.string()};
    char* argv[] = {args[0].data(), args[1].data(), args[2].data(), args[3].data(),
                    args[4].data(), args[5].data(), args[6].data(), nullptr};
    require(solumLightLab(7, argv) == 0 && fs::file_size(frame) == 12 + 720*480*11*3*4,
            "HOST_MAP_FIRST_FRAME");
}

int main(int argc, char** argv) {
    try {
        require(argc == 3, "USAGE: frame_host map.json output-directory");
        const fs::path out = argv[2];
        fs::create_directories(out);
        fs::remove(out / "frame.bin");
        SolumMapSession session;
        // Open a deliberately invalid path first, then replace it while the
        // worker is in flight. Its failure must not reach the new map.
        require(session.open(out.string()), "HOST_MAP_OPEN");
        bool switchPending = true;
        std::string bytes;
        std::shared_ptr<const Geometry> prepared, posted, bound;
        using Turn = std::function<void()>;
        std::future<Turn> worker;
        Turn ui;
        while (session.state() != State::Editor && session.state() != State::Error) {
            // One event-loop turn. Never wait for read/build/render on the owner.
            if (worker.valid()) {
                if (worker.wait_for(std::chrono::milliseconds(0)) == std::future_status::ready)
                    worker.get()();
                else
                    std::this_thread::sleep_for(std::chrono::milliseconds(1)); // headless idle
                continue;
            }
            if (ui) {
                std::exchange(ui, {})();
                continue;
            }
            const auto t = session.take();
            require(bool(t), "HOST_MAP_NO_STEP");
            auto dispatch = [&](auto work, auto publish) {
                worker = std::async(std::launch::async, [&, ticket=*t, work=std::move(work), publish=std::move(publish)]() -> Turn {
                    try {
                        auto result = work();
                        return [&, ticket, result=std::move(result), publish=std::move(publish)]() mutable {
                            if (!session.current(ticket)) return;
                            publish(std::move(result));
                            session.complete(ticket);
                        };
                    } catch (const std::exception& error) {
                        return [&, ticket, failure=std::string(error.what())] { session.complete(ticket, failure); };
                    }
                });
            };
            switch (t->step) {
            case Step::Read:
                dispatch([path=t->map] { return read(path); }, [&](auto value) { bytes = std::move(value); });
                if (std::exchange(switchPending, false)) {
                    require(session.open(argv[1]) && !session.current(*t), "HOST_MAP_SUPERSESSION");
                }
                break;
            case Step::Build:
                dispatch([input=std::move(bytes)] { return std::make_shared<const Geometry>(build(input)); },
                         [&](auto value) { prepared = std::move(value); });
                break;
            case Step::FirstFrame:
                require(bool(bound), "HOST_MAP_NOT_BOUND");
                dispatch([scene=bound, out] { render(*scene, out); return true; }, [](bool) {});
                break;
            case Step::Destroy: case Step::Post: case Step::Bind:
                ui = [&, ticket=*t] {
                    if (!session.current(ticket)) return;
                    if (ticket.step == Step::Destroy) { bound.reset(); posted.reset(); }
                    if (ticket.step == Step::Post) posted = std::move(prepared);
                    if (ticket.step == Step::Bind) bound = std::move(posted);
                    session.complete(ticket);
                };
                break;
            default: throw std::logic_error("unexpected host step");
            }
        }
        require(session.state() == State::Editor, session.error().c_str());
        std::cout << "SolumMapSession first frame PASS\n";
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
