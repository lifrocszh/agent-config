---
name: sync-machines
description: Check or sync chosen folders between the PC and the Mac over SSH, with verification. Use when the user asks to compare or sync folders across machines.
disable-model-invocation: true
argument-hint: "Folders, direction, check only or sync"
---

Confirm the folders, the direction and whether this is check-only. Default to check-only.

1. Build a manifest on each side: relative path, size, modified time and hash for the chosen folders. Ignore OS junk files (`.DS_Store`, `._*`, `Thumbs.db`).
2. Compare. Report files only on one side, differing files (with which is newer), and totals.
3. For a sync, copy only what the user approved. Never delete on either side, never overwrite a newer file without asking, and keep the dry-run list before copying.
4. Verify after copying: rebuild the manifests and show that every approved file now matches. Report anything that did not.
5. Give the user the exact commands you ran.
