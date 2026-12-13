"""Дані «Резерв+» і «Оберіг» окремо: префікс типу в ключах картки та історії."""
import json

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

COMMON = {"surname", "name", "patronymic", "birth_date", "rnokpp", "composition", "army"}


def upgrade() -> None:
    db = op.get_bind()
    kinds = dict(db.execute(sa.text("select id, doc_type from document")).all())
    last = {}
    rows = db.execute(sa.text("select id, person_id, field, document_id, applied from change order by id")).all()
    for cid, pid, field, did, applied in rows:
        kind = kinds.get(did) or last.get((pid, field), "rezerv")
        if applied:
            last[(pid, field)] = kind
        if field not in COMMON:
            db.execute(sa.text("update change set field = :f where id = :i"), {"f": f"{kind}.{field}", "i": cid})
    for pid, current, dates in db.execute(sa.text("select id, current, dates from person")).all():
        current = json.loads(current) if isinstance(current, str) else current
        dates = json.loads(dates) if isinstance(dates, str) else dates

        def name(k):
            return k if k in COMMON or "." in k else f"{last.get((pid, k), 'rezerv')}.{k}"

        new_dates = {name(k): [d[0], d[1] if d[1] == "manual" else last.get((pid, k), "rezerv")]
                     for k, d in dates.items()}
        db.execute(sa.text("update person set current = :c, dates = :d where id = :i"),
                   {"c": json.dumps({name(k): v for k, v in current.items()}), "d": json.dumps(new_dates), "i": pid})


def downgrade() -> None:
    pass
