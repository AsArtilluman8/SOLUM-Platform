#!/usr/bin/env python3
"""Makes an HTML report self-contained: every local <img src="..."> becomes a data: URI, so it shows on Android
(the browser blocks file:// sub-resources) without a server. PNGs are converted to JPEG (tools/docs/png2jpg) unless
--png. usage: embed_images.py <in.html> [out.html] [--quality 88] [--max-width 1024] [--png]"""
import base64, os, re, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
args = [a for a in sys.argv[1:] if not a.startswith("--")]
opt = {sys.argv[i][2:]: (sys.argv[i + 1] if i + 1 < len(sys.argv) and not sys.argv[i + 1].startswith("--") else "1")
       for i in range(1, len(sys.argv)) if sys.argv[i].startswith("--")}
src = args[0]; dst = args[1] if len(args) > 1 else src
quality, max_width, keep_png = opt.get("quality", "88"), opt.get("max-width", "1024"), "png" in opt
base = os.path.dirname(os.path.abspath(src)); html = open(src, encoding="utf-8").read()
conv = os.path.join(HERE, "png2jpg")
def data_uri(path):
    if path.lower().endswith(".png") and not keep_png and os.path.exists(conv):
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as t: tmp = t.name
        if subprocess.run([conv, quality, path, tmp, max_width]).returncode == 0:
            data = open(tmp, "rb").read(); os.remove(tmp); return "data:image/jpeg;base64," + base64.b64encode(data).decode()
        os.remove(tmp)
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    mime = {"jpg": "jpeg", "jpeg": "jpeg", "png": "png", "gif": "gif", "webp": "webp", "svg": "svg+xml"}.get(ext, "png")
    return f"data:image/{mime};base64," + base64.b64encode(open(path, "rb").read()).decode()
def repl(m):
    s = m.group(2)
    if s.startswith(("data:", "http:", "https:")): return m.group(0)
    p = s[7:] if s.startswith("file://") else (s if os.path.isabs(s) else os.path.join(base, s))
    return m.group(1) + (data_uri(p) if os.path.exists(p) else s) + m.group(3)
out = re.sub(r'(<img[^>]*?\ssrc=")([^"]+)(")', repl, html)
open(dst, "w", encoding="utf-8").write(out)
print(dst, f"{os.path.getsize(dst) / 1e6:.1f} MB")
