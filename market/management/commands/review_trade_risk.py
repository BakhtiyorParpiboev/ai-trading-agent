"""Preview SL/TP and lot sizing for a journaled candidate."""

import json
from pathlib import Path
from uuid import UUID

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from market.models import Decision, Proposal
from market.setup_review import review_lifecycle
from market.trade_risk import proposal_basis, trade_plan

BROKER_INPUTS = (
    "balance", "account_currency", "price_step", "value_per_price_unit_per_lot",
    "cost_per_lot", "min_lot", "lot_step", "max_lot",
)


class Command(BaseCommand):
    help = "Preview structural/ATR exit prices, calculate lots, or save an editable review draft."

    def add_arguments(self, parser):
        parser.add_argument("proposal_id", type=UUID)
        parser.add_argument("--broker-inputs", type=Path, help="Current balance, contract values and estimated costs.")
        parser.add_argument("--atr-buffer", help="ATR multiple added beyond the confirmed swing.")
        parser.add_argument("--entry", help="Planned entry price. Defaults to the signal price.")
        parser.add_argument("--sl", help="Reviewer-selected stop price.")
        parser.add_argument("--tp1", help="Reviewer-selected first target.")
        parser.add_argument("--tp2", help="Reviewer-selected second target.")
        parser.add_argument("--first-obstacle", help="First intervening structural level in the trade direction.")
        parser.add_argument("--save-draft", action="store_true", help="Save the preview without approving entry.")

    @transaction.atomic
    def handle(self, proposal_id, broker_inputs, atr_buffer, entry, sl, tp1, tp2,
               first_obstacle, save_draft, **options):
        try:
            query = Proposal.objects.select_for_update() if save_draft else Proposal.objects
            proposal = query.get(pk=proposal_id)
            basis = proposal_basis(proposal)
            if broker_inputs is None:
                if save_draft or any(value is not None for value in
                                     (atr_buffer, entry, sl, tp1, tp2, first_obstacle)):
                    raise ValueError("--broker-inputs is required to compute or save a trade plan.")
                return json.dumps(basis, sort_keys=True)
            broker = json.loads(broker_inputs.read_text())
            inputs = {key: broker[key] for key in BROKER_INPUTS}
            setup = proposal.evidence.get("spec", {}).get("kind")
            if setup not in ("line", "range"):
                raise ValueError("The proposal must identify its continuation or sideways setup.")
            plan = trade_plan(
                basis=basis, direction=proposal.direction, setup="sideways" if setup == "range" else "continuation",
                entry=proposal.entry_price if entry is None else entry, atr_buffer=atr_buffer, manual_sl=sl,
                manual_tp1=tp1, manual_tp2=tp2, first_obstacle=first_obstacle, **inputs,
            )
            if save_draft:
                latest = proposal.decisions.last()
                state = review_lifecycle(proposal)["state"]
                if proposal.confirmation_status != Proposal.Confirmation.PENDING or (
                    latest and latest.action != Decision.Action.WAIT
                ) or state not in ("PENDING_REVIEW", "WAIT_FOR_NEXT_CLOSE") or (
                    proposal.decisions.filter(fills__isnull=False).exists()
                ):
                    raise ValueError("Only a pending proposal without fills can receive a review draft.")
                proposal.risk = dict(proposal.risk, review_draft=plan)
                proposal.save(update_fields=("risk",))
            return json.dumps(dict(plan, draft_saved=save_draft), sort_keys=True)
        except (Proposal.DoesNotExist, OSError, KeyError, ValueError, TypeError, ArithmeticError) as exc:
            raise CommandError(f"Trade plan unavailable: {exc}") from exc
