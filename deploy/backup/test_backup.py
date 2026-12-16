"""Validate the backup Compose graph and judge links without a Docker daemon."""

import json
import os
import re
import subprocess
import unittest
from pathlib import Path

BACKUP = Path(__file__).resolve().parent
RELEASE = "1" * 40


def compose_config(*profile, **overrides):
    env = {key: value for key, value in os.environ.items() if not key.startswith(("ATS_BACKUP_", "COMPOSE_"))}
    env.update({
        "ATS_BACKUP_RELEASE": RELEASE,
        "ATS_BACKUP_DB_CARBON": "test-carbon-db",
        "ATS_BACKUP_DB_SILICO": "test-silico-db",
        "ATS_BACKUP_APP_CARBON": "test-carbon-app",
        "ATS_BACKUP_APP_SILICO": "test-silico-app",
        **overrides,
    })
    result = subprocess.run(
        ["docker", "compose", "-f", "compose.yml", *profile, "config", "--format", "json"],
        cwd=BACKUP, env=env, check=True, capture_output=True, text=True,
    )
    return json.loads(result.stdout)


class BackupTest(unittest.TestCase):
    def test_local_profile_is_isolated_and_configurable(self):
        carbon = "http://localhost:5391"
        config = compose_config(ATS_BACKUP_CARBON_PORT="5391", ATS_BACKUP_CARBON_URL=carbon)
        services = config["services"]
        self.assertEqual(config["name"], "ats-backup")
        self.assertEqual(set(services), {"db-carbon", "db-silico", "api-carbon", "api-silico", "proxy"})
        self.assertEqual(services["api-carbon"]["environment"]["PUBLIC_URL"], carbon)
        self.assertEqual(services["api-silico"]["environment"]["ATS_SIBLING_URL"], carbon)
        ports = services["proxy"]["ports"]
        self.assertEqual({port["host_ip"] for port in ports}, {"127.0.0.1"})
        self.assertEqual({port["target"]: port["published"] for port in ports}, {8080: "5380", 8081: "5391", 8082: "5382"})
        self.assertTrue(config["networks"]["data"]["internal"])
        self.assertEqual(services["proxy"]["environment"], {
            "ATS_BACKUP_JUDGE_PORT": "5380", "ATS_BACKUP_CARBON_PORT": "5391", "ATS_BACKUP_SILICO_PORT": "5382",
        })

    def test_public_profile_routes_to_local_tenants(self):
        config = compose_config("--profile", "public", ATS_BACKUP_TUNNEL_TOKEN="test-token")
        services = config["services"]
        self.assertEqual(set(services["cloudflared"]["networks"]), {"edge"})
        self.assertEqual(services["cloudflared"]["environment"]["TUNNEL_TOKEN"], "test-token")
        self.assertEqual(services["proxy"]["build"]["args"]["GIT_COMMIT"], RELEASE)
        for tenant, peer in (("carbon", "silico"), ("silico", "carbon")):
            with self.subTest(tenant=tenant):
                api = services[f"api-{tenant}"]
                db = services[f"db-{tenant}"]
                self.assertEqual(api["build"]["args"]["GIT_COMMIT"], RELEASE)
                self.assertEqual(api["depends_on"][f"db-{tenant}"]["condition"], "service_healthy")
                self.assertEqual(set(api["networks"]), {"data"})
                self.assertEqual(api["environment"]["ATS_AI"], "mock")
                self.assertNotIn("ANTHROPIC_API_KEY", api["environment"])
                self.assertEqual(api["environment"]["PUBLIC_URL"], f"https://ats-{tenant}-backup.vad37.com")
                self.assertEqual(api["environment"]["ATS_SIBLING_URL"], f"https://ats-{peer}-backup.vad37.com")
                self.assertIn(f"@db-{tenant}:5432/ats", api["environment"]["DATABASE_URL"])
                self.assertEqual(db["volumes"][0]["source"], f"db-{tenant}")
                self.assertIn("SELECT 1 FROM jobs", api["healthcheck"]["test"][-1])
                self.assertNotIn("ports", db)

    def test_judge_link_origins_are_scoped_to_the_listener(self):
        caddy = (BACKUP / "Caddyfile").read_text(encoding="utf-8")
        self.assertRegex(caddy, r"\(judge\) \{[\s\S]*?root \* /srv/judge[\s\S]*?templates @judge_docs")
        self.assertEqual(caddy.count("templates @judge_docs"), 1)
        self.assertIn("carbon_origin {args[0]}", caddy)
        self.assertIn("silico_origin {args[1]}", caddy)
        self.assertIn(
            "http://:8080 {\n\timport judge http://localhost:{$ATS_BACKUP_CARBON_PORT:5381} "
            "http://localhost:{$ATS_BACKUP_SILICO_PORT:5382}",
            caddy,
        )
        self.assertIn(
            "http://ats-backup.vad37.com {\n\timport judge https://ats-carbon-backup.vad37.com "
            "https://ats-silico-backup.vad37.com", caddy,
        )
        self.assertIn("redir {args[1]}/llms.txt 302", caddy)
        for tenant, port in (("carbon", 8081), ("silico", 8082)):
            self.assertIn(f"http://ats-{tenant}-backup.vad37.com {{\n\timport tenant api-{tenant} https://ats-backup.vad37.com", caddy)
            self.assertIn(f"http://:{port} {{\n\timport tenant api-{tenant} http://localhost:{{$ATS_BACKUP_JUDGE_PORT:5380}}", caddy)

    def test_judge_documents_parameterize_every_tenant_link(self):
        for filename, links_per_tenant in (("index.html", 2), ("llms.txt", 3)):
            with self.subTest(filename=filename):
                document = (BACKUP / "judge" / filename).read_text(encoding="utf-8")
                placeholders = re.findall(r'{{placeholder "http\.vars\.(carbon|silico)_origin"}}', document)
                self.assertEqual(placeholders.count("carbon"), links_per_tenant)
                self.assertEqual(placeholders.count("silico"), links_per_tenant)
                self.assertNotRegex(document, r"https?://")
                self.assertNotIn("/mcp", document)
                self.assertNotIn('/telemetry/"', document)


if __name__ == "__main__":
    unittest.main()
