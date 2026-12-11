#!/usr/bin/env python3
"""Generate the C++ side of the function-level parity fuzz from the Java oracle's SIG lines.
usage: gen_uds_fuzz.py <fuzz.txt> <out.cpp>"""
import re, sys
sigs = [l.split()[1:] for l in open(sys.argv[1]) if l.startswith("SIG ")]
C = {"F": "float", "D": "double", "I": "int", "B": "bool", "S": "std::string", "F[": "std::vector<float>", "D[": "std::vector<double>"}
cases = []
for cls, sig in sigs:
    name, rest = sig.split("(", 1); params, ret = rest.split(")")
    codes = re.findall(r"[FDIBSO]\[?", params)
    short = cls.replace("SolumUds", "")
    lines = [f'    {{"{cls} {sig}", [](Tok& t, Out& o) {{']
    args = []
    for k, c in enumerate(codes):
        if c == "O":
            lines.append(f"        {short}Output a{k}{{}};")
        else:
            lines.append(f"        auto a{k} = t.get<{C[c]}>();")
        args.append(f"a{k}")
    call = f"{cls}::{name}({', '.join(args)})"
    if ret == "V": lines.append(f"        {call}; o.word(\"-\");")
    else: lines.append(f"        o.put({call});")
    for k, c in enumerate(codes):
        if c in ("F[", "D["): lines.append(f"        o.put(a{k});")
        if c == "O": lines.append(f"        visit{short}Output(a{k}, o);")
    lines.append("    }},")
    cases.append("\n".join(lines))
src = open(__file__.replace("gen_uds_fuzz.py", "check_uds_fuzz_main.inc")).read()
open(sys.argv[2], "w").write(src.replace("/*TABLE*/", "\n".join(cases)))
print("functions:", len(cases))
