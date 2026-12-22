#!/usr/bin/env python3
"""Regenerate the release tables in docs/releases/ from upstream releases.yml.

usage: update-releases.py [--check] [releases.yml]

Without a file argument the current upstream file is downloaded. --check changes nothing and exits 1 if the tables are
out of date. Text outside the GENERATED markers is never touched: review it by hand when a new series appears.
"""
import re
import sys
import urllib.request
from datetime import date
from pathlib import Path

import yaml

URL = "https://raw.githubusercontent.com/ceph/ceph/main/doc/releases/releases.yml"
DOCS = Path(__file__).resolve().parent.parent / "docs/releases"
NOTES = "https://docs.ceph.com/en/latest/releases"
# releases.yml starts at Dumpling. These come from the annotated git tags in github.com/ceph/ceph.
PRE_YML = [("cuttlefish", "0.61", "2013-05-06", "0.61.9", "2013-10-17"),
           ("bobtail", "0.56", "2012-12-31", "0.56.7", "2013-08-27"),
           ("argonaut", "0.48", "2012-07-02", "0.48.3", "2013-01-07")]
# releases.yml gives only month precision (day 01) for early releases; the tag date is exact.
TAG_FIRST = {"dumpling": "2013-08-13", "emperor": "2013-11-07", "firefly": "2014-05-06", "giant": "2014-10-29",
             "hammer": "2015-04-07", "infernalis": "2015-11-03", "jewel": "2016-04-20", "kraken": "2017-01-19",
             "luminous": "2017-08-28"}


def row(*cells):
    return "| " + " | ".join(str(c) for c in cells) + " |"


def head(*cells):
    return [row(*cells), "|" + "---|" * len(cells)]


def status(r, today):
    if r.get("actual_eol"):
        return "Archived (EOL)"
    return "Maintained; target EOL passed" if r["target_eol"] < today else "Maintained"


def tables(data, today):
    rel = data["releases"]
    total = len(rel) + len(PRE_YML)
    support, hist, points = [], [], []
    for i, (name, r) in enumerate(rel.items()):
        first, last = r["releases"][-1], r["releases"][0]
        released, state = TAG_FIRST.get(name, first["released"]), status(r, today)
        hist.append(row(total - i, f"[{name.title()}]({NOTES}/{name}/)",
                        ".".join(str(first["version"]).split(".")[:2]), released, last["version"], last["released"],
                        r.get("target_eol") or "—", r.get("actual_eol") or "—", state))
        if not r.get("actual_eol"):
            support.append(row(name.title(), last["version"], last["released"], released,
                               f"{r['target_eol']} (estimate)", state))
        points.append(row(name.title(), ", ".join(f"{p['version']} ({p['released']})" for p in r["releases"])))
    for i, (name, ver, d1, lastv, d2) in enumerate(PRE_YML):
        hist.append(row(3 - i, f"[{name.title()}]({NOTES}/{name}/)", ver, d1, lastv, d2, "—", "not recorded",
                        "Archived (EOL)"))
    return {
        "history": head("#", "Codename", "Series", "First stable", "Last patch", "Last patch date",
                        "Target EOL (estimate)", "Actual EOL", "Status") + hist,
        "support": head("Series", "Latest patch", "Patch date", "First stable", "Target EOL", "Status") + support,
        "points": head("Series", "Point releases, newest first") + points,
        "verified": [f"Tables generated {today} from upstream `releases.yml`."],
    }


def main(argv):
    if {"-h", "--help"} & set(argv):
        print(__doc__.strip())
        return 0
    check = "--check" in argv
    files = [a for a in argv if not a.startswith("--")]
    raw = Path(files[0]).read_text() if files else urllib.request.urlopen(URL, timeout=30).read().decode()
    gen = tables(yaml.safe_load(raw), date.today())
    stale = []
    for page in sorted(DOCS.glob("*.md")):
        old = page.read_text()
        new = re.sub(r"(<!-- GENERATED:(\w+) -->)\n.*?(<!-- END -->)",
                     lambda m: "\n".join([m[1], *gen[m[2]], m[3]]), old, flags=re.S)

        def undated(text):
            return re.sub(r"Tables generated \S+", "", text)

        if undated(new) != undated(old):
            stale.append(page.name)
        if not check:
            page.write_text(new)
    print("out of date: " + ", ".join(stale) if stale else "release tables are current")
    return int(check and bool(stale))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
