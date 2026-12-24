# Nightly renewals

`shop.renewals.run_renewals` charges the subscriptions that are due. When finance reports a wrong charge, support saves
the whole run under `incidents/`, one JSON object per line in processing order. `charged_cents` is what we took,
`agreed_cents` is what the customer agreed to.
