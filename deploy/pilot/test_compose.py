"""Offline Compose checks with synthetic values. Never load a deployment environment or start services."""
import json
import os
import subprocess
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXAMPLE = {
    "PILOT_DB_PASSWORD": "synthetic",
    "PILOT_APP_SECRET_KEY": "synthetic",
    "ATS_PILOT_TENANT": "carbon",
    "ATS_ACCESS_TEAM": "team-name",
    "ATS_ACCESS_AUD": "synthetic",
    "ATS_PILOT_GRANTS_FILE": str(HERE / "bank.example.json"),
    "PUBLIC_URL": "https://pilot.example",
}


def render(**env):
    return subprocess.run(
        ["docker", "compose", "--env-file", os.devnull, "-f", "compose.yml", "config", "--format", "json"],
        cwd=HERE, env={"PATH": os.environ["PATH"], **env}, capture_output=True, text=True, check=False)


class PilotCompose(unittest.TestCase):
    def test_missing_configuration_stops_compose(self):
        for key in EXAMPLE:
            with self.subTest(key=key):
                result = render(**{k: v for k, v in EXAMPLE.items() if k != key})
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(key, result.stderr)

    def test_isolated_stack(self):
        result = render(**EXAMPLE)
        self.assertEqual(result.returncode, 0, result.stderr)
        config = json.loads(result.stdout)
        services = config["services"]
        self.assertEqual(set(services), {"api", "web", "db"})
        self.assertEqual(config["name"], "ats-pilot-carbon")
        self.assertEqual(services["web"]["ports"][0]["host_ip"], "127.0.0.1")
        self.assertNotIn("ports", services["db"])
        api = services["api"]
        self.assertNotIn("ports", api)
        self.assertEqual(api["environment"]["ATS_AUTH_MODE"], "pilot")
        self.assertEqual(api["environment"]["ATS_AI"], "mock")
        mount, = api["volumes"]
        self.assertTrue(mount["read_only"])
        self.assertFalse(mount.get("bind", {}).get("create_host_path", False))
        self.assertEqual(mount["target"], api["environment"]["ATS_PILOT_GRANTS_FILE"])


if __name__ == "__main__":
    unittest.main()
