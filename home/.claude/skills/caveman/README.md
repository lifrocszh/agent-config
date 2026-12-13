# caveman

Talk like smart caveman. Same brain, fewer tokens.

Compresses replies by dropping articles, filler, pleasantries, hedging and conjunctions, while keeping code, error strings and technical terms exact. One level only (the old `ultra`); the lite, full and wenyan levels were removed because they were unused.

Drops to plain prose for security warnings, irreversible-action confirmations, ambiguous multi-step sequences, and repeated questions. Commits, docs, PR and issue bodies stay normal prose.

```
/caveman        # on
stop caveman    # back to normal prose
```

See [`SKILL.md`](./SKILL.md) for the instructions the model reads.
