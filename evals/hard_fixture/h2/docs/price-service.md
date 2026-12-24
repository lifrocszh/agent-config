# Price service

Prices per customer group and region live in the price service. It allows 60 requests a minute and one night has
thousands of renewals, so a run must not ask for the same group and region over and over: `shop.pricebook` remembers
recent answers. Prices only change during the day, never during the nightly run.

Groups: `retail`, `trade`, `trade-eu`, `staff`. Regions: `west`, `east`, `north`, `eu-west`, `eu-north`.
