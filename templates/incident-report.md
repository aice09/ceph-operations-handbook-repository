# Incident: TITLE

| Field | Value |
|---|---|
| ID | INC-YYYY-NNN |
| Severity | SEV1 data unavailable or at risk / SEV2 degraded / SEV3 no client impact |
| Status | Investigating / Mitigated / Resolved |
| Incident commander | |
| Started (UTC) / detected / resolved | |
| Cluster, FSID, version | |

## Current impact

Which clients, which data, read and/or write. Is any data at risk of loss? Update this at every status change.

## Evidence collected

- [ ] `scripts/collect-incident.sh` bundle (path):
- [ ] `ceph health detail` at detection (attach)
- [ ] Crash reports (`ceph crash ls-new`)

Collect before restarting anything: restarts destroy evidence.

## Timeline (UTC)

| Time | Event / action | By | Result |
|---|---|---|---|
| | | | |

## Hypotheses

| Hypothesis | Evidence for | Evidence against | Status |
|---|---|---|---|
| | | | |

## Actions taken

Each action that changed the cluster, with its approval. Destructive recovery steps (marking objects lost, removing
PG copies, rebuilding a monitor store) need the named evidence from the runbook and an explicit approval recorded here.

## Handover / next update

Next update at: …  Owner of next step: …
