#!/usr/bin/env python3
"""Re-pin the sha256 of stored character bases in tools/mcp_server/anvil_tools.py after a deliberate rebuild."""
import hashlib, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mcp_server"))
import anvil_tools as a
p = Path(a.__file__); s = p.read_text()
for k, path in a.BASES.items():
    h = hashlib.sha256(path.read_bytes()).hexdigest()
    s = re.sub(r'("%s": ")[0-9a-f]{64}"' % re.escape(k), r'\g<1>%s"' % h, s, count=1); print(k, h[:16])
p.write_text(s)
