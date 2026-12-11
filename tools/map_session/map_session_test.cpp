#include "SolumMapSession.h"

#include <cstdlib>
#include <iostream>

using Session = solum::creator::SolumMapSession;
using Step = Session::Step;
using State = Session::State;

#define CHECK(expr) do { if (!(expr)) { std::cerr << __LINE__ << ": " #expr "\n"; std::exit(1); } } while (false)

static constexpr Step loading[] = {Step::Read, Step::Build, Step::Destroy,
                                   Step::Post, Step::Bind, Step::FirstFrame};

static Session::Ticket take(Session& s, Step step) {
    const auto t = s.take();
    CHECK(t && t->step == step && t->map == s.map() && t->generation == s.generation());
    CHECK(s.current(*t) && !s.take());
    return *t;
}

static void finish(Session& s, Step step) {
    const auto t = take(s, step);
    CHECK(s.complete(t));
    CHECK(!s.current(t) && !s.complete(t));
}

static void load(Session& s) {
    for (auto step : loading) {
        CHECK(!s.play());
        finish(s, step);
    }
    CHECK(s.state() == State::Editor && !s.take());
}

static void projects(Session& s) {
    CHECK(s.back() && s.state() == State::Closing);
    finish(s, Step::Destroy);
    CHECK(s.state() == State::Projects && s.map().empty() && !s.take());
}

int main() {
    Session s;
    CHECK(s.state() == State::Projects && !s.play() && !s.stop() && !s.back() && !s.retry());
    CHECK(!s.open(""));
    for (const char* map : {"empty", "meadow", "restaurant"}) {
        CHECK(s.open(map));
        load(s);
        CHECK(s.play() && !s.play());
        const auto start = take(s, Step::StartPlay);
        CHECK(!s.play() && !s.open("other"));
        CHECK(s.complete(start) && s.state() == State::Playing && !s.play());
        CHECK(s.back() && s.state() == State::Stopping && !s.back());
        finish(s, Step::StopPlay);
        CHECK(s.state() == State::Editor && s.map() == map);
        CHECK(s.play());
        finish(s, Step::StartPlay);
        CHECK(s.stop() && !s.stop());
        finish(s, Step::StopPlay);
        projects(s);
    }

    // Supersession at every worker/renderer stage, including a queued Bind
    // and a late first frame. Neither old success nor old failure can advance B.
    for (auto interrupted : loading) {
        CHECK(s.open("meadow"));
        for (auto step : loading) {
            if (step == interrupted) break;
            finish(s, step);
        }
        const auto stale = take(s, interrupted);
        CHECK(s.open("restaurant") && s.generation() > stale.generation);
        for (auto step : loading) {
            const auto now = take(s, step);
            CHECK(!s.current(stale) && !s.complete(stale) && !s.complete(stale, "late error"));
            CHECK(s.complete(now));
        }
        CHECK(s.state() == State::Editor && s.map() == "restaurant");
    }

    for (auto failed : loading) {
        CHECK(s.open("restaurant"));
        for (auto step : loading) {
            if (step == failed) break;
            finish(s, step);
        }
        const auto t = take(s, failed);
        CHECK(s.complete(t, "fixture failure") && s.state() == State::Error);
        CHECK(s.error() == "fixture failure" && !s.play() && !s.take());
        CHECK(s.retry() && s.map() == "restaurant" && s.error().empty());
        CHECK(!s.current(t) && !s.retry());
        const auto retry = take(s, Step::Read);
        CHECK(s.complete(retry, "again"));
        projects(s); // «К проектам»
    }

    CHECK(s.open("restaurant"));
    CHECK(s.complete(take(s, Step::Read), "temporary read error"));
    CHECK(s.retry());
    load(s);
    CHECK(s.back());
    CHECK(s.complete(take(s, Step::Destroy), "temporary cleanup error"));
    CHECK(s.state() == State::Error);
    projects(s);

    CHECK(s.open("restaurant"));
    const auto read = take(s, Step::Read);
    projects(s);
    CHECK(!s.complete(read));
    CHECK(s.open("restaurant"));
    load(s);
    CHECK(s.play() && s.back()); // Back while Play is starting still means Stop.
    finish(s, Step::StartPlay);
    finish(s, Step::StopPlay);
    CHECK(s.state() == State::Editor);
    CHECK(s.play());
    CHECK(s.complete(take(s, Step::StartPlay), "cannot start"));
    CHECK(s.state() == State::Editor && s.error() == "cannot start");
    CHECK(s.play());
    finish(s, Step::StartPlay);
    CHECK(s.open("meadow") && s.state() == State::Stopping && s.map() == "restaurant");
    CHECK(s.complete(take(s, Step::StopPlay), "cannot stop"));
    CHECK(s.state() == State::Playing && s.map() == "restaurant");
    CHECK(s.open("meadow"));
    finish(s, Step::StopPlay);
    CHECK(s.map() == "meadow");
    load(s);
    CHECK(s.back());
    const auto closing = take(s, Step::Destroy);
    CHECK(s.open("empty") && !s.current(closing));
    load(s);
    projects(s);
    std::cout << "SolumMapSession transitions PASS\n";
}
