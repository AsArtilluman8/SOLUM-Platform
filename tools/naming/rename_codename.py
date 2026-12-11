#!/usr/bin/env python3
"""Rename a SOLUM system codename everywhere with one command.

Registry: tools/naming/SOLUM_CODENAMES.json (roles -> current provisional names, scan roots).

    python3 tools/naming/rename_codename.py --list
    python3 tools/naming/rename_codename.py light Baldr            # dry run: shows every hit
    python3 tools/naming/rename_codename.py light Baldr --apply    # rewrite text + rename files

Forms that are matched for a name such as "Lugh":
    Lugh       Title, also inside CamelCase (SolumLugh, LughProbe); not after another capital
    SOLUM_LUGH UPPER only when touching '_'   (so a roman numeral "VII" is never touched)
    solum_lugh lower only when touching '_' or '-'
Every changed file is backed up under ~/.solum_codename_backups/<timestamp>/ with a manifest,
so a rename can be undone with --undo <backup dir>.
"""
import argparse, datetime, hashlib, json, os, re, shutil, sys

HERE = os.path.dirname(os.path.abspath(__file__))
REGISTRY = os.path.join(HERE, "SOLUM_CODENAMES.json")
TEXT_EXT = {".md", ".txt", ".json", ".py", ".java", ".kt", ".h", ".hpp", ".cpp", ".cc", ".c",
            ".qml", ".js", ".mjs", ".html", ".htm", ".css", ".sh", ".gradle", ".xml", ".mat",
            ".glsl", ".frag", ".vert", ".comp", ".yml", ".yaml", ".tsv", ".csv", ".toml", ".cmake",
            ".pro", ".qrc", ".svg", ".ini", ".cfg"}
SKIP_DIRS = {".git", "build", "_build", "node_modules", "third_party", "__pycache__", ".gradle",
             ".cxx", ".externalNativeBuild", "intermediates", "runtime_classpath"}
MAX_BYTES = 8 * 1024 * 1024


def forms(name):
    up, low = name.upper(), name.lower()
    return [
        (re.compile(r"(?<![A-Z])" + re.escape(name) + r"(?![a-z])"), name),
        (re.compile(r"(?<=_)" + re.escape(up) + r"(?![A-Za-z])|(?<![A-Za-z])" + re.escape(up) + r"(?=_)"), up),
        (re.compile(r"(?<=[_-])" + re.escape(low) + r"(?![a-z])|(?<![A-Za-z])" + re.escape(low) + r"(?=[_-])"), low),
    ]


def substitute(text, old, new):
    total = 0
    for (rx, kind), repl in zip(forms(old), [new, new.upper(), new.lower()]):
        text, n = rx.subn(repl, text)
        total += n
    return text, total


def _rg(args, root):
    import subprocess
    globs = []
    for s in SKIP_DIRS:
        globs += ["-g", f"!**/{s}/**"]
    r = subprocess.run(["rg", "--no-messages", "--hidden", "--no-ignore", "--max-filesize", str(MAX_BYTES)]
                       + globs + args + [root], capture_output=True, text=True)
    return [x for x in r.stdout.splitlines() if x]


def walk(roots, names):
    """Fast candidates via ripgrep: files whose text mentions a name (any case) + paths whose name does."""
    pat = "|".join(re.escape(n) for n in names)
    rx = re.compile(pat, re.I)
    for root in roots:
        root = os.path.expanduser(root).rstrip(os.sep)
        if not os.path.isdir(root):
            print(f"[skip] нет каталога: {root}")
            continue
        for p in _rg(["-l", "-i", "-e", pat], root):
            if os.path.splitext(p)[1].lower() in TEXT_EXT:
                yield p
        dirs = set()
        for p in _rg(["--files"], root):
            rel = os.path.relpath(p, root).split(os.sep)
            for i, part in enumerate(rel[:-1]):
                if rx.search(part):
                    dirs.add(os.path.join(root, *rel[:i + 1]))
            if rx.search(rel[-1]) and os.path.splitext(p)[1].lower() not in TEXT_EXT:
                yield p  # non-text file: only its path can change
        for d in dirs:
            yield d + os.sep


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("role", nargs="?")
    ap.add_argument("new_name", nargs="?")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--undo", metavar="BACKUP_DIR")
    a = ap.parse_args()
    reg = json.load(open(REGISTRY, encoding="utf-8"))

    if a.undo:
        man = json.load(open(os.path.join(a.undo, "manifest.json"), encoding="utf-8"))
        for ren in reversed(man["renamed_paths"]):
            if os.path.exists(ren["to"]):
                os.rename(ren["to"], ren["from"])
        for e in man["files"]:
            shutil.copy2(os.path.join(a.undo, e["backup"]), e["path"])
        print(f"восстановлено файлов: {len(man['files'])}, путей: {len(man['renamed_paths'])}")
        return

    if a.list or not a.role:
        for n in reg["names"]:
            print(f"{n['role']:14} {n['name']:10} — {n['meaning']}")
        return

    entry = next((n for n in reg["names"] if n["role"] == a.role), None)
    if not entry:
        sys.exit(f"нет роли {a.role!r}; см. --list")
    old, new = entry["name"], a.new_name
    if not new or not re.fullmatch(r"[A-Z][a-z][A-Za-z0-9]*", new):
        sys.exit("новое имя должно быть одним словом с заглавной буквы, например Baldr")
    if any(n["name"].lower() == new.lower() for n in reg["names"]):
        sys.exit(f"имя {new} уже занято другой ролью")

    hits, renames, clash = [], [], []
    for p in walk(reg["roots"], [old, new]):
        if p.endswith(os.sep):
            base = os.path.basename(p[:-1])
            nb, n = substitute(base, old, new)
            if n:
                renames.append((p[:-1], os.path.join(os.path.dirname(p[:-1]), nb)))
            continue
        if os.path.abspath(p) == os.path.abspath(__file__):
            continue  # this tool's own examples stay as they are
        try:
            text = open(p, encoding="utf-8").read()
        except (UnicodeDecodeError, OSError):
            continue
        if os.path.abspath(p) != os.path.abspath(REGISTRY):
            _, c = substitute(text, new, new + "X")  # new name already present?
            if c:
                clash.append(p)
        nt, n = substitute(text, old, new)
        if n:
            hits.append((p, n, nt))
        base = os.path.basename(p)
        nb, nn = substitute(base, old, new)
        if nn:
            renames.append((p, os.path.join(os.path.dirname(p), nb)))

    print(f"{old} -> {new}: файлов с текстом {len(hits)}, замен {sum(h[1] for h in hits)}, путей к переименованию {len(renames)}")
    for p, n, _ in hits:
        print(f"  {n:4}  {p}")
    for s, d in renames:
        print(f"  path  {s}  ->  {os.path.basename(d)}")
    if clash:
        print(f"\nВНИМАНИЕ: имя {new} уже встречается в {len(clash)} файлах (будут смешаны):")
        for p in clash[:20]:
            print("  ", p)
    if not a.apply:
        print("\nЭто проверка (dry run). Для записи добавь --apply.")
        return
    if clash:
        sys.exit("отмена: сначала разберись с совпадениями выше")

    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    bdir = os.path.expanduser(f"~/.solum_codename_backups/{stamp}_{old}_to_{new}")
    os.makedirs(bdir)
    man = {"from": old, "to": new, "role": a.role, "files": [], "renamed_paths": []}
    for i, (p, n, nt) in enumerate(hits):
        b = f"{i:05d}_{os.path.basename(p)}"
        shutil.copy2(p, os.path.join(bdir, b))
        man["files"].append({"path": p, "backup": b, "sha256_before": hashlib.sha256(open(p, "rb").read()).hexdigest()})
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(nt)
    # deepest paths first so parents stay valid
    for s, d in sorted(renames, key=lambda r: -r[0].count(os.sep)):
        if os.path.exists(s) and not os.path.exists(d):
            os.rename(s, d)
            man["renamed_paths"].append({"from": s, "to": d})
    reg = json.load(open(REGISTRY, encoding="utf-8"))
    reg["history"].append({"date": stamp, "role": a.role, "from": old, "to": new, "backup": bdir})
    json.dump(reg, open(REGISTRY, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    json.dump(man, open(os.path.join(bdir, "manifest.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"\nГотово. Бэкап и отмена: python3 {os.path.relpath(__file__)} --undo {bdir}")


if __name__ == "__main__":
    main()
