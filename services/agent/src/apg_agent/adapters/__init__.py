# LEARN: "adapters" = code that talks to the outside world: the database, Stripe,
# LEARN: an LLM, other services. Each adapter fits a "port" defined in domain/.
# LEARN: Example later: domain says "I need something that can save a decision";
# LEARN: an adapter here does it with Postgres. In tests we use a fake one instead.
