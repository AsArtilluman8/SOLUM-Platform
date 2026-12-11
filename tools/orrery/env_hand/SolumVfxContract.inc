// Frame-relevant slice of SolumVfxContract. Manifest parsing and SHA-256 provenance verification stay in the
// loader (Java today); the frame logic only asks whether a verified particle system is dispatchable, so the
// C++ contract carries exactly that verified result and nothing guessed. Default: UNAVAILABLE (fail closed).
struct SolumVfxContract {
    std::string runtimeStatus = "UNAVAILABLE";
    std::string reason = "not_loaded";
    J::LinkedMap<std::string, bool> dispatchableParticleSystems;  // id -> findParticleSystem(id).isDispatchable()
    static SolumVfxContract unavailable(const std::string& r) { SolumVfxContract c; c.reason = r.empty() ? "unknown" : r; return c; }
    bool isParticleSystemDispatchable(const std::string& id) const { const bool* v = dispatchableParticleSystems.get(id); return v && *v; }
};
