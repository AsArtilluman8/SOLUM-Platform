#pragma once
#include <cstddef>
#include <utility>
#include <vector>

namespace solum::creator {
// Document owners supply snapshots and validate edits before recording them.
// History is transient and never serialized with the authored document.
template<class State, std::size_t Limit = 16>
class AuthoringHistory final {
    static_assert(Limit > 0);
    std::vector<State> undo_, redo_;
    static void push(std::vector<State>& stack, State value) {
        if (stack.size() == Limit) stack.erase(stack.begin());
        stack.push_back(std::move(value));
    }
public:
    void record(State before) { push(undo_, std::move(before)); redo_.clear(); }
    void clear() { undo_.clear(); redo_.clear(); }
    std::size_t undoDepth() const { return undo_.size(); }
    std::size_t redoDepth() const { return redo_.size(); }
    State restore(bool redo, State current) {
        auto& from = redo ? redo_ : undo_;
        auto& to = redo ? undo_ : redo_;
        push(to, std::move(current));
        State next = std::move(from.back());
        from.pop_back();
        return next;
    }
};
} // namespace solum::creator
