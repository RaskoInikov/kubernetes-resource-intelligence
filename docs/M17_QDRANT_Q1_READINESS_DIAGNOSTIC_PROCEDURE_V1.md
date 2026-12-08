# M17 Qdrant Q1 readiness diagnostic procedure V1

Prepared: 2026-11-26  
Diagnostic ID: `m17-qdrant-q1-readiness-diagnostic-20261126-v1`  
Status: **PREPARED — not approved or executed**

## Objective and boundary

Identify any retained stopped-container or log evidence explaining the consumed
Q1 readiness STOP without starting Qdrant, issuing HTTP requests, reading or
writing collections, or retrying Q1.

After exact approval, perform once:

1. Revalidate the Q1 plan, approval, STOP evidence, A2 evidence, runner, CLI,
   container, image, and volume identities.
2. Issue one `docker inspect kic-m6-qdrant` and retain only bounded fields for
   container ID, state, exit status, timestamps, restart count, image ID,
   volume, and port binding.
3. Issue one `docker image inspect` for that exact image ID and require the
   pinned repository digest.
4. Issue one `docker logs --tail 200 kic-m6-qdrant`; cap bytes, redact secrets,
   and retain the output digest plus bounded diagnostic lines.
5. Persist one create-only diagnostic record and stop. If the retained data is
   inconclusive, report that result rather than starting the container.

Prohibited operations include `docker start`, `restart`, `run`, `create`,
`stop`, or `rm`; any network request; Qdrant reads/writes; embedding or model
initialization; Q1 retry/repair; Kubernetes or Prometheus access; and D1 or
acceptance execution. No cleanup is necessary because the procedure owns no
process and creates only its immutable diagnostic record.
