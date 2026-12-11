// Hand port of SolumEnvironmentPackage (data + lookup). JSON loading stays in the package reader.
struct SolumEnvironmentPackage {
    std::string schema = "solum.environment.runtime";
    int schemaVersion = 1;
    std::string packageId = "solum.native-environment.p63";
    int deterministicSeed = 1597463007;
    float initialTime = 960.0f;
    float dawn = 600.0f;
    float dusk = 1800.0f;
    float previewDaySeconds = 240.0f;
    float sunIntensity = 18.0f;
    float sunDiskIntensity = 4.0f;
    float moonIntensity = 0.15f;
    float moonPhase = 0.62f;
    float moonScale = 0.95f;
    float starsIntensity = 0.75f;
    float lightningFrequency = 14.0f;
    float lightningSpawnPeriod = 2.0f;
    float lightningDurationMin = 1.75f;
    float lightningDurationMax = 2.2f;
    float lightningLightIntensity = 5.0f;
    float thunderDelayPerKm = 0.15f;
    float wetCoverageSeconds = 20.0f;
    float drySeconds = 90.0f;
    float puddleCoverage = 0.28f;
    float waterRoughness = 0.04f;
    J::List<SolumWeatherState> presets;
    J::LinkedMap<std::string, SolumEnvironmentQuality> qualities;
    SolumVfxContract vfxContract = SolumVfxContract::unavailable("not_loaded");
    const J::List<SolumWeatherState>& getPresets() const { return presets; }
    const J::LinkedMap<std::string, SolumEnvironmentQuality>& getQualities() const { return qualities; }
    void addPreset(const SolumWeatherState& p) { presets.push_back(p); }
    void addQuality(const SolumEnvironmentQuality& q) { qualities.put(q.name, q); }
    const SolumVfxContract& getVfxContract() const { return vfxContract; }
    void setVfxContract(const SolumVfxContract& c) { vfxContract = c; }
    // Java returns null when there are no presets; here nullptr.
    const SolumWeatherState* findPreset(const std::string& id) const {
        for (const auto& p : presets) if (id == p.id) return &p;
        return presets.empty() ? nullptr : &presets[0];
    }
    SolumEnvironmentQuality findQuality(const std::string& name) const {
        const SolumEnvironmentQuality* q = qualities.get(name);
        if (!q) q = qualities.get("Medium");
        return q ? *q : SolumEnvironmentQuality("Medium", 1100, 8, 128, 0.86f);
    }
    void validate() const {
        if (schema != "solum.environment.runtime") throw std::invalid_argument("environment_schema_mismatch");
        if (schemaVersion != 1) throw std::invalid_argument("environment_schema_version_unsupported");
        if (presets.size() != 13) throw std::invalid_argument("expected_13_weather_presets_actual_" + std::to_string(presets.size()));
        if (qualities.size() < 4) throw std::invalid_argument("quality_tiers_missing");
        for (const auto& p : presets) if (p.id.find_first_not_of(" \t\n\r") == std::string::npos) throw std::invalid_argument("weather_preset_id_missing");
    }
};
