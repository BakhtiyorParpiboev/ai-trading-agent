"""Offline integrity checks for project agent configuration."""
from pathlib import Path
import tomllib
import unittest


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / ".codex"


class AgentProfiles(unittest.TestCase):
    def test_session_limit(self):
        config = tomllib.loads((CONFIG / "config.toml").read_text())
        self.assertEqual(config["agents"]["max_concurrent_threads_per_session"], 3)

    def test_role_bindings(self):
        roles = {"scanner_engineer", "data_integration_engineer",
                 "quantitative_researcher", "qa_engineer", "code_reviewer"}
        profiles = list((CONFIG / "agents").glob("*.toml"))
        self.assertEqual({path.stem for path in profiles}, roles)
        for path in profiles:
            with self.subTest(role=path.stem):
                profile = tomllib.loads(path.read_text())
                self.assertEqual(profile["name"], path.stem)
                self.assertTrue(profile["description"].strip())
                for name in ("common", path.stem):
                    source = f"docs/agents/{name}.md"
                    self.assertIn(source, profile["developer_instructions"])
                    self.assertTrue((ROOT / source).read_text().strip())
