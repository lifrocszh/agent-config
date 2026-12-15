---
name: read-only-audit
description: Run a time-capped audit that changes nothing and returns findings so far. Use for storage, config, folder or project audits where the user wants a report before any cleanup.
disable-model-invocation: true
argument-hint: "What to audit, and the time cap (default 10 minutes)"
---

Audit the named target without changing anything.

- Read, list, measure and compare only. Do not write, move, delete, install, commit, push or send. Temporary output goes to the scratch or temp folder, never into the target.
- Stop scanning when the time cap is reached (default 10 minutes), even if the scan is incomplete. Never let one huge folder block the rest; sample or skip it and say so.
- Return findings so far: what was scanned, what was not, sizes or counts, and anything risky. Mark each finding verified or inferred.
- End with proposed actions, each with what it would change and how to undo it. Do nothing from that list until the user chooses.
