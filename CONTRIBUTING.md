# Contributing and documentation standard

`python3 tests/check_docs.py` and `python3 tests/check_ceph_commands.py` enforce most of this page.

## Sources

1. Official Ceph documentation and source at a released tag is the primary reference.
2. Never write a command, option, endpoint, config key or version from memory. Find it in the docs, in
   `src/mon/MonCommands.h`, in the `mgr` module source, or in the tool's `--help`.
3. If something cannot be verified, say so in the text with `> **UNVERIFIED** — what is unknown and how to check it.`
   Do not smooth it over.
4. Link to `https://docs.ceph.com/en/umbrella/…` (versioned) rather than `latest`, whose layout changes.

## Front matter

Every page under `docs/` starts with:

```yaml
---
title: "…"
doc_type: sop            # sop | runbook | reference | guide | index
classification: CAUTION  # SAFE | CAUTION | CRITICAL (highest class of any command on the page)
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"    # or "package-based", "any", "Rook", "ceph-csi"
verified: "2026-12-22"   # date checked against the sources
---
```

| Class | Meaning |
|---|---|
| SAFE | Read-only. |
| CAUTION | Changes state; recoverable. |
| CRITICAL | Destructive, or can cause data loss or an outage. |

## SOPs and runbooks

- `doc_type: sop` uses the 15 numbered headings of [the template](templates/sop-template.md), in order.
- `doc_type: runbook` has these `##` headings, in order: `Impact and data-loss risk`, `Decision tree` (Mermaid),
  `Diagnosis`, `Remediation`, `Validation`, `Escalation`, `Official references`. Others may be added between.
- A page classified CRITICAL has a `> **STOP — CONFIRM**` block before its first destructive command.
- `HEALTH_OK` alone never authorises maintenance. Also check `ok-to-stop`, redundancy, capacity and clients.

## Commands and output

- Commands go in `bash` fences and must be copy-pasteable. Set site values as shell variables at the top
  (`OSD_ID=12`), not as `<angle brackets>`, which the shell treats as redirection.
- Output goes in a separate `text` or `json` fence, introduced by one of these labels:
  - `Lab output (19.2.3)` — really captured from a disposable test cluster.
  - `Illustrative output` — shaped after the docs; values are made up.
- Example values: hosts `ceph-mon-01`, `ceph-osd-01`; public network `10.10.10.0/24`; cluster network
  `10.10.20.0/24`; domain `example.com`.
- No real credentials, ever. Use `REPLACE_WITH_…` in manifests and variables or files in commands.

## Writing

Plain sentences, active voice, short paragraphs. Explain why a step exists when it is not obvious. Say what a
command does to clients. Do not copy long passages from the Ceph documentation. Link related pages.
