# LEARN: "domain" = the brain of the service: the actual business rules (for the
# LEARN: guard: approve, ask the human, or block). It is plain Python only.
# LEARN: RULE: code here must never import FastAPI, Stripe, LLM SDKs, or databases.
# LEARN: Why? So the rules can be tested quickly with no internet, no database, and
# LEARN: so we can swap Stripe or the LLM later without touching the rules.
# LEARN: The domain describes what it NEEDS as "ports" (Python Protocols, like a
# LEARN: plug shape). The adapters/ folder provides the real plugs.
