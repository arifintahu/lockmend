"""List tests per project that passed in both baseline runs, by name."""

import pathlib
import re

LOGS = pathlib.Path(__file__).parent / "logs"


def results(path):
    out = {}
    for m in re.finditer(r"^test (\S.*?) \.\.\. .*?\b(ok|FAILED)\b", path.read_text(errors="replace"), re.MULTILINE):
        out.setdefault(m[2], set()).add(m[1])
    return out.get("ok", set()), out.get("FAILED", set())


for first in sorted(LOGS.glob("*.base.test1.log")):
    ok1, bad1 = results(first)
    ok2, bad2 = results(first.with_name(first.name.replace("test1", "test2")))
    print(f"{first.name.split('.base')[0]:32} both-pass {len(ok1 & ok2):6} failed {len(bad1):6} {len(bad2):6}")
