#!/usr/bin/env python3
"""Cloud frame gallery (self-contained HTML with embedded images). usage: publish_clouds.py <frames dir> <download dir> [note]"""
import json, os, shutil, subprocess, sys, datetime
src, dst = sys.argv[1], sys.argv[2]; note = sys.argv[3] if len(sys.argv) > 3 else ""
os.makedirs(dst, exist_ok=True)
rows = [json.loads(l) for l in open(os.path.join(src, "clouds.jsonl"))]
orr = {}
if os.path.exists(os.path.join(src, "orrery_clouds.jsonl")):
    orr = {r["scenario"]: r for r in map(json.loads, open(os.path.join(src, "orrery_clouds.jsonl")))}
names = {"cloudy_1050": "Cloudy 10:50", "partly_noon_tosun": "Partly Cloudy 12:00, на солнце", "partly_noon_away": "Partly Cloudy 12:00, от солнца",
         "overcast_1200": "Overcast 12:00", "partly_sunset_tosun": "Partly Cloudy 18:00, закат, на солнце", "storm_1700": "Rain Thunderstorm 17:00",
         "partly_night_2300": "Partly Cloudy 23:00, ночь"}
h = ['<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Orrery clouds</title>',
     '<style>body{background:#111;color:#ddd;font:15px sans-serif;margin:10px}img{width:100%;display:block;border-radius:5px;margin-top:4px}'
     '.t{color:#aaa;font-size:13px;margin:2px 0 8px}h3{margin:14px 0 2px}</style>',
     f'<h2>Облака: P63 → Orrery (кадры на CPU)</h2><p>Обновлено {datetime.datetime.now():%d.%m %H:%M}. {note}</p>',
     '<p>P63 = настоящие шейдеры облаков из приложения (проход плотности + проход освещения + наложение на небо), параметры как в приложении. '
     '<b>1 кадр</b>: трассировка в 1/4 разрешения по каждой оси, один кадр до сглаживания историей — то, что получает история. '
     '<b>Идеальная история</b>: 4 фазы сведены без шлейфов. <b>Полное разрешение</b>: тот же шейдер без снижения разрешения (верхняя граница метода). '
     'Экспозиция P63 = 1.0; «AE» = автоэкспозиция как в UDS.</p>']
for r in rows:
    s = r["scenario"]
    h.append(f'<h3>{names.get(s, s)}</h3><div class="t">покрытие {r["coverage"]}, плотность {r["density"]}, видимое покрытие {r["coverFull"]:.0%}, '
             f'трассировка 1/4: {r["traceQuarterMs"]} мс на CPU, полное разрешение: {r["traceFullMs"]} мс</div>')
    for tag, cap in (("p63_single", "P63 · 1 кадр (до истории)"), ("p63_converged", "P63 · идеальная история"),
                     ("p63_fullres", "P63 · полное разрешение"), ("p63_fullres_ae", "P63 · полное разрешение, автоэкспозиция")):
        f = f"{s}_{tag}.png"
        if os.path.exists(os.path.join(src, f)):
            shutil.copy2(os.path.join(src, f), os.path.join(dst, f)); h.append(f'<img src="{f}"><div class="t">{cap}</div>')
    for tag, cap in (("orrery", "Orrery"), ("orrery_ae", "Orrery · автоэкспозиция")):
        f = f"{s}_{tag}.png"
        if os.path.exists(os.path.join(src, f)):
            shutil.copy2(os.path.join(src, f), os.path.join(dst, f)); h.append(f'<img src="{f}"><div class="t">{cap}</div>')
open(os.path.join(dst, "index.html"), "w").write("\n".join(h))
subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../docs/embed_images.py"),
                os.path.join(dst, "index.html"), os.path.join(dst, "ОТКРЫТЬ_index_embedded.html")], check=True)
