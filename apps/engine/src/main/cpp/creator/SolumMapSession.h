#pragma once

#include <cstdint>
#include <optional>
#include <string>
#include <utility>

namespace solum::creator {

// Single owner (UI event loop). Workers return receipts to that owner; they
// never touch this object or the live scene. Map IDs are opaque to navigation.
class SolumMapSession final {
public:
    enum class State { Projects, Reading, Building, Destroying, Posting, Binding,
                       FirstFrame, Editor, StartingPlay, Playing, Stopping, Closing, Error };
    enum class Step { Read, Build, Destroy, Post, Bind, FirstFrame, StartPlay, StopPlay };
    struct Ticket {
        std::uint64_t generation;
        Step step;
        std::string map;
    };

    State state() const { return state_; }
    const std::string& map() const { return map_; }
    const std::string& error() const { return error_; }
    std::uint64_t generation() const { return generation_; }

    bool open(std::string map) {
        // Stop is a separate renderer turn. Do not lose ownership of a Play
        // instance by invalidating its start/stop receipt mid-transition.
        if (map.empty() || state_ == State::StartingPlay || state_ == State::Stopping)
            return false;
        ++generation_;
        error_.clear();
        if (state_ == State::Playing) {
            switchTo_ = std::move(map);
            enter(State::Stopping);
        } else {
            map_ = std::move(map);
            enter(State::Reading);
        }
        return true;
    }

    bool play() {
        if (state_ != State::Editor) return false;
        ++generation_;
        error_.clear();
        enter(State::StartingPlay);
        return true;
    }

    bool stop() {
        if (state_ != State::Playing) return false;
        ++generation_;
        error_.clear();
        enter(State::Stopping);
        return true;
    }

    bool back() {
        if (state_ == State::Playing) return stop();
        if (state_ == State::StartingPlay) {
            afterStartStop_ = true;
            return true;
        }
        if (state_ == State::Stopping || state_ == State::Projects || state_ == State::Closing)
            return false;
        ++generation_;
        error_.clear();
        enter(State::Closing);
        return true;
    }

    bool retry() { return state_ == State::Error && open(map_); }

    // Claim a step exactly once. Schedule each renderer step separately. Read
    // and Build run off the UI loop; Post enqueues a prepared scene and Bind
    // attaches it. FirstFrame completes only on a frame receipt, not on Bind.
    std::optional<Ticket> take() {
        const auto step = expected();
        if (!step || issued_) return std::nullopt;
        Ticket ticket{generation_, *step, map_};
        issued_ = true;
        return ticket;
    }

    // Check immediately before touching live renderer state and again when
    // accepting a receipt. A stale worker result is disposed of by its caller.
    bool current(const Ticket& ticket) const {
        return issued_ && generation_ == ticket.generation && map_ == ticket.map &&
               expected() == ticket.step;
    }

    bool complete(const Ticket& ticket, std::string failure = {}) {
        if (!current(ticket)) return false;
        if (!failure.empty()) {
            error_ = std::move(failure);
            // Backend contract: failed StartPlay leaves edit mode intact;
            // failed StopPlay leaves Play intact so the user can stop again.
            if (state_ == State::StartingPlay || state_ == State::Stopping) {
                switchTo_.clear();
                afterStartStop_ = false;
                enter(state_ == State::StartingPlay ? State::Editor : State::Playing);
            } else enter(State::Error);
            return true;
        }
        switch (state_) {
        case State::Reading: enter(State::Building); break;
        case State::Building: enter(State::Destroying); break;
        case State::Destroying: enter(State::Posting); break;
        case State::Posting: enter(State::Binding); break;
        case State::Binding: enter(State::FirstFrame); break;
        case State::FirstFrame: enter(State::Editor); break;
        case State::StartingPlay:
            enter(State::Playing);
            if (std::exchange(afterStartStop_, false)) stop();
            break;
        case State::Stopping:
            if (switchTo_.empty()) enter(State::Editor);
            else {
                map_ = std::exchange(switchTo_, {});
                enter(State::Reading);
            }
            break;
        case State::Closing: map_.clear(); enter(State::Projects); break;
        default: return false;
        }
        return true;
    }

private:
    void enter(State state) { state_ = state; issued_ = false; }
    std::optional<Step> expected() const {
        switch (state_) {
        case State::Reading: return Step::Read;
        case State::Building: return Step::Build;
        case State::Destroying: case State::Closing: return Step::Destroy;
        case State::Posting: return Step::Post;
        case State::Binding: return Step::Bind;
        case State::FirstFrame: return Step::FirstFrame;
        case State::StartingPlay: return Step::StartPlay;
        case State::Stopping: return Step::StopPlay;
        default: return std::nullopt;
        }
    }

    State state_ = State::Projects;
    std::uint64_t generation_ = 0;
    std::string map_, error_, switchTo_;
    bool issued_ = false;
    bool afterStartStop_ = false;
};

} // namespace solum::creator
