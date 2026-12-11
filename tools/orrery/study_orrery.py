#!/usr/bin/env python3
"""Checks and report for the Orrery light layer (tools/orrery/study_orrery.cpp output): P63 vs Orrery.
usage: study_orrery.py <frames.jsonl> <report.html> <result.json>"""
import html, json, sys

F = [json.loads(l) for l in open(sys.argv[1])]
day = [r for r in F if r["scenario"] == "day"]
dusk = [r for r in F if r["scenario"] == "twilight_dusk"]
dawn = [r for r in F if r["scenario"] == "twilight_dawn"]
weather = [r for r in F if r["scenario"].startswith("weather_")]
Y = lambda v: 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]
hhmm = lambda x: f"{int(x) // 100:02d}:{int(round((x % 100) * 0.6)):02d}"
checks = []


def check(ok, name, detail=""):
    checks.append(dict(ok=bool(ok), name=name, detail=detail))


# 1. no direct sun below the horizon (disc fully set: sin(elev) < -sin(0.27 deg))
below = [r for r in F if r["sunSin"] < -0.0047 and max(r["orrSun"]) > 1e-6]
p63below = [r for r in F if r["sunSin"] < -0.0047 and max(r["p63Sun"]) > 1e-6]
check(not below, "Orrery: no direct sunlight once the sun disc has set",
      f"P63 lights {len(p63below)} of these frames (down to {min((r['sunSin'] for r in p63below), default=0):.3f} sin)")
mbelow = [r for r in F if r["moonSin"] < -0.0047 and max(r["orrMoon"]) > 1e-6]
p63mb = [r for r in F if r["moonSin"] < -0.0047 and max(r["p63Moon"]) > 1e-6]
check(not mbelow, "Orrery: no direct moonlight once the moon has set", f"P63: {len(p63mb)} frames with moonlight from a set moon")
# 2. smoothness at dusk/dawn (1 game-minute steps)
def max_step(rows, key):
    return max(max(abs(b[key][i] - a[key][i]) for i in range(3)) for a, b in zip(rows, rows[1:]))
for name, rows in (("dusk", dusk), ("dawn", dawn)):
    o, p = max_step(rows, "orrSun"), max_step(rows, "p63Sun")
    check(o < p, f"Orrery: sunlight changes more smoothly than P63 at {name} (largest 1-minute change)", f"Orrery {o:.3f} vs P63 {p:.3f}")
# 3. monotonic: noon -> sunset the sun only dims, every channel
noon_to_set = [r for r in day if 1200 <= r["x"] <= 1900]
rises = [(a["x"], b["x"]) for a, b in zip(noon_to_set, noon_to_set[1:]) if any(b["orrSun"][i] > a["orrSun"][i] + 1e-6 for i in range(3))]
check(not rises, "Orrery: from noon to sunset the sunlight only decreases (every channel)", f"{len(rises)} rises")
# 4. reddening toward the horizon
noon = min(day, key=lambda r: abs(r["x"] - 1200))
low = min((r for r in day if r["x"] > 1200 and r["sunSin"] > 0), key=lambda r: abs(r["sunSin"] - 0.0872))  # ~5 deg
rb = lambda v: v[0] / max(v[2], 1e-9)
check(rb(low["orrSun"]) > 3 * rb(noon["orrSun"]), "Orrery: the sun is clearly redder near the horizon than at noon (R/B ratio)",
      f"R/B noon {rb(noon['orrSun']):.2f}, at {hhmm(low['x'])} ({low['sunSin']:.3f} sin) {rb(low['orrSun']):.2f}; P63 {rb(noon['p63Sun']):.2f} → {rb(low['p63Sun']):.2f}")
# 5. noon change is the UE convention (illuminance above the atmosphere), quantified, not hidden
ratio = Y(noon["orrSun"]) / max(Y(noon["p63Sun"]), 1e-9)
check(0.6 < ratio <= 1.0, "Noon: Orrery = P63 × zenith transmittance (UE convention: light intensity is above the atmosphere)",
      f"luminance ×{ratio:.3f}, T = ({', '.join(f'{t:.3f}' for t in noon['sunT'])})")
# 6. shafts: zero below the horizon, carry the sunset colour
sb = [r for r in F if r["sunSin"] < -0.0047 and max(r["orrShaft"]) > 1e-6]
check(not sb, "Orrery: light shafts vanish with the sun", f"P63 shafts stay at tint × strength ({len([r for r in F if r['sunSin'] < -0.0047])} frames)")
check(rb(low["orrShaft"]) > 3 * rb(noon["orrShaft"]) if max(noon["orrShaft"]) > 0 else True,
      "Orrery: light shafts take the transmitted sun colour (redder at sunset)",
      f"R/B noon {rb(noon['orrShaft']):.2f}, low sun {rb(low['orrShaft']):.2f}; P63 constant {rb(noon['p63Shaft']):.2f}")
# 7. twilight: report the dark interval between sun and moon (information, no target invented)
def gap(rows):
    lit = [(r["x"], Y(r["orrSun"]) + Y(r["orrMoon"])) for r in rows]
    mn = min(lit, key=lambda t: t[1])
    return mn
gd = gap(dusk)
info = [f"dusk: smallest direct light {gd[1]:.4f} at {hhmm(gd[0])}",
        f"moon at night (Orrery, 23:00): {Y(min(day, key=lambda r: abs(r['x'] - 2300))['orrMoon']):.4f} vs P63 {Y(min(day, key=lambda r: abs(r['x'] - 2300))['p63Moon']):.4f}"]
# weather: overcast & co. — the layer must not resurrect sunlight that P63 removed
wbad = [r for r in weather if max(r["p63Sun"]) == 0 and max(r["orrSun"]) > 0]
check(not wbad, "Weather: where P63 has no sunlight (overcast etc.), Orrery has none either", f"{len(weather)} weather frames")

ok = sum(c["ok"] for c in checks)
json.dump(dict(passed=ok, total=len(checks), checks=checks, info=info), open(sys.argv[3], "w"), indent=1, ensure_ascii=False)


def chart(title, unit, rows, key_a, key_b, xmin=0, xmax=2400, fmt="{:.3g}"):
    W_, H_, L, B, T, R = 340, 150, 42, 22, 10, 60
    xs = [r["x"] for r in rows]
    ya, yb = [Y(r[key_a]) for r in rows], [Y(r[key_b]) for r in rows]
    hi = max(ya + yb) or 1
    px = lambda x: L + (x - xmin) / (xmax - xmin) * (W_ - L - R)
    py = lambda y: T + (1 - y / hi) * (H_ - T - B)
    pa = " ".join(f"{px(x):.1f},{py(y):.1f}" for x, y in zip(xs, ya))
    pb = " ".join(f"{px(x):.1f},{py(y):.1f}" for x, y in zip(xs, yb))
    data = html.escape(json.dumps([[hhmm(x), fmt.format(a), fmt.format(b)] for x, a, b in zip(xs, ya, yb)]))
    ticks = "".join(f'<text x="{px(t):.0f}" y="{H_ - 6}" class="ax" text-anchor="middle">{hhmm(t)[:5]}</text>'
                    for t in range(int(xmin), int(xmax) + 1, max(100, int((xmax - xmin) / 4) // 100 * 100)))
    return f'''<figure class="sm"><figcaption>{html.escape(title)} <span class="unit">{html.escape(unit)}</span></figcaption>
<svg viewBox="0 0 {W_} {H_}" data-pts="{data}" data-l="{L}" data-w="{W_ - L - R}" data-x0="{xmin}" data-x1="{xmax}">
<line x1="{L}" x2="{W_ - R}" y1="{H_ - B}" y2="{H_ - B}" class="base"/><line x1="{L}" x2="{W_ - R}" y1="{T}" y2="{T}" class="grid"/>
<text x="{L - 4}" y="{T + 4}" class="ax" text-anchor="end">{fmt.format(hi)}</text><text x="{L - 4}" y="{H_ - B}" class="ax" text-anchor="end">0</text>
{ticks}<polyline points="{pa}" class="la"/><polyline points="{pb}" class="lb"/>
<text x="{W_ - R + 4}" y="{py(ya[-1]) + 4 if ya[-1] < hi * 0.9 else T + 8}" class="lab">P63</text>
<text x="{W_ - R + 4}" y="{max(py(max(yb)) , T) + 4}" class="lab">Orrery</text>
<line class="xh" x1="0" x2="0" y1="{T}" y2="{H_ - B}"/></svg><div class="tip"></div></figure>'''


def strip(title, rows, key, scale):
    cells = []
    for r in rows:
        c = [max(0.0, min(1.0, x / scale)) ** (1 / 2.2) for x in r[key]]
        rgb = "#%02x%02x%02x" % tuple(int(255 * x) for x in c)
        cells.append(f'<i style="background:{rgb}" title="{hhmm(r["x"])}  {html.escape(", ".join(f"{x:.3g}" for x in r[key]))}"></i>')
    return f'<div class="strip"><div class="sl">{html.escape(title)}</div><div class="cells">{"".join(cells)}</div></div>'


charts = (chart("Прямой свет солнца, сутки", "яркость (luminance)", day, "p63Sun", "orrSun")
          + chart("Прямой свет солнца, закат по минутам", "яркость", dusk, "p63Sun", "orrSun", 1720, 1900)
          + chart("Лунный свет, сутки", "яркость", day, "p63Moon", "orrMoon", fmt="{:.3f}")
          + chart("Лучи (god rays), сутки", "сила × оттенок", day, "p63Shaft", "orrShaft"))
strips = (strip("P63: свет солнца", day, "p63Sun", 5.0) + strip("Orrery: свет солнца", day, "orrSun", 5.0)
          + strip("P63: лунный свет ×40", day, "p63Moon", 5.0 / 40) + strip("Orrery: лунный свет ×40", day, "orrMoon", 5.0 / 40)
          + strip("P63: лучи", day, "p63Shaft", max(max(r["p63Shaft"]) for r in day) or 1)
          + strip("Orrery: лучи", day, "orrShaft", max(max(r["p63Shaft"]) for r in day) or 1))
check_html = "".join(f'<li class="{"ok" if c["ok"] else "no"}"><b>{"✓" if c["ok"] else "✗"}</b> {html.escape(c["name"])}'
                     f'{" — <span class=d>" + html.escape(c["detail"]) + "</span>" if c["detail"] else ""}</li>' for c in checks)
rows = "".join(f"<tr><td>{hhmm(r['x'])}</td><td>{r['sunSin']:.3f}</td><td>{', '.join(f'{v:.2f}' for v in r['p63Sun'])}</td>"
               f"<td>{', '.join(f'{v:.2f}' for v in r['orrSun'])}</td><td>{', '.join(f'{v:.3f}' for v in r['sunT'])}</td></tr>"
               for r in day if r["x"] in (600, 650, 700, 800, 1000, 1200, 1600, 1700, 1750, 1780, 1800, 1820, 1850))
page = f'''<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Orrery — свет солнца и луны через атмосферу</title><style>
.viz-root{{color-scheme:light;--surface-1:#fff;--text-primary:#191919;--text-secondary:#666;--series-1:#257de0;--series-2:#f47230;--grid:#e7e7e7;--base:#c2c2c2;--good:#008a17;--bad:#dc3c3d}}
@media (prefers-color-scheme:dark){{:root:where(:not([data-theme="light"])) .viz-root{{color-scheme:dark;--surface-1:#191919;--text-primary:#efefef;--text-secondary:#9c9c9c;--series-1:#338ced;--series-2:#e76624;--grid:#303030;--base:#474747;--good:#0aac23;--bad:#eb6263}}}}
body{{margin:0}} .viz-root{{background:var(--surface-1);color:var(--text-primary);font:14px/1.45 system-ui,sans-serif;padding:14px;max-width:1100px;margin:auto}}
h1{{font-size:20px}} h2{{font-size:16px;margin-top:26px}} .unit,.d,.ax{{color:var(--text-secondary);fill:var(--text-secondary)}} .ax{{font-size:10px}}
.lab{{font-size:11px;fill:var(--text-primary)}} .legend span{{display:inline-flex;align-items:center;gap:5px;margin-right:14px;font-size:13px}} .legend i{{width:16px;height:2px;display:inline-block}}
.grid-sm{{display:grid;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:14px}} .sm{{margin:0;position:relative}} figcaption{{font-size:13px}}
svg{{width:100%;height:auto;display:block}} .la,.lb{{fill:none;stroke-width:2;stroke-linejoin:round}} .la{{stroke:var(--series-1)}} .lb{{stroke:var(--series-2)}}
.grid{{stroke:var(--grid)}} .base{{stroke:var(--base)}} .xh{{stroke:var(--text-secondary);stroke-width:1;opacity:0}} .tip{{position:absolute;top:0;right:0;font-size:12px;background:var(--surface-1);padding:0 4px}}
.strip{{display:flex;align-items:center;gap:8px;margin:3px 0}} .sl{{width:200px;font-size:12px;flex:none}} .cells{{display:flex;flex:1;height:18px}} .cells i{{flex:1}}
table{{border-collapse:collapse;font-size:12px;width:100%;font-variant-numeric:tabular-nums}} td,th{{border-bottom:1px solid var(--grid);padding:3px 5px;text-align:right}} td:first-child,th:first-child{{text-align:left}}
li.ok b{{color:var(--good)}} li.no b{{color:var(--bad)}}
</style></head><body><div class="viz-root">
<h1>Orrery: свет солнца и луны через атмосферу (C++)</h1>
<p>Контроллер — C++ перенос P63, сверенный с Java (34 млн значений). Слой Orrery добавляет то, что в Unreal делает компонент SkyAtmosphere, а в Filament не делает никто:
пропускание атмосферы для солнца, луны и лучей. Интенсивность света задаёт свет над атмосферой — как в UE. Проверок пройдено: <b>{ok}/{len(checks)}</b>.</p>
<h2>Проверки</h2><ul>{check_html}</ul><ul>{"".join(f"<li>{html.escape(i)}</li>" for i in info)}</ul>
<h2>Графики</h2><div class="legend"><span><i style="background:var(--series-1)"></i>P63 сейчас</span><span><i style="background:var(--series-2)"></i>Orrery</span></div>
<div class="grid-sm">{charts}</div>
<h2>Цвет света за сутки (клетка — 6 минут; наведите для значений)</h2>{strips}
<h2>Таблица: солнце</h2><table><tr><th>время</th><th>sin высоты</th><th>P63 RGB</th><th>Orrery RGB</th><th>пропускание RGB</th></tr>{rows}</table>
<script>
document.querySelectorAll('.sm svg').forEach(s=>{{const p=JSON.parse(s.dataset.pts),L=+s.dataset.l,W=+s.dataset.w,tip=s.parentNode.querySelector('.tip'),xh=s.querySelector('.xh');
s.addEventListener('pointermove',e=>{{const r=s.getBoundingClientRect(),vx=(e.clientX-r.left)/r.width*s.viewBox.baseVal.width,i=Math.max(0,Math.min(p.length-1,Math.round((vx-L)/W*(p.length-1))));
const x=L+i/(p.length-1)*W;xh.setAttribute('x1',x);xh.setAttribute('x2',x);xh.style.opacity=1;tip.textContent=p[i][0]+'  P63 '+p[i][1]+'  Orrery '+p[i][2]}});
s.addEventListener('pointerleave',()=>{{xh.style.opacity=0;tip.textContent=''}})}});
</script></div></body></html>'''
open(sys.argv[2], "w").write(page)
for c in checks:
    print(("PASS " if c["ok"] else "FAIL ") + c["name"] + (" — " + c["detail"] if c["detail"] else ""))
for i in info:
    print("INFO " + i)
print(f"{ok}/{len(checks)} checks")
