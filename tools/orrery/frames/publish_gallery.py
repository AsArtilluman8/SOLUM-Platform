#!/usr/bin/env python3
"""Copies the CPU sky frames to the owner's Download folder and writes a P63-vs-Orrery gallery page.
usage: publish_gallery.py <frames dir> <download dir> [note]"""
import json, os, shutil, sys, datetime
src, dst = sys.argv[1], sys.argv[2]
note = sys.argv[3] if len(sys.argv) > 3 else ""
os.makedirs(dst, exist_ok=True)
for f in os.listdir(src):
    if f.endswith(".png"):
        shutil.copy2(os.path.join(src, f), os.path.join(dst, f))
def rows(name):
    p = os.path.join(src, name)
    return {(r["scenario"], r["view"]): r for r in map(json.loads, open(p))} if os.path.exists(p) else {}
p63, orr, orr2 = rows("frames.jsonl"), rows("orrery.jsonl"), rows("orrery2.jsonl")
cap = {"night_0000": "00:00 ночь", "predawn_0500": "05:00 до рассвета", "dawn_0600": "06:00 рассвет", "morning_0700": "07:00 утро",
       "noon_1200": "12:00 полдень", "evening_1700": "17:00 вечер", "sunset_1800": "18:00 закат", "dusk_1830": "18:30 сумерки",
       "dusk_1900": "19:00 сумерки", "night_2200": "22:00 ночь"}
view = {"pano": "панорама 360°", "sun": "на солнце, 70°", "moon": "на луну, 70°"}
h = ['<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Orrery sky frames</title>',
     '<style>body{background:#111;color:#ddd;font:15px sans-serif;margin:10px}img{width:100%;display:block;border-radius:5px}'
     '.pair{display:grid;grid-template-columns:1fr;gap:4px;margin-bottom:22px}.t{color:#aaa;font-size:13px;margin:2px 0 6px}h3{margin:6px 0 2px}</style>',
     f'<h2>Небо: P63 → Orrery (кадры на CPU)</h2><p>Обновлено {datetime.datetime.now():%d.%m %H:%M}. {note}</p>',
     '<p><b>1. P63</b>: как в приложении, экспозиция 1.0. <b>2. Orrery v1</b>: шейдер P63, множитель неба взят из полудня '
     'и не меняется в течение дня, автоэкспозиция как в UDS (UE Histogram, EV100 от −10 до 20, кривая Exposure_Compensation_Curve из UDS). '
     '<b>3. Orrery v2</b>: физическая атмосфера, та же модель, что UE SkyAtmosphere, через которую рисует UDS (Hillaire 2020: '
     'многократное рассеяние, тень Земли, солнце и луна как два источника света), коэффициенты из UDS, та же автоэкспозиция. '
     'Солнце, луна, звёзды и аврора — функции шейдера P63. Облака здесь не наложены. Ниже горизонта в v2 чёрное, там будет сцена.</p>']
for key in sorted(set(p63) | set(orr) | set(orr2), key=lambda k: (["pano", "sun", "moon"].index(k[1]), k[0])):
    s, v = key
    h.append(f'<h3>{cap.get(s, s)} · {view[v]}</h3><div class="pair">')
    if key in p63:
        r = p63[key]; h.append(f'<img src="{s}_{v}.png"><div class="t">1. P63 · средняя яркость {r["meanL"]:.3g}</div>')
    if key in orr:
        r = orr[key]; h.append(f'<img src="{s}_{v}_orrery.png"><div class="t">2. Orrery v1 · средняя яркость {r["meanL"]:.3g} · '
                               f'экспозиция ×{r["exposure"]:.3g} (EV100 {r["avgEv100"]:.2f}, компенсация {r["compEv"]:+.2f})</div>')
    if key in orr2:
        r = orr2[key]; h.append(f'<img src="{s}_{v}_orrery2.png"><div class="t">3. Orrery v2 (физическая атмосфера) · средняя яркость {r["meanL"]:.3g} · '
                                f'экспозиция ×{r["exposure"]:.3g} (EV100 {r["avgEv100"]:.2f}, компенсация {r["compEv"]:+.2f})</div>')
    h.append('</div>')
open(os.path.join(dst, "index.html"), "w").write("\n".join(h))
# self-contained copy: Android browsers do not load file:// images next to the page
import subprocess
subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../docs/embed_images.py"),
                os.path.join(dst, "index.html"), os.path.join(dst, "ОТКРЫТЬ_index_embedded.html")], check=True)
print(dst)
