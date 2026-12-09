# LEARN: Shared data shapes (Pydantic models) that more than one service uses,
# LEARN: e.g. Money or PurchaseRequest. RULE: they live ONLY here, never copied
# LEARN: into a service, so all services always agree on what the data looks like.
