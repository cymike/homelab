# fah-operator — Python F@H fleet controller (starter)

Scaffolded 2026-12-13 as the winning pick from
`docs/homelab-ideas-ranked.md`. It replaces the hourly bash autoscaler
with a small, tested Python controller. **Nothing here is deployed** —
the CronJob manifest is a starter for review.

## Behaviour (preserved from the bash autoscaler)

- Target: 8 Running Folding@home jobs.
- Hysteresis: only act when Running drops below 4, then top back up to
  8 (Pending jobs count toward the target, so it doesn't over-start
  while jobs are coming up).
- Failed/missing slots (`fah-<n>`) are reused first.

## Layout

- `fah_operator.py` — the controller. `plan()` is the pure reconcile
  decision; `KubectlFleet` isolates all cluster access. Stdlib only.
- `test_fah_operator.py` — unit tests for the decision logic.
- `examples/state.json` — a fake fleet for offline dry-runs.
- `k8s/cronjob.yaml` — starter CronJob manifest (not deployed; see its
  TODO header: image, ServiceAccount/RBAC, manifest mount).

## Try it (no cluster, no spend)

```sh
cd fah-operator
python3 -m unittest -v
python3 fah_operator.py --state examples/state.json
# fleet: 2 Running, 1 Pending
# 2 Running < floor 4: start 5 job(s) to reach target 8
# dry-run: would start fah-3 ...
```

Dry-run is the default. `--apply` additionally requires
`--from-cluster`, and the CLI refuses to act on a fake state file.

## Next steps (in order)

1. Read-only live check: `--from-cluster` (no `--apply`) against the
   real fleet and compare with what the bash autoscaler would do.
2. Build a small image, write the ServiceAccount/RBAC, mount the
   existing `foldingathome/fah-<n>.yaml` manifests.
3. Run both controllers in parallel (operator dry-run only) for a week,
   then retire the bash autoscaler.
4. Later: expose a Prometheus metric for fleet size / actions taken
   (feeds the alerting + SLOs idea), and let Argo CD own the CronJob.
