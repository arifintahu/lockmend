"""Save what every crates.io release of the blocking packages requires. Prints a TSV. Needs network, builds nothing.

python3 blocked.py > results/blocked.tsv
"""

import json
import urllib.request

# (blocking package, the package it holds back)
BLOCKERS = [
    ("rusty_paserk", "rusty_paseto"),
    ("openidconnect", "rsa"),
    ("openidconnect", "ring"),
    ("actix-tls", "tokio-rustls"),
    ("tokio-rustls", "rustls"),
]


def index(name):
    with urllib.request.urlopen(f"https://index.crates.io/{name[:2]}/{name[2:4]}/{name}") as r:
        return [json.loads(line) for line in r.read().splitlines()]


print("package\tversion\tyanked\tdependency\trequirement\toptional\tturned on by")
for name, held in BLOCKERS:
    for v in index(name):
        features = v["features"] | v.get("features2", {})
        for d in v["deps"]:
            if held in (d["name"], d.get("package")) and d["kind"] != "dev":
                on = sorted(f for f, uses in features.items() if {d["name"], f"dep:{d['name']}"} & set(uses))
                row = [name, v["vers"], v["yanked"], held, d["req"], d["optional"], " ".join(on)]
                print(*row, sep="\t")
