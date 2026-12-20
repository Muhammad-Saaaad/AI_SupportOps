"""Fill in the labels of seeded historical tickets from the JSONL source.

The first seed inserted historical tickets without their labels, so category,
priority and recommended_action were null and requires_review was False.

Run from the repository root:
    python -m backend.db.backfill_historical_labels            # preview only
    python -m backend.db.backfill_historical_labels --apply    # write changes

Only fields that differ are changed; running it again changes nothing.
Each changed ticket gets a `labels_backfilled` event. --apply first writes
the current values to a JSON backup next to this script's working directory.
"""

import argparse
import asyncio
import json
from datetime import datetime
from pathlib import Path

from backend.app.modules.tickets.schemas import TicketUpdate
from backend.app.modules.tickets.service import TicketService
from backend.db.models import Ticket
from backend.db.seed import historical_ticket_labels, read_jsonl
from backend.db.session import SessionLocal

SOURCE = "historical_tickets_labeled.jsonl"
FIELDS = ("category", "priority", "requires_review", "recommended_action")


async def backfill(apply: bool) -> None:
    rows = read_jsonl(SOURCE)
    plan = []
    backup = {}
    missing = []

    async with SessionLocal() as db:
        for row in rows:
            ticket = await db.get(Ticket, row["ticket_id"])
            if ticket is None:
                missing.append(row["ticket_id"])
                continue
            wanted = historical_ticket_labels(row)
            changes = {
                field: value
                for field, value in wanted.items()
                if getattr(ticket, field) != value
            }
            if changes:
                plan.append((ticket.ticket_id, changes))
                backup[ticket.ticket_id] = {f: getattr(ticket, f) for f in FIELDS}

        print(f"{len(rows)} rows in {SOURCE}; {len(plan)} tickets need changes.")
        if missing:
            print(f"Not in the database (skipped): {', '.join(missing)}")
        for ticket_id, changes in plan[:5]:
            print(f"  {ticket_id}: {changes}")
        if len(plan) > 5:
            print(f"  ... and {len(plan) - 5} more")

        if not apply or not plan:
            if plan:
                print("Preview only. Re-run with --apply to write these changes.")
            return

        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup_path = Path(f"historical_labels_backup_{stamp}.json")
        backup_path.write_text(json.dumps(backup, indent=2), encoding="utf-8")
        print(f"Backed up current values to {backup_path.resolve()}")

        service = TicketService(db)
        for ticket_id, changes in plan:
            await service.update(
                ticket_id,
                TicketUpdate(**changes),
                actor_id="data_backfill",
                event_type="labels_backfilled",
                details={"source": SOURCE},
            )
        print(f"Updated {len(plan)} tickets.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true", help="write the changes")
    asyncio.run(backfill(parser.parse_args().apply))
