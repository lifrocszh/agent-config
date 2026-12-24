#!/usr/bin/env bash
# Turns the nightly CSV (id,total) into ledger rows: five-digit order number, then the amount.
set -euo pipefail
awk -F, 'NR > 1 { print substr($1, 4, 5) "\t" $2 }' "$1"
