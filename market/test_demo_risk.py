from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from django.core.management import call_command
from django.test import SimpleTestCase

from market.demo_risk import check_risk

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = ROOT / "scripts/test_fixtures/demo-risk.json"
LIMITS = ROOT / "config/demo/risk-limits.example.json"
NOW = 1800000000000


class DemoRiskTests(SimpleTestCase):
    def setUp(self):
        self.data = json.loads(SNAPSHOT.read_text())
        self.limits = json.loads(LIMITS.read_text())

    def evaluate(self, now=NOW):
        return check_risk(self.data, self.limits, now)

    def blocked(self, reason):
        result = self.evaluate()
        self.assertEqual(result["status"], "BLOCK")
        self.assertEqual(result["lots"], "0")
        self.assertIn(reason, result["blocked_by"])

    def assert_block_is_audited(self, blocked_by, evidence=None):
        with TemporaryDirectory() as folder, self.settings(BASE_DIR=Path(folder)):
            snapshot = Path(folder, "snapshot.json")
            limits = Path(folder, "limits.json")
            snapshot.write_text(json.dumps(self.data))
            limits.write_text(json.dumps(self.limits))
            output = StringIO()
            call_command("check_demo_risk", str(snapshot), "--limits", str(limits),
                         "--now-ms", str(NOW), stdout=output)
            result = json.loads(output.getvalue())
            self.assertEqual((result["status"], result["lots"], result["blocked_by"]),
                             ("BLOCK", "0", blocked_by))
            self.assertFalse(result["entry_authorized"])
            self.assertEqual(result["policy_version"], "demo-risk-v1")
            if evidence is not None:
                self.assertIn(dict(evidence, check=blocked_by[0], status="BLOCK"), result["checks"])
            audit, = Path(folder, "output/demo-risk-audit").glob("*.json")
            record = json.loads(audit.read_text())
            self.assertEqual(record["result"], result)
            saved = record["evaluated_inputs"]
            self.assertEqual(saved["policy_version"], result["policy_version"])
            self.assertEqual(check_risk(**saved), result)

    def test_risk_replay_checks_saved_policy_version(self):
        inputs = dict(snapshot=self.data, limits=self.limits, now_ms=NOW + 3001)
        legacy = check_risk(**inputs)
        self.assertEqual(legacy["blocked_by"], ["quote_age"])
        self.assertEqual(check_risk(**inputs, policy_version="demo-risk-v1"), legacy)
        with self.assertRaisesRegex(ValueError, "Unsupported demo risk policy version"):
            check_risk(**inputs, policy_version="unknown")

    def test_deterministic_cli_and_floor(self):
        outputs = []
        for _ in range(2):
            stream = StringIO()
            call_command("check_demo_risk", str(SNAPSHOT), "--limits", str(LIMITS),
                         "--now-ms", str(NOW), stdout=stream)
            outputs.append(stream.getvalue())
        self.assertEqual(*outputs)
        result = json.loads(outputs[0])
        self.assertEqual((result["status"], result["lots"], result["risk_cash_used"]),
                         ("PASS", "0.19", "39.52"))
        self.assertFalse(result["entry_authorized"])
        self.limits["risk_bps"]["H1"] = 20
        self.assertEqual(self.evaluate()["lots"], "0.09")
        self.limits["risk_bps"]["H1"] = 41
        self.blocked("strategy_risk_bps")

    def test_missing_conversion_quotes(self):
        self.assertNotIn("conversion", self.data)
        self.assertEqual(self.evaluate()["status"], "PASS")
        self.data["account"]["currency"] = "EUR"
        cases = [({}, ["conversion"]), ({"conversion": None}, ["conversion"]),
                 ({"conversion": {}}, ["conversion.pair", "conversion.bid", "conversion.ask", "conversion.source_ms"])]
        for pair in ("USD/EUR", "EUR/USD"):
            quote = dict(pair=pair, bid="0.79", ask="0.80", source_ms=NOW)
            for key in quote:
                partial = quote.copy()
                del partial[key]
                for fx in (partial, dict(partial, **{key: None}), dict(partial, **{key: " "})):
                    cases.append(({"conversion": fx}, [f"conversion.{key}"]))
        for fields, missing in cases:
            with self.subTest(fields=fields):
                result = check_risk({**self.data, **fields}, self.limits, NOW)
                self.assertEqual(result["status"], "BLOCK")
                self.assertEqual(result["blocked_by"], ["conversion"])
                self.assertFalse(result["entry_authorized"])
                self.assertEqual(result["lots"], "0")
                self.assertNotIn("calculated_lots", result)
                self.assertEqual(result["checks"][-1], dict(check="conversion", status="BLOCK",
                                 reason="missing_conversion_quote", missing=missing))

    def test_missing_conversion_audit_replays(self):
        self.data["account"].update(currency="EUR", account_id="private")
        with TemporaryDirectory() as folder, self.settings(BASE_DIR=Path(folder)):
            path = Path(folder, "inputs.json")
            for fields in ({}, {"conversion": dict(pair="USD/EUR", bid="0.79", source_ms=NOW)}):
                path.write_text(json.dumps({**self.data, **fields}))
                output = StringIO()
                call_command("check_demo_risk", str(path), "--limits", str(LIMITS),
                             "--now-ms", str(NOW), stdout=output)
                files = list(Path(folder, "output/demo-risk-audit").glob("*.json"))
                self.assertEqual(len(files), 2 if fields else 1)
                records = [json.loads(file.read_text()) for file in files]
                record, = [r for r in records if r["result"] == json.loads(output.getvalue())]
                self.assertEqual(record["result"]["policy_version"], "demo-risk-v1")
                saved = record["evaluated_inputs"]
                self.assertNotIn("account_id", saved["snapshot"]["account"])
                self.assertEqual("conversion" in saved["snapshot"], bool(fields))
                if fields:
                    self.assertEqual(saved["snapshot"]["conversion"], fields["conversion"])
                self.assertEqual(check_risk(**saved), record["result"])

    def test_invalid_stop_distances_block_before_sizing(self):
        for direction, entry, exit_quote, crossed, off_grid in (
            ("LONG", "1.1", "1.0999", "1.10001", "1.099885"),
            ("SHORT", "1.0999", "1.1", "1.09989", "1.100015"),
        ):
            for stop in (entry, exit_quote, "1.09995", crossed, off_grid):
                with self.subTest(direction=direction, stop=stop):
                    self.data.update(direction=direction, stop=stop)
                    result = self.evaluate()
                    self.assertEqual(result["status"], "BLOCK")
                    self.assertEqual(result["blocked_by"], ["stop"])
                    self.assertEqual(result["lots"], "0")
                    self.assertFalse(result["entry_authorized"])
                    self.assertNotIn("calculated_lots", result)
                    self.assertEqual(result["checks"][-1], {
                        "check": "stop", "status": "BLOCK", "entry": entry,
                        "exit_quote": exit_quote, "price_step": "0.00001", "stop": stop,
                        "reason": "stop_off_price_grid" if stop == off_grid else "stop_already_triggered",
                    })

    def test_stop_one_tick_beyond_exit_quote_includes_spread(self):
        self.limits["risk_bps"]["H1"] = 1
        for direction, stop in (("LONG", "1.09989"), ("SHORT", "1.10001")):
            with self.subTest(direction=direction):
                self.data.update(direction=direction, stop=stop)
                result = self.evaluate()
                self.assertEqual(result["status"], "PASS")
                self.assertEqual(result["stop_distance"], "0.00011")

    def test_invalid_stop_audit_replays(self):
        with TemporaryDirectory() as folder, self.settings(BASE_DIR=Path(folder)):
            path = Path(folder, "inputs.json")
            directory = Path(folder, "output/demo-risk-audit")
            inputs = self.data
            inputs["conversion"] = "ignored for USD"
            stops = ("1.0999", "0", "-1", None, float("nan"), float("inf"), "")
            cases = [dict(inputs, stop=stop) for stop in stops]
            cases.append({key: value for key, value in inputs.items() if key != "stop"})
            cases.append(dict(inputs, stop="1.0999", account=dict(inputs["account"], currency="EUR"),
                              conversion=dict(pair="USD/EUR", bid="0.79", ask="0.80", source_ms=NOW)))
            records = set()
            for snapshot in cases:
                with self.subTest(stop=snapshot.get("stop"), currency=snapshot["account"]["currency"]):
                    path.write_text(json.dumps(snapshot))
                    output = StringIO()
                    call_command("check_demo_risk", str(path), "--limits", str(LIMITS),
                                 "--now-ms", str(NOW), stdout=output)
                    files = set(directory.glob("*.json"))
                    new_file, = files - records
                    records = files
                    record = json.loads(new_file.read_text())
                    result = json.loads(output.getvalue())
                    self.assertEqual(result["blocked_by"], ["stop"])
                    self.assertEqual(result["lots"], "0")
                    self.assertEqual(result["policy_version"], "demo-risk-v1")
                    self.assertEqual(record["result"], result)
                    saved = record["evaluated_inputs"]
                    self.assertEqual("stop" in saved["snapshot"], "stop" in snapshot)
                    if snapshot["account"]["currency"] == "EUR":
                        self.assertEqual(saved["snapshot"]["conversion"], snapshot["conversion"])
                    else:
                        self.assertNotIn("conversion", saved["snapshot"])
                    self.assertEqual(check_risk(**saved), result)

    def test_conversion_liability_side_and_missing_data(self):
        self.data["account"]["currency"] = "EUR"
        self.blocked("conversion")
        self.data["conversion"] = dict(pair="USD/EUR", bid="0.79", ask="0.80", source_ms=NOW)
        direct = self.evaluate()
        self.assertEqual(direct["risk_cash_per_lot"], "168")
        self.assertEqual(direct["lots"], "0.23")
        self.data["conversion"].update(pair="EUR/USD", bid="1.25", ask="1.26")
        self.assertEqual(self.evaluate()["lots"], direct["lots"])
        self.data["conversion"]["source_ms"] -= 3001
        self.blocked("conversion_age")
        self.data["conversion"]["pair"] = "GBP/USD"
        self.blocked("conversion")

    def test_short_range_and_minimum_size(self):
        self.data.update(timeframe="M15", setup="sideways", direction="SHORT", stop="1.10190")
        result = self.evaluate()
        self.assertEqual(result["entry"], "1.0999")
        self.assertEqual(result["lots"], "0.08")
        self.data["contract"]["min_lot"] = "0.05"
        self.blocked("size")
        self.data["stop"] = "1.10000"
        self.blocked("stop")

    def test_minimum_trade_size_at_budget_boundary(self):
        for setup, minimum, balance, just_below, expected_lots in (
            ("continuation", "0.20", "10400", "10399.99", "0.2"),
            ("sideways", "0.09", "9360", "9359.99", "0.18"),
        ):
            with self.subTest(setup=setup):
                self.data["setup"] = setup
                self.data["contract"]["min_lot"] = minimum
                self.data["account"]["balance"] = balance
                at_minimum = self.evaluate()
                self.assertEqual((at_minimum["status"], at_minimum["lots"]), ("PASS", expected_lots))
                self.assertEqual(at_minimum["risk_cash_used"], at_minimum["risk_cash_limit"])

                self.data["account"]["balance"] = just_below
                below = self.evaluate()
                self.assertEqual((below["status"], below["lots"], below["blocked_by"]), ("BLOCK", "0", ["size"]))
                size = next(check for check in below["checks"] if check["check"] == "size")
                self.assertEqual(size["minimum_lots"], expected_lots)
                self.assertEqual(size["reason"], "minimum_lot_exceeds_budget_or_limit")

    def test_trade_size_rounds_down_to_increment_and_broker_cap(self):
        self.data["account"]["balance"] = "13000"
        for setup, maximum, lots, increment in (
            ("continuation", "100", "0.24", "0.03"),
            ("continuation", "0.17", "0.15", "0.03"),
            ("sideways", "0.21", "0.18", "0.06"),
        ):
            with self.subTest(setup=setup, maximum=maximum):
                self.data["setup"] = setup
                self.data["contract"].update(min_lot="0.03", lot_step="0.03", max_lot=maximum)
                result = self.evaluate()
                self.assertEqual((result["status"], result["lots"]), ("PASS", lots))
                size = next(check for check in result["checks"] if check["check"] == "size")
                self.assertEqual(size["lot_increment"], increment)

    def test_invalid_lot_grid_blocks(self):
        contract = self.data["contract"]
        for changes in (dict(lot_step="0"), dict(lot_step="-0.01"), dict(lot_step="NaN"),
                        dict(min_lot="0.015"), dict(min_lot="0"), dict(max_lot="0.005")):
            with self.subTest(changes=changes):
                self.data["contract"] = dict(contract, **changes)
                result = self.evaluate()
                self.assertEqual((result["status"], result["lots"], result["blocked_by"]),
                                 ("BLOCK", "0", ["contract"]))
                self.assertEqual(result["checks"][-1]["reason"], "invalid_lot_grid")
                self.assertNotIn("calculated_lots", result)

    def test_trade_size_blocks_are_recorded_and_replayable(self):
        self.data["account"]["positions"][0]["broker_id"] = "private"
        contract = self.data["contract"]
        self.data["setup"] = "sideways"
        with TemporaryDirectory() as folder, self.settings(BASE_DIR=Path(folder)):
            snapshot_path = Path(folder, "inputs.json")
            limits_path = Path(folder, "limits.json")
            directory = Path(folder, "output/demo-risk-audit")
            audit_files = set()
            for reason in ("minimum_lot_exceeds_budget_or_limit", "invalid_lot_grid"):
                with self.subTest(reason=reason):
                    if reason == "invalid_lot_grid":
                        self.data["contract"] = {key: value for key, value in contract.items() if key != "lot_step"}
                        del self.limits["max_spread_ticks"]
                    else:
                        self.data["contract"] = dict(contract, min_lot="0.09", lot_step="0.03", max_lot="0.17")
                    snapshot_path.write_text(json.dumps(self.data))
                    limits_path.write_text(json.dumps(self.limits))
                    out = StringIO()
                    call_command("check_demo_risk", str(snapshot_path), "--limits", str(limits_path),
                                 "--now-ms", str(NOW), stdout=out)
                    files = set(directory.glob("*.json"))
                    audit, = files - audit_files
                    audit_files = files
                    record = json.loads(audit.read_text())
                    result = json.loads(out.getvalue())
                    self.assertEqual(result["lots"], "0")
                    self.assertFalse(result["entry_authorized"])
                    self.assertEqual(result["policy_version"], "demo-risk-v1")
                    self.assertIn(reason, [check.get("reason") for check in result["checks"]])
                    self.assertEqual(record["result"], result)
                    saved = record["evaluated_inputs"]
                    self.assertEqual(saved["snapshot"]["contract"], self.data["contract"])
                    account = saved["snapshot"]["account"]
                    if reason == "invalid_lot_grid":
                        self.assertNotIn("positions", account)
                    else:
                        self.assertNotIn("broker_id", account["positions"][0])
                    self.assertEqual(check_risk(**saved), result)

    def test_exposure_caps_count_existing_and_new_without_netting(self):
        self.data["account"]["positions"][0]["symbol"] = "EUR/USD"
        self.limits.update(max_positions=1, max_total_risk_bps=64, max_gross_multiple=3)
        self.assertEqual(self.evaluate()["blocked_by"],
                         ["open_positions", "total_risk_cash", "symbol_risk_cash", "gross_notional"])
        self.limits.update(max_positions=2, max_total_risk_bps="64.52",
                           max_symbol_risk_bps="64.52", max_gross_multiple="3.29")
        self.assertEqual(self.evaluate()["status"], "PASS")
        self.data["account"]["positions_complete"] = False
        self.blocked("exposure")

    def test_spread_and_age_boundaries(self):
        self.limits["max_spread_ticks"]["EURUSD"] = 10
        self.assertEqual(self.evaluate(NOW + 3000)["status"], "PASS")
        self.assertEqual(self.evaluate(NOW + 3001)["blocked_by"], ["quote_age"])
        self.data["quote"].update(bid="1.09989", source_ms=NOW+1)
        self.data["account"]["source_ms"] -= 15001
        self.assertEqual(self.evaluate()["blocked_by"], ["account_age", "quote_age", "spread_ticks"])

    def test_stale_and_future_snapshot_timestamps_block_and_replay(self):
        self.data["account"]["currency"] = "EUR"
        self.data["conversion"] = dict(pair="USD/EUR", bid="0.79", ask="0.80", source_ms=NOW)
        for source in ("account", "quote", "conversion"):
            with self.subTest(source=source):
                limit = self.limits[f"max_{source}_age_ms"]
                self.data[source]["source_ms"] = NOW - limit
                self.assertEqual(self.evaluate()["status"], "PASS")
                for age in (limit + 1, -1):
                    with self.subTest(age=age):
                        self.data[source]["source_ms"] = NOW - age
                        self.assert_block_is_audited([f"{source}_age"], {"age_ms": age, "max_age_ms": limit})
                self.data[source]["source_ms"] = NOW

    def test_risk_limits_block_and_replay_above_inclusive_caps(self):
        for timeframe, cap in (("H1", 40), ("M15", 20)):
            with self.subTest(timeframe=timeframe):
                self.data["timeframe"] = timeframe
                self.assertEqual(self.evaluate()["status"], "PASS")
                self.limits["risk_bps"][timeframe] = cap + 1
                self.assert_block_is_audited(["strategy_risk_bps"], {"actual": str(cap + 1), "maximum": str(cap)})
                self.limits["risk_bps"][timeframe] = cap
        self.data["timeframe"] = "H1"
        self.limits["max_spread_ticks"]["EURUSD"] = 10
        self.assertEqual(self.evaluate()["status"], "PASS")
        self.limits["max_spread_ticks"]["EURUSD"] = 9
        self.assert_block_is_audited(["spread_ticks"], {"actual": "10", "maximum": "9"})
        self.limits["max_spread_ticks"]["EURUSD"] = 10

        self.data["account"]["positions"][0]["symbol"] = "EUR/USD"
        self.limits["max_symbol_risk_bps"] = 100
        for check, key, cap, reduced, actual, maximum in (
            ("open_positions", "max_positions", 2, 1, "2", "1"),
            ("total_risk_cash", "max_total_risk_bps", "64.52", "64.51", "64.52", "64.51"),
            ("symbol_risk_cash", "max_symbol_risk_bps", "64.52", "64.51", "64.52", "64.51"),
            ("gross_notional", "max_gross_multiple", "3.29", "3.289999", "32900", "32899.99"),
        ):
            with self.subTest(check=check):
                self.limits[key] = cap
                self.assertEqual(self.evaluate()["status"], "PASS")
                self.limits[key] = reduced
                self.assert_block_is_audited([check], {"actual": actual, "maximum": maximum})
                self.limits[key] = cap

    def test_breached_limit_audit_replays_additional_invalid_input(self):
        self.limits["risk_bps"]["H1"] = 41
        spreads = self.limits.pop("max_spread_ticks")
        self.assert_block_is_audited(["strategy_risk_bps", "spread"])
        self.limits["max_spread_ticks"] = spreads
        self.data["account"].update(currency="EUR")
        self.data["conversion"] = "invalid"
        self.assert_block_is_audited(["strategy_risk_bps", "conversion"])
        del self.data["account"]
        self.assert_block_is_audited(["strategy_risk_bps", "account"])

    def test_reject_mismatches_and_bad_inputs(self):
        for section, field, value in (("contract", "symbol", "BTCUSD"), ("quote", "symbol", "SPX500"),
                                      ("contract", "lot_step", "0"), ("quote", "ask", "NaN"),
                                      ("account", "balance", "-1"), ("quote", "bid", "1.2")):
            with self.subTest(field=field):
                self.data = json.loads(SNAPSHOT.read_text())
                self.data[section][field] = value
                self.blocked(section)
