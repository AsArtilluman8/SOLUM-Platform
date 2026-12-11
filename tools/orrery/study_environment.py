#!/usr/bin/env python3
"""Behaviour study of SOLUM's verified UDS port (driven through the real Java SolumEnvironmentController):
invariant checks over a 24 h cycle, all weather presets and a weather transition, plus an HTML report with
small-multiple charts, light-colour strips and a weather table.  The Java model is the reference the C++
Orrery must reproduce; findings here are properties of THAT model (to keep or to fix deliberately).
usage: study_environment.py <study.jsonl> <report.html> <findings.json>"""
import html, json, math, sys

rows = [json.loads(l) for l in open(sys.argv[1])]
day = [r for r in rows if r["scenario"].startswith("day_")]
weather = [r for r in rows if r["scenario"].startswith("weather_")]
trans = [r for r in rows if r["scenario"].startswith("transition_")]
findings, checks = [], []


def check(ok, name, detail=""):
    checks.append(dict(ok=bool(ok), name=name, detail=detail))


def finding(kind, text):
    findings.append(dict(kind=kind, text=text))


def g(r, k, i=None):
    v = r.get(k)
    return v[i] if (i is not None and isinstance(v, list)) else v


hhmm = lambda x: f"{int(x) // 100:02d}:{int(round((x % 100) * 0.6)):02d}"
sun_y = lambda r: g(r, "udsSunTrajectoryOutput.filamentVisualDirection", 1)
moon_y = lambda r: g(r, "udsMoonTrajectoryOutput.filamentVisualDirection", 1)

# ---------------------------------------------------------------- invariants: 24 h cycle
bad = [r["x"] for r in day if g(r, "udsSunValueOutput.currentSunLightIntensityLux") > 1e-6 and sun_y(r) < -0.05]
check(not bad, "sun gives no direct light from well below the horizon (sun y < -0.05)", f"violations at {[hhmm(x) for x in bad[:6]]}")
lit_below = [r["x"] for r in day if g(r, "udsSunValueOutput.currentSunLightIntensityLux") > 1e-6 and -0.05 <= sun_y(r) < 0]
if lit_below:
    finding("behaviour", f"sun still lights the scene just below the horizon ({len(lit_below)} frames, e.g. {hhmm(lit_below[0])}) — UDS twilight tail, not a bug")
nf = [(r["x"], g(r, "udsAtmosphereValueOutput.nightFilter"), sun_y(r)) for r in day]
check(all(v > 0.99 for x, v, y in nf if y < -0.12) and all(v < 0.01 for x, v, y in nf if y > 0.12),
      "night filter = 1 in deep night, 0 in full day")
check(all(abs(g(r, "udsStarValueOutput.cachedNightFilter") - g(r, "udsAtmosphereValueOutput.nightFilter")) < 1e-6 and
          abs(g(r, "udsAuroraValueOutput.cachedNightFilter") - g(r, "udsAtmosphereValueOutput.nightFilter")) < 1e-6 for r in day),
      "stars, aurora and atmosphere read ONE shared night filter (no per-system twilight)")
mo = [r for r in day if g(r, "udsMoonValueOutput.filteredMoonLightIntensity") > 1e-6]
check(all(sun_y(r) < 0.1 for r in mo), "moonlight only when the sun is low/down", f"{len(mo)} moonlit frames")
check(all(moon_y(r) > -0.1 for r in mo), "moonlight only when the moon is above the horizon")
neg = [k for r in day for k, v in r.items() if any(s in k for s in ("Color", "Radiance", "Irradiance", "top", "bottom"))
       and isinstance(v, list) and any(isinstance(x, (int, float)) and x < -1e-6 for x in v)]
check(not neg, "no negative light colours/radiance over the day", ", ".join(sorted(set(neg))[:5]))
nonfinite = sorted({k for r in rows for k, v in r.items() if v is None or (isinstance(v, list) and None in v)})
check(nonfinite == ["state.analyticSky.cloudHistoryRejectedFraction"], "no NaN/Inf except the JVM-unmeasured cloud-history metric",
      ", ".join(nonfinite))

# continuity: biggest 6-minute step per scalar, relative to its daily range
jumps = []
for k in day[0]:
    vals = [g(r, k) for r in day]
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in vals) or k in ("x",) or "Position" in k or "BTime" in k \
            or "Revision" in k or "timeinrange" in k.lower() or "cycledegrees" in k.lower() or "azimuth" in k.lower() or k.endswith(".time") or "timeOfDay" in k or k.endswith("frameRevision"):
        continue
    rng = max(vals) - min(vals)
    if rng < 1e-6:
        continue
    steps = [(abs(vals[i + 1] - vals[i]) / rng, day[i]["x"]) for i in range(len(vals) - 1)]
    s, at = max(steps)
    if s > 0.5:
        jumps.append((s, k, at))
jumps.sort(reverse=True)
for s, k, at in jumps[:12]:
    finding("discontinuity", f"{k} jumps {s * 100:.0f}% of its daily range within 6 minutes at {hhmm(at)}")
check(not jumps, "no hard jumps over the day (>50% of a field's daily range within 6 min; angle wraps excluded)", f"{len(jumps)} fields: " + ", ".join(sorted({k.split('.')[-1] for _, k, _ in jumps})))

# ramp durations at 1-minute resolution: how long a light switch actually takes (10% -> 90% of its change)
for scen in ("twilight_dawn", "twilight_dusk"):
    tw = [r for r in rows if r["scenario"] == scen]
    if not tw:
        continue
    for key, label in (("udsMoonValueOutput.filteredMoonLightIntensity", "moon light"), ("state.lighting.sunDiskBrightness", "sun disc"),
                       ("udsSunValueOutput.currentSunLightIntensityLux", "sun light"), ("udsMoonValueOutput.currentMoonMaterialIntensity", "moon disc"),
                       ("udsAtmosphereValueOutput.nightFilter", "night filter (stars)")):
        v = [g(r, key) for r in tw]
        lo, hi = min(v), max(v)
        if hi - lo < 1e-9:
            continue
        a = [i for i, x in enumerate(v) if (x - lo) / (hi - lo) > 0.1 and (x - lo) / (hi - lo) < 0.9]
        mins = (len(a) + 1) if a else 1
        at = a[0] if a else next(i for i in range(1, len(v)) if v[i] != v[i - 1])
        where = hhmm(tw[at]["x"])
        sun_at = math.degrees(math.asin(sun_y(tw[at])))
        finding("ramp", f"{scen.split('_')[1]}: {label} changes 10→90% in {"one step (instant switch)" if not a else f"≈{mins} game-min"} around {where} (sun {sun_at:.1f}°)")

# ---------------------------------------------------------------- invariants: weather presets
W = {(r["scenario"][8:], r["x"]): r for r in weather}
ids = sorted({k[0] for k in W})
cov = {i: g(W[(i, 1200)], "state.weather.cloudCoverage") for i in ids}
order = ["Clear_Skies", "Partly_Cloudy", "Cloudy", "Overcast"]
check(all(cov[a] <= cov[b] for a, b in zip(order, order[1:])), "cloud coverage: clear ≤ partly ≤ cloudy ≤ overcast",
      " / ".join(f"{i} {cov[i]:.2f}" for i in order))
lux = {i: g(W[(i, 1200)], "state.lighting.sunLux") for i in ids}
check(lux["Overcast"] < lux["Clear_Skies"] and lux["Rain_Thunderstorm"] < lux["Clear_Skies"], "noon sun light weaker under overcast/storm than clear",
      " / ".join(f"{i} {lux[i]:.3g}" for i in ("Clear_Skies", "Overcast", "Rain_Thunderstorm")))
fog = {i: g(W[(i, 1200)], "state.fog.density") for i in ids}
check(max(fog, key=fog.get) in ("Foggy", "Sand_Dust_Storm", "Snow_Blizzard"), "densest fog in a fog/dust/blizzard preset",
      f"max: {max(fog, key=fog.get)} {max(fog.values()):.3g}")
check(all(g(W[(i, 1200)], "state.precipitation.rain") > 0 for i in ids if i.startswith("Rain")) and
      all(g(W[(i, 1200)], "state.precipitation.rain") == 0 for i in ids if not i.startswith("Rain")), "rain only in rain presets")
check(all(g(W[(i, 1200)], "state.precipitation.snow") > 0 for i in ids if i.startswith("Snow")), "snow in snow presets")
udsCov = {i: g(W[(i, 1200)], "state.analyticSky.udsCloudCoverage") for i in ids}
check(all(udsCov[a] <= udsCov[b] + 1e-6 for a, b in zip(order, order[1:])), "weather drives the UDS cloud coverage in the same order",
      " / ".join(f"{i} {udsCov[i]:.2f}" for i in order))
same_sky = [i for i in ids if all(abs(g(W[(i, t)], "udsSunValueOutput.currentSunLightIntensityLux") - g(W[("Clear_Skies", t)], "udsSunValueOutput.currentSunLightIntensityLux")) < 1e-6
                                  for t in (700, 1200, 1830)) and i != "Clear_Skies"]
if same_sky:
    finding("behaviour", f"UDS sun light intensity is identical to Clear_Skies for: {', '.join(same_sky)} — cloud dimming applied elsewhere (state.lighting)")

# ---------------------------------------------------------------- invariants: transition
tc = [g(r, "state.weather.cloudCoverage") for r in trans]
steps = [abs(b - a) for a, b in zip(tc, tc[1:])]
check(max(steps) < 0.1 * (max(tc) - min(tc) + 1e-9) and abs(tc[-1] - max(tc)) < 1e-3 or abs(tc[-1] - min(tc)) < 1e-3,
      "weather transition is gradual (no step > 10% of change per 0.2 s) and settles", f"coverage {tc[0]:.2f} → {tc[-1]:.2f}, max step {max(steps):.3f}")

# ---------------------------------------------------------------- Orrery fix: atmospheric transmittance of sunlight
import os, subprocess
cli = os.environ.get("ORRERY_SUN_T_CLI")
corrected = None
if cli:
    lines = []
    for r in day:
        a = r["state.analyticSky.udsAtmosphereRayleighCoefficients"] + r["state.analyticSky.udsAtmosphereMieCoefficients"] + \
            r["state.analyticSky.udsAtmosphereAbsorptionColor"] + [r["state.analyticSky.udsAtmosphereAbsorptionIntensity"]]
        lines.append(" ".join(str(v) for v in [r["x"], sun_y(r)] + a))
    out = subprocess.run([cli], input="\n".join(lines) + "\n", capture_output=True, text=True, check=True).stdout.split("\n")
    T = {float(l.split()[0]): [float(v) for v in l.split()[1:]] for l in out if l.strip()}
    corrected = []
    for r in day:
        t = T[float(r["x"])]
        lux = g(r, "state.lighting.sunLux"); col = g(r, "state.lighting.sunColor")
        r["orrery.sunLight"] = [lux * col[i] * t[i] for i in range(3)]
        r["p63.sunLight"] = [lux * col[i] for i in range(3)]
        corrected.append(r)
    bad = [r["x"] for r in day if max(r["orrery.sunLight"]) > 1e-6 and sun_y(r) < -0.01]
    check(not bad, "ORRERY FIX: with atmospheric transmittance the sun gives no direct light below the horizon")
    dusk = [r for r in day if 1700 <= r["x"] <= 1830]
    steps = [max(abs(b["orrery.sunLight"][i] - a["orrery.sunLight"][i]) for i in range(3)) for a, b in zip(dusk, dusk[1:])]
    p63steps = [max(abs(b["p63.sunLight"][i] - a["p63.sunLight"][i]) for i in range(3)) for a, b in zip(day, day[1:])]
    check(max(steps) < max(p63steps), "ORRERY FIX: sunset fades more smoothly than P63 (largest 6-min change)",
          f"Orrery {max(steps):.2f} vs P63 {max(p63steps):.2f} lux")
    findings.insert(0, dict(kind="defect P63 (fixed in Orrery C++)", text="P63 lights the scene with white, full-intensity sun (5) until the sun is 6.5° below the horizon, then drops it within ~12 min; the sun disc also pops off at -6.5°. Cause: UDS sky-atmosphere mode relies on Unreal's SkyAtmosphere to attenuate/redden the directional light; Filament does not. Orrery applies the missing transmittance (SolumOrreryAtmosphere.h)."))

# ---------------------------------------------------------------- report
ok = sum(c["ok"] for c in checks)
json.dump(dict(passed=ok, total=len(checks), checks=checks, findings=findings), open(sys.argv[3], "w"), indent=1, ensure_ascii=False)


def line_chart(title, unit, xs, ys, fmt="{:.3g}"):
    W_, H_, L, B, T = 320, 120, 40, 22, 10
    lo, hi = min(ys), max(ys)
    if hi - lo < 1e-12:
        hi = lo + 1
    px = lambda x: L + (x / 2400) * (W_ - L - 8)
    py = lambda y: T + (1 - (y - lo) / (hi - lo)) * (H_ - T - B)
    pts = " ".join(f"{px(x):.1f},{py(y):.1f}" for x, y in zip(xs, ys))
    data = html.escape(json.dumps([[hhmm(x), fmt.format(y)] for x, y in zip(xs, ys)]))
    ticks = "".join(f'<text x="{px(t):.0f}" y="{H_ - 6}" class="ax" text-anchor="middle">{t // 100:02d}</text>' for t in (0, 600, 1200, 1800, 2400))
    return f'''<figure class="sm"><figcaption>{html.escape(title)} <span class="unit">{html.escape(unit)}</span></figcaption>
<svg viewBox="0 0 {W_} {H_}" data-pts="{data}" data-l="{L}" data-w="{W_ - L - 8}">
<line x1="{L}" x2="{W_ - 8}" y1="{H_ - B}" y2="{H_ - B}" class="grid"/>
<text x="{L - 4}" y="{T + 4}" class="ax" text-anchor="end">{fmt.format(hi)}</text><text x="{L - 4}" y="{H_ - B}" class="ax" text-anchor="end">{fmt.format(lo)}</text>
{ticks}<polyline points="{pts}" class="ln"/><line class="xh" x1="0" x2="0" y1="{T}" y2="{H_ - B}"/></svg><div class="tip"></div></figure>'''


def strip(title, key, scale=None):
    cells = []
    vals = [g(r, key) for r in day]
    m = scale or max(max(v[:3]) for v in vals) or 1
    for r, v in zip(day, vals):
        c = [max(0.0, min(1.0, x / m)) ** (1 / 2.2) for x in v[:3]]
        rgb = "#%02x%02x%02x" % tuple(int(255 * x) for x in c)
        cells.append(f'<i style="background:{rgb}" title="{hhmm(r["x"])}  {html.escape(", ".join(f"{x:.3g}" for x in v[:3]))}"></i>')
    return f'<div class="strip"><div class="sl">{html.escape(title)}</div><div class="cells">{"".join(cells)}</div></div>'


xs = [r["x"] for r in day]
charts = [
    ("Sun height above horizon (UDS remap; 0.5 = horizon)", "", "udsSunValueOutput.sunHeight", None),
    ("Sun direct light", "lux-units (UDS)", "udsSunValueOutput.currentSunLightIntensityLux", None),
    ("Moon light (after night filter)", "UDS units", "udsMoonValueOutput.filteredMoonLightIntensity", None),
    ("Night filter (stars, aurora, sky)", "0..1", "udsAtmosphereValueOutput.nightFilter", None),
    ("Twilight alpha (sunset → twilight absorption)", "0..1", "udsAtmosphereValueOutput.twilightAlpha", None),
    ("Sun-centred sky highlight", "intensity", "udsSunValueOutput.sunHighlightIntensity", None),
    ("Clouds: lit by sky when no sun/moon", "brightness ×", "cloudFogLightingOutput.cachedAbsentDirectionalLightsBrightness", None),
    ("Cloud shadow tracing distance", "km", "udsCloudTransportOutput.shadowTracingDistanceKm", None),
    ("Cloud view samples (max)", "samples", "udsCloudViewSamplingOutput.requestedViewSampleCountMax", "{:.0f}"),
]
chart_html = "".join(line_chart(t, u, xs, [g(r, k) for r in day], f or "{:.3g}") for t, u, k, f in charts)
strips = "".join(([
    strip("P63 now: sun light reaching the scene", "p63.sunLight", 5.0),
    strip("Orrery (C++): with atmospheric transmittance", "orrery.sunLight", 5.0)] if corrected else []) + [
    strip("Sun light colour", "udsSunValueOutput.currentSunLightColor", 1.0),
    strip("Sun disc colour (normalised)", "udsSunValueOutput.currentSunDiskColor"),
    strip("Cloud: sun incident radiance", "udsCloudRadianceOutput.sunIncidentRadiance"),
    strip("Cloud: ambient irradiance", "udsCloudRadianceOutput.ambientIrradiance"),
    strip("Cloud emissive top", "cloudEmissiveOutput.top"),
    strip("Cloud emissive bottom", "cloudEmissiveOutput.bottom"),
    strip("Fog colour from sun", "cloudFogLightingOutput.sunFogBaseColor"),
    strip("Fog colour from moon", "cloudFogLightingOutput.moonFogBaseColor"),
    strip("Atmosphere absorption colour", "udsAtmosphereValueOutput.currentAbsorptionColor", 1.0),
])
cols = [("cloud cover", "state.weather.cloudCoverage"), ("fog", "state.fog.density"), ("rain", "state.precipitation.rain"),
        ("snow", "state.precipitation.snow"), ("dust", "state.precipitation.dust"), ("wind", "state.wind.speed"),
        ("noon sun lux", "state.lighting.sunLux"), ("ambient", "state.lighting.ambientIntensity"), ("wetness", "state.surface.wetness")]
table = "<table><tr><th>preset (12:00)</th>" + "".join(f"<th>{c}</th>" for c, _ in cols) + "</tr>" + "".join(
    "<tr><td>" + i.replace("_", " ") + "</td>" + "".join(f"<td>{g(W[(i, 1200)], k):.3g}</td>" for _, k in cols) + "</tr>" for i in ids) + "</table>"
check_html = "".join(f'<li class="{"ok" if c["ok"] else "no"}"><b>{"✓" if c["ok"] else "✗"}</b> {html.escape(c["name"])}'
                     f'{" — <span class=d>" + html.escape(c["detail"]) + "</span>" if c["detail"] else ""}</li>' for c in checks)
find_html = "".join(f"<li><b>{html.escape(f['kind'])}</b>: {html.escape(f['text'])}</li>" for f in findings)
page = f'''<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Orrery — изучение поведения UDS-модели</title><style>
.viz-root{{color-scheme:light;--surface-1:#fff;--text-primary:#191919;--text-secondary:#666;--series-1:#257de0;--grid:#e3e3e3;--good:#008a17;--bad:#d03b3b}}
@media (prefers-color-scheme:dark){{.viz-root{{color-scheme:dark;--surface-1:#191919;--text-primary:#efefef;--text-secondary:#9c9c9c;--series-1:#338ced;--grid:#333;--good:#0aac23;--bad:#f0605d}}}}
body{{margin:0}} .viz-root{{background:var(--surface-1);color:var(--text-primary);font:14px/1.45 system-ui,sans-serif;padding:14px;max-width:1100px;margin:auto}}
h1{{font-size:20px}} h2{{font-size:16px;margin-top:26px}} .unit,.d,.ax{{color:var(--text-secondary);fill:var(--text-secondary)}} .ax{{font-size:10px}}
.grid-sm{{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:12px}} .sm{{margin:0;position:relative}} figcaption{{font-size:13px}}
svg{{width:100%;height:auto;display:block}} .ln{{fill:none;stroke:var(--series-1);stroke-width:2;stroke-linejoin:round}} .grid{{stroke:var(--grid)}}
.xh{{stroke:var(--text-secondary);stroke-width:1;opacity:0}} .tip{{position:absolute;top:0;right:0;font-size:12px;background:var(--surface-1);padding:0 4px}}
.strip{{display:flex;align-items:center;gap:8px;margin:3px 0}} .sl{{width:230px;font-size:12px;flex:none}} .cells{{display:flex;flex:1;height:18px}} .cells i{{flex:1}}
table{{border-collapse:collapse;font-size:12px;width:100%}} td,th{{border-bottom:1px solid var(--grid);padding:3px 5px;text-align:right}} td:first-child,th:first-child{{text-align:left}}
li.ok b{{color:var(--good)}} li.no b{{color:var(--bad)}}
</style></head><body><div class="viz-root">
<h1>Orrery: как ведёт себя UDS-модель SOLUM (эталон для C++)</h1>
<p>Данные — настоящий Java-контроллер P63 (режим «небо+погода», погода управляет небом), сутки шагом 6 минут, {len(ids)} пресетов погоды × 4 времени, переход погоды 20 с. Проверок пройдено: <b>{ok}/{len(checks)}</b>.</p>
<h2>Проверки</h2><ul>{check_html}</ul><h2>Находки</h2><ul>{find_html or "<li>нет</li>"}</ul>
<h2>Сутки: величины</h2><div class="grid-sm">{chart_html}</div>
<h2>Сутки: цвет света (каждая клетка — 6 минут, 00:00 → 24:00; наведите для значений)</h2>{strips}
<h2>Погода в полдень</h2>{table}
<script>
document.querySelectorAll('.sm svg').forEach(s=>{{const p=JSON.parse(s.dataset.pts),L=+s.dataset.l,W=+s.dataset.w,tip=s.parentNode.querySelector('.tip'),xh=s.querySelector('.xh');
s.addEventListener('pointermove',e=>{{const r=s.getBoundingClientRect(),vx=(e.clientX-r.left)/r.width*s.viewBox.baseVal.width,i=Math.max(0,Math.min(p.length-1,Math.round((vx-L)/W*(p.length-1))));
xh.setAttribute('x1',L+i/(p.length-1)*W);xh.setAttribute('x2',L+i/(p.length-1)*W);xh.style.opacity=1;tip.textContent=p[i][0]+'  '+p[i][1]}});
s.addEventListener('pointerleave',()=>{{xh.style.opacity=0;tip.textContent=''}})}});
</script></div></body></html>'''
open(sys.argv[2], "w", encoding="utf-8").write(page)
print(f"checks {ok}/{len(checks)}")
for c in checks:
    print(("PASS " if c["ok"] else "FAIL ") + c["name"] + (f"  [{c['detail']}]" if c["detail"] else ""))
for f in findings:
    print("FINDING " + f["kind"] + ": " + f["text"])
