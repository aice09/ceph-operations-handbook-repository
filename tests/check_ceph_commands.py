#!/usr/bin/env python3
"""Check every ceph / rbd / rados / radosgw-admin command in bash fences and scripts against real CLI tables.

tests/data holds the command signatures reported by a 19.2.3 cluster, the subcommands and options printed by the
19.2.3 tools, and the extra command prefixes found in the 20.2.6 and 21.2.2 source trees. With python3-ceph-argparse
installed the full argument list is validated; without it only the command prefix is.

usage: check_ceph_commands.py [path ...]
"""
import json
import re
import shlex
import sys
from pathlib import Path

try:
    import ceph_argparse
except ImportError:
    ceph_argparse = None

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "tests/data"
SIGS = json.loads((DATA / "ceph-signatures-19.2.3.json").read_text())["signatures"]
NEWER = json.loads((DATA / "ceph-newer-prefixes.json").read_text())
TOOLS = json.loads((DATA / "cli-subcommands-19.2.3.json").read_text())
for _tool, _cmds in json.loads((DATA / "cli-additions-21.2.2.json").read_text()).items():
    if _tool.startswith("_"):
        continue
    for _cmd, _add in _cmds.items():
        TOOLS[_tool][_cmd] = sorted(set(TOOLS[_tool].get(_cmd, [])) | set(_add["options"]))
FENCE = re.compile(r"^( *)```bash[^\n]*\n(.*?)^\1``` *$", re.M | re.S)
START = re.compile(r"(?:^|[|;&(`]|\$\(|\bsudo|\bthen|\bdo|\belse|\bif|!| -- |\btime|\bwatch(?: -\S+(?: \d+)?)*|\btimeout \S+)"
                   r"\s*((?:ceph|rbd|rados|radosgw-admin)\s+.*)$")
# global options of the ceph wrapper itself: value-taking, then flags
VALUED = {"-c", "--conf", "-n", "--name", "--id", "--user", "-k", "--keyring", "--cluster", "-m", "-f", "--format",
          "--connect-timeout", "-i", "--in-file", "-o", "--out-file", "--setuser", "--setgroup"}
FLAGS = {"-s", "--status", "-w", "--watch", "-W", "--watch-channel", "-v", "--version", "-h", "--help", "--watch-debug",
         "--verbose", "--concise", "--block", "--admin-daemon", "-p", "--period"}
# real options that 19.2.3 does not know yet, so they are dropped before validation
NEWER_OPTIONS = re.compile(r"--key[-_]type(=|$)")


def by_literal():
    out = {}
    for s in SIGS:
        lits = []
        for x in s:
            if not isinstance(x, str):
                break
            lits.append(x)
        out.setdefault(tuple(lits), []).append(s)
    return out


LITERAL = by_literal()


def words(cmd):
    """Split up to the first unquoted shell operator; None when the text is not a simple command."""
    lex = shlex.shlex(cmd, posix=True, punctuation_chars="|&;<>()")
    lex.whitespace_split = True
    out = []
    try:
        for t in lex:
            if t and set(t) <= set("|&;<>()"):
                if t.startswith((">", "<")) and out and out[-1] in {"1", "2"}:
                    out.pop()
                break
            out.append(t)
    except ValueError:
        return None
    return out


# PG commands handled by the primary OSD, not in MonCommands.h; doc/rados/troubleshooting/troubleshooting-pg.rst (21.2.2)
PG_DAEMON_COMMANDS = {"query", "list_unfound", "mark_unfound_lost"}


def drop_newer(args):
    out, skip = [], False
    for a in args:
        if skip:
            skip = False
        elif NEWER_OPTIONS.match(a):
            skip = "=" not in a
        else:
            out.append(a)
    return out


def ceph(args):
    args = drop_newer(args)
    rest, i = [], 0
    while i < len(args):
        a = args[i]
        if a in VALUED:
            i += 2
            continue
        if a.split("=")[0] in VALUED and "=" in a:
            i += 1
            continue
        if a in FLAGS and not rest:
            return None
        rest.append(a)
        i += 1
    if not rest or rest[0] in {"daemon", "daemonperf", "tell", "ping"}:
        return None  # answered by the daemon, not the monitor table
    if rest[0] == "pg" and len(rest) > 2 and rest[2] in PG_DAEMON_COMMANDS:
        return None  # `ceph pg PGID query` goes to the PG's primary OSD
    prefix = max((p for p in LITERAL if tuple(rest[:len(p)]) == p), key=len, default=None)
    newer = max((p for p in NEWER if rest[:len(p.split())] == p.split()), key=len, default=None)
    if newer and (not prefix or len(newer.split()) > len(prefix)):
        return None
    if not prefix:
        return f"unknown command: ceph {' '.join(rest)}"
    if not ceph_argparse or any("$" in w or "`" in w for w in rest):
        return None
    err = None
    for sig in LITERAL[prefix]:
        try:
            ceph_argparse.validate(rest, ceph_argparse.parse_funcsig(sig))
            return None
        except Exception as e:  # ceph_argparse raises several unrelated types
            err = e
    if newer:
        return None
    return f"arguments rejected ({err}): ceph {' '.join(rest)}"


def tool(name, args):
    table = TOOLS[name]
    pos = [a for a in args if not a.startswith("-")]
    known = [c for c in table if c != "*"]
    if name == "rados":
        # options with values precede the subcommand, so look for any known word
        return None if not pos or any(p in table for p in pos) else f"unknown command: rados {' '.join(args)}"
    lead = []
    for a in args:
        if a.startswith("-") and not lead:
            continue
        if a.startswith("-"):
            break
        lead.append(a)
    if not lead:
        return None
    cand = [c for c in known if any(pos[i:i + len(c.split())] == c.split() for i in range(len(pos)))]
    if not cand:
        return f"unknown command: {name} {' '.join(args)}"
    best = max(cand, key=lambda c: len(c.split()))
    allowed = set(table["*"]) | set(table[best])
    if name == "rbd" and not table[best]:
        return None
    bad = [a.split("=")[0] for a in args if re.match(r"--[a-z]", a) and a.split("=")[0] not in allowed]
    bad = [b for b in bad if b not in {"--id", "--name", "--keyring", "--conf", "--cluster", "--format", "--help", "--user"}]
    return f"unknown option {bad} (19.2.3 + 21.2.2 additions): {name} {' '.join(args)}" if bad else None


def commands(text):
    env = {}
    for line in re.sub(r"\\\n\s*", " ", text).splitlines():
        if line.lstrip().startswith("#"):
            continue
        for k, v in re.findall(r"(?:^|\s)([A-Z][A-Z0-9_]*)=([\w./:@-]+)", line):
            env[k] = v
        line = re.sub(r"\$\{?([A-Z][A-Z0-9_]*)\}?", lambda m: env.get(m[1], m[0]), line)
        pos = 0
        while m := START.search(line, pos) if pos == 0 else START.search(line[pos:]):
            cmd = m[1]
            yield cmd
            line, pos = cmd[4:], 0


def main(args):
    roots = [Path(a).resolve() for a in args] or [ROOT / d for d in ("docs", "scripts", "examples", "templates")]
    n = bad = 0
    for f in sorted({f for r in roots for f in ([r] if r.is_file() else r.rglob("*")) if f.suffix in {".md", ".sh"}}):
        text = f.read_text()
        for block in [b for _, b in FENCE.findall(text)] if f.suffix == ".md" else [text]:
            for cmd in commands(block):
                w = words(re.sub(r"\s#\s.*$", "", cmd))
                if not w or len(w) < 2:
                    continue
                n += 1
                err = ceph(w[1:]) if w[0] == "ceph" else tool(w[0], w[1:])
                if err:
                    bad += 1
                    print(f"{f.relative_to(ROOT)}: {err}")
    print(f"{n} commands, {bad} problems, arguments {'checked' if ceph_argparse else 'NOT checked (no ceph_argparse)'}")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
