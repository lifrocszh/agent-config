# Accounting import

The nightly CSV from `export_csv` is loaded by accounting. Totals in it are pre-tax: accounting adds tax itself.
`scripts/reconcile.py` checks the same pre-tax figures against the ledger, and `scripts/ledger_import.sh` turns the
CSV into ledger rows. One ledger row belongs to exactly one order.
