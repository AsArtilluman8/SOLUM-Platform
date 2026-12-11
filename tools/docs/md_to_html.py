#!/usr/bin/env python3
"""Minimal Markdown -> phone-readable HTML (headings, lists, tables, code, bold, links). No dependencies.

    python3 tools/docs/md_to_html.py input.md output.html
"""
import html, re, sys

CSS = """body{margin:0;padding:14px;background:#121316;color:#e8e6e1;font:16px/1.5 system-ui,sans-serif;max-width:900px}
h1{font-size:21px}h2{font-size:18px;margin-top:26px;border-bottom:1px solid #333;padding-bottom:4px}h3{font-size:16px;color:#e0a55a}
code{background:#24262c;padding:1px 4px;border-radius:4px;font-size:14px}pre{background:#1c1e23;padding:10px;border-radius:8px;overflow-x:auto}
pre code{background:none;padding:0}table{border-collapse:collapse;display:block;overflow-x:auto;margin:8px 0}
td,th{border:1px solid #333;padding:6px 8px;vertical-align:top}th{background:#1c1e23}a{color:#8ab4f8}li{margin:3px 0}"""


def inline(t):
    t = html.escape(t, quote=False)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    t = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', t)
    return t


def convert(md, title):
    out, lines, i = [], md.splitlines(), 0
    while i < len(lines):
        ln = lines[i]
        if ln.startswith("```"):
            j = i + 1
            while j < len(lines) and not lines[j].startswith("```"):
                j += 1
            out.append("<pre><code>" + html.escape("\n".join(lines[i + 1:j])) + "</code></pre>")
            i = j + 1
            continue
        m = re.match(r"(#{1,4}) (.*)", ln)
        if m:
            n = len(m.group(1))
            out.append(f"<h{n}>{inline(m.group(2))}</h{n}>")
        elif ln.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                if not re.match(r"^\|[\s:|-]+\|$", lines[i]):
                    rows.append([c.strip() for c in lines[i].strip("|").split("|")])
                i += 1
            out.append("<table>" + "".join(
                "<tr>" + "".join(f"<{'th' if r == 0 else 'td'}>{inline(c)}</{'th' if r == 0 else 'td'}>" for c in row) + "</tr>"
                for r, row in enumerate(rows)) + "</table>")
            continue
        elif re.match(r"\s*([-*]|\d+\.) ", ln):
            tag = "ol" if re.match(r"\s*\d+\.", ln) else "ul"
            items = []
            while i < len(lines) and re.match(r"\s*([-*]|\d+\.) ", lines[i]):
                items.append(re.sub(r"^\s*([-*]|\d+\.) ", "", lines[i]))
                i += 1
            out.append(f"<{tag}>" + "".join(f"<li>{inline(x)}</li>" for x in items) + f"</{tag}>")
            continue
        elif ln.strip():
            out.append(f"<p>{inline(ln)}</p>")
        i += 1
    return (f'<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" '
            f'content="width=device-width,initial-scale=1"><title>{html.escape(title)}</title><style>{CSS}</style>'
            f'</head><body>{"".join(out)}</body></html>')


if __name__ == "__main__":
    src, dst = sys.argv[1], sys.argv[2]
    md = open(src, encoding="utf-8").read()
    title = next((l[2:] for l in md.splitlines() if l.startswith("# ")), "SOLUM")
    open(dst, "w", encoding="utf-8").write(convert(md, title))
