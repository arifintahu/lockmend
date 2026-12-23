"""Print workspace crates that depend directly on a target package: affected.py <metadata.json> <pkg>..."""

import json
import pathlib
import sys

meta = json.loads(pathlib.Path(sys.argv[1]).read_text())
targets = set(sys.argv[2:])
members = set(meta["workspace_members"])
for p in meta["packages"]:
    if p["id"] in members:
        hits = sorted(
            {
                f"{d['name']}:{d['kind'] or 'normal'}{':optional' if d['optional'] else ''}"
                for d in p["dependencies"]
                if d["name"] in targets
            }
        )
        if hits:
            tests = sum(t["test"] for t in p["targets"])
            print(p["name"], p["version"], f"test-targets={tests}", *hits)
