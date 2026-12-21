"""Read the evidence of an individual setup review."""

import json
from uuid import UUID

from django.core.management.base import BaseCommand, CommandError

from market.models import Decision, Proposal
from market.setup_notifications import inbox
from market.setup_review import review_lifecycle


class Command(BaseCommand):
    help = "Show the saved setup score, review routing and latest journal decision."

    def add_arguments(self, parser):
        parser.add_argument("proposal_id", type=UUID)

    def handle(self, proposal_id, **options):
        try:
            proposal = Proposal.objects.get(pk=proposal_id)
        except Proposal.DoesNotExist as exc:
            raise CommandError("Candidate not found.") from exc
        decision = proposal.decisions.last()
        actions = {Decision.Action.PASS: "Reject", Decision.Action.WAIT: "Wait", Decision.Action.TAKE: "Confirm"}
        evidence = proposal.evidence
        context = evidence.get("context", {})
        lifecycle = review_lifecycle(proposal)
        confirmation = Proposal.Confirmation.EXPIRED if lifecycle["state"] == "EXPIRED" else proposal.confirmation_status
        return json.dumps(dict(
            candidate_id=str(proposal.id), instrument=proposal.instrument, direction=proposal.direction,
            trigger_timeframe=proposal.trigger_timeframe, signal_utc=proposal.proposed_at.isoformat(),
            rule_version=proposal.rule_version, confirmation_status=confirmation, review_lifecycle=lifecycle,
            setup_quality=evidence.get("setup_quality", dict(status="NO_RECORDED_SCORE", percent=None)),
            latest_decision=dict(action=actions[decision.action], at=decision.decided_at.isoformat(),
                                 reason=decision.reason) if decision else None,
            captured_entry_checks=dict(stale_quote=context.get("stale_quote"), news=context.get("news"),
                                       spread=evidence.get("spread")),
            risk_draft=proposal.risk.get("review_draft"),
            setup_notifications=inbox(proposal),
        ), sort_keys=True)
