#!/usr/bin/env python3
"""Check front matter, SOP/runbook structure, links, YAML/JSON fences and secrets. Stdlib + PyYAML.

usage: check_docs.py [path ...]   (default: whole repository)
"""
import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
SOP = ["Purpose", "Scope", "Applicable versions", "Deployment method", "Prerequisites", "Required privileges",
       "Risk assessment", "Pre-operation health checks", "Procedure", "Expected output", "Validation", "Rollback",
       "Escalation", "Post-operation checks", "Official references"]
RUNBOOK = ["Impact and data-loss risk", "Decision tree", "Diagnosis", "Remediation", "Validation", "Escalation",
           "Official references"]
KEYS = {"title", "doc_type", "classification", "applies_to", "deployment", "verified"}
TYPES = {"sop", "runbook", "reference", "guide", "index"}
DESTRUCTIVE = re.compile(
    r"--yes-i-really|osd purge|osd destroy|osd lost|lvm zap|device zap|rm-cluster|--zap|sgdisk --zap|wipefs -a|"
    r"mark_unfound_lost|force-create-pg|--op (?:remove|export-remove|mark-complete)|rbd rm |fs rm |realm rm |"
    r"zone rm|zonegroup rm|bucket rm|dd if=/dev/zero|monmap.*--rm|--purge-data")
FENCE = re.compile(r"^( *)(`{3,})(\w*)[^\n]*\n(.*?)^\1\2 *$", re.M | re.S)
SECRET = re.compile(r"\bAQ[A-Za-z0-9+/]{36}==|\bAKIA[0-9A-Z]{16}\b|-----BEGIN [A-Z ]*PRIVATE KEY")


def slug(text):
    text = re.sub(r"\[([^]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"[`*]", "", text).strip().lower()
    return re.sub(r"[^\w\- ]", "", text).replace(" ", "-")


def anchors(path, cache={}):
    if path not in cache:
        body = FENCE.sub("", path.read_text())
        seen, out = {}, set()
        for h in re.findall(r"^#{1,6} +(.+?) *$", body, re.M):
            s = slug(h)
            n = seen.get(s, 0)
            seen[s] = n + 1
            out.add(f"{s}-{n}" if n else s)
        out |= set(re.findall(r'<a (?:id|name)="([^"]+)"', body))
        cache[path] = out
    return cache[path]


def ordered(want, have):
    it = iter(have)
    return [w for w in want if w not in it]


def check(path):
    errs = []
    text = path.read_text()
    if SECRET.search(text):
        errs.append("looks like a real credential")
    if path.suffix != ".md":
        return errs
    rel = path.relative_to(ROOT)
    nofence = FENCE.sub("", text)
    if len(re.findall(r"^ *```", text, re.M)) % 2:
        errs.append("unbalanced code fence")
    for _, _, lang, body in FENCE.findall(text):
        try:
            if lang == "json":
                json.loads(body)
            elif lang == "yaml" and "{{" not in body:
                list(yaml.safe_load_all(body))
        except (ValueError, yaml.YAMLError) as e:
            errs.append(f"invalid {lang}: {str(e).splitlines()[0]} near {body.strip().splitlines()[0]!r}")
        if not lang:
            errs.append(f"fence without language near {body.strip()[:40]!r}")
        if lang == "bash" and re.search(r"(?<![<\w])<[A-Za-z][\w -]*>", body):
            errs.append(f"<placeholder> in bash fence near {body.strip()[:40]!r}")
    # reference-style links are not used in this repository
    for target in re.findall(r"\]\(([^)\s]+)\)", nofence):
        if re.match(r"[a-z]+:", target):
            continue
        file, _, frag = target.partition("#")
        dest = (path.parent / file).resolve() if file else path
        if not dest.exists():
            errs.append(f"broken link {target}")
        elif frag and dest.suffix == ".md" and frag not in anchors(dest):
            errs.append(f"broken anchor {target}")
    if rel.parts[0] != "docs":
        return errs
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not m:
        return errs + ["no front matter"]
    fm = yaml.safe_load(m[1])
    if KEYS - fm.keys():
        errs.append(f"front matter lacks {sorted(KEYS - fm.keys())}")
        return errs
    kind, cls = fm["doc_type"], fm["classification"]
    if kind not in TYPES or cls not in {"SAFE", "CAUTION", "CRITICAL"}:
        errs.append(f"bad doc_type/classification {kind}/{cls}")
    heads = [re.sub(r"^\d+\. +", "", h) for h in re.findall(r"^## +(.+?) *$", nofence, re.M)]
    want = {"sop": SOP, "runbook": RUNBOOK}.get(kind, [])
    if missing := ordered(want, heads):
        errs.append(f"missing or out-of-order sections {missing}")
    if kind == "runbook" and "```mermaid" not in text:
        errs.append("runbook without a Mermaid decision tree")
    if kind in {"sop", "runbook", "guide"}:
        code = [(f.start(), DESTRUCTIVE.search(f[4])) for f in FENCE.finditer(text) if f[3] == "bash"]
        hits = [(pos, d[0]) for pos, d in code if d]
        if hits:
            stop = text.find("**STOP — CONFIRM**")
            if cls != "CRITICAL":
                errs.append(f"has {hits[0][1]!r} but is classified {cls}")
            if stop < 0 or stop > hits[0][0]:
                errs.append(f"no STOP — CONFIRM before {hits[0][1]!r}")
    if kind == "sop" and cls == "CRITICAL" and "**STOP — CONFIRM**" not in text:
        errs.append("CRITICAL SOP without STOP — CONFIRM")
    return errs


def main(args):
    roots = [Path(a).resolve() for a in args] or [ROOT]
    files = sorted({f for r in roots for f in ([r] if r.is_file() else r.rglob("*"))
                    if f.is_file() and ".git" not in f.parts and f.suffix in {".md", ".yaml", ".yml", ".sh", ".py"}})
    bad = 0
    for f in files:
        for e in check(f):
            bad += 1
            print(f"{f.relative_to(ROOT)}: {e}")
    print(f"{len(files)} files, {bad} problems")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
