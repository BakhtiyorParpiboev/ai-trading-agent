"""Record a human choice to reject or wait on a pending setup."""

import json
from uuid import UUID

from django.core.management.base import BaseCommand, CommandError

from market.models import Decision, Proposal, SetupNotification
from market.setup_notifications import record_review


class Command(BaseCommand):
    help = "Disqualify a setup or park it until the next trigger candle closes."

    def add_arguments(self, parser):
        parser.add_argument("proposal_id", type=UUID)
        parser.add_argument("action", choices=["reject", "wait"])
        parser.add_argument("--reason", required=True)

    def handle(self, proposal_id, action, reason, **options):
        code = Decision.Action.PASS if action == "reject" else Decision.Action.WAIT
        try:
            decision = record_review(proposal_id, code, reason)
        except (Proposal.DoesNotExist, SetupNotification.DoesNotExist, ValueError) as exc:
            raise CommandError(f"Setup review unavailable: {exc}") from exc
        return json.dumps(dict(candidate_id=str(proposal_id), decision_id=str(decision.id),
                               review_state="DISQUALIFIED" if action == "reject" else "WAIT_FOR_NEXT_CLOSE"))
