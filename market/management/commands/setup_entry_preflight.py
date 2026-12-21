"""Run manual-entry checks against a specific journaled candidate."""

from contextlib import closing
from datetime import datetime
import json
from pathlib import Path
from uuid import UUID

from django.core.management.base import BaseCommand, CommandError

from market.data_validation import utc_label
from market.demo_risk import evaluate_demo_risk
from market.models import Proposal
from market.setup_review import review_lifecycle
from market.trade_risk import ENTRY_TIMEFRAMES
from scripts.validate_ctrader_feed import CTraderFeed, CTraderGate, Series, SystemClock, entry_market_checks, read_config


def candidate_preflight(proposal, clock, market_checks, risk_check=None):
    """Recheck the review after network I/O, which may cross the expiry boundary."""
    start = clock()
    review = review_lifecycle(proposal, now=datetime.fromisoformat(utc_label(start.now_ms)))
    result = dict(candidate_id=str(proposal.pk), review_lifecycle=review, preflight_passed=False, entry_authorized=False)
    if review["state"] != "CONFIRMED":
        return dict(result, status=review["state"])
    if not start.synchronized:
        return dict(result, status="CLOCK_SYNC_ERROR")
    market = market_checks()
    end = clock()
    proposal.refresh_from_db()
    review = review_lifecycle(proposal, now=datetime.fromisoformat(utc_label(end.now_ms)))
    result.update(review_lifecycle=review, market_checks=market)
    if review["state"] != "CONFIRMED":
        return dict(result, status=review["state"])
    if not end.synchronized:
        return dict(result, status="CLOCK_SYNC_ERROR")
    if risk_check is not None:
        risk = risk_check(end.now_ms)
        result["risk_checks"] = risk
        if risk["status"] != "PASS":
            return dict(result, status="RISK_BLOCKED")
    return dict(result, status=market["status"], preflight_passed=market["preflight_passed"])


class Command(BaseCommand):
    help = "Check a manually confirmed candidate before manual entry, including its next-close cutoff."

    def add_arguments(self, parser):
        parser.add_argument("proposal_id", type=UUID)
        parser.add_argument("--calendar", required=True, type=Path)
        parser.add_argument("--spread-history", type=Path)
        parser.add_argument("--news-calendar", type=Path)
        parser.add_argument("--news-max-age-s", type=int)
        parser.add_argument("--risk-inputs", type=Path, help="Demo account, positions, contract and FX snapshot.")
        parser.add_argument("--risk-limits", type=Path, help="Demo risk and freshness limits.")
        parser.add_argument("--live", action="store_true")

    def handle(self, proposal_id, calendar, spread_history, news_calendar, news_max_age_s, live,
               risk_inputs, risk_limits, **options):
        if (news_calendar is None) != (news_max_age_s is None) or (
            news_max_age_s is not None and news_max_age_s <= 0
        ):
            raise CommandError("Set --news-calendar and a positive --news-max-age-s together.")
        environment = "live" if live else "demo"
        try:
            proposal = Proposal.objects.get(pk=proposal_id)
            clock = SystemClock()
            if live and (risk_inputs or risk_limits):
                raise CommandError("Demo risk inputs cannot be used with --live.")
            inputs = json.loads(risk_inputs.read_text(), parse_float=str, parse_constant=str) if risk_inputs else None
            limits = json.loads(risk_limits.read_text(), parse_float=str, parse_constant=str) if risk_limits else None
            quote = None

            def risk_check(now_ms):
                if not isinstance(inputs, dict) or not isinstance(limits, dict):
                    return dict(status="BLOCK", blocked_by=["missing_demo_risk_inputs_or_limits"], lots="0")
                if proposal.stop_loss is None:
                    return dict(status="BLOCK", blocked_by=["missing_approved_stop"], lots="0")
                symbol = proposal.instrument.replace("/", "")
                kind = proposal.evidence.get("spec", {}).get("kind")
                snapshot = dict(inputs, symbol=symbol, timeframe=ENTRY_TIMEFRAMES[proposal.trigger_timeframe],
                                setup={"range": "sideways", "line": "continuation"}.get(kind),
                                direction=proposal.direction, stop=str(proposal.stop_loss),
                                quote=dict(quote or {}, symbol=symbol))
                return evaluate_demo_risk(snapshot, limits, now_ms, proposal_id=proposal.pk)

            def market_checks():
                nonlocal quote
                source = proposal.evidence.get("source", {}).get("feed", "")
                if proposal.evidence.get("mode") == "replay" or not source.startswith(f"cTrader/{environment}/"):
                    raise ValueError("Entry preflight requires a scanner candidate from the selected cTrader environment.")
                series = Series(proposal.instrument.replace("/", ""), ENTRY_TIMEFRAMES[proposal.trigger_timeframe])
                open_ms = proposal.evidence["trigger"]["open_ms"]
                validator = read_config(calendar, environment)
                with closing(CTraderFeed(environment, [series.symbol])) as feed:
                    gate = CTraderGate(validator, feed, clock, lookback=1)
                    market = entry_market_checks(
                        gate, series, open_ms,
                        environment=environment, spread_history=spread_history,
                        news_calendar=news_calendar, news_max_age_s=news_max_age_s,
                    )

                quote = gate.entry_quote
                return market

            result = candidate_preflight(proposal, clock, market_checks, None if live else risk_check)
            return json.dumps(result, allow_nan=False)
        except (Proposal.DoesNotExist, OSError, ValueError, KeyError, TypeError) as exc:
            raise CommandError(f"Setup preflight unavailable: {exc}") from exc
