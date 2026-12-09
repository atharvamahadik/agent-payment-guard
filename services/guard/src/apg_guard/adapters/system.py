# LEARN: The real versions of the Clock and IdGenerator ports. They are tiny, but
# LEARN: keeping them here means the domain never touches the real clock directly.

from datetime import UTC, datetime
from uuid import UUID, uuid4


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)


class Uuid4Generator:
    def new_id(self) -> UUID:
        return uuid4()
