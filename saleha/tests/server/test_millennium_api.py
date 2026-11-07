"""
Saleha Tests: Millennium Research OS & Autonomous Prover REST/SSE API.

Tests real HTTP client calls against SalehaAPIHandler for:
- Problems list, isomorphisms, CEGIS specs, and engine status
- Research cycle, CEGIS formal SMT verification, and Lean 4 export
- Autonomous proving campaign execution
- Server-Sent Events (SSE) live proof streaming
- Security & authentication gates
"""

from __future__ import annotations

import json
import threading
import unittest
import urllib.error
import urllib.request
from http.server import HTTPServer
from typing import Any, Dict, Optional

from saleha.server import web_server
from saleha.server.web_server import SalehaAPIHandler

LAUNCH_TOKEN = "test-millennium-token-xyz"


class MillenniumApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        web_server.set_auth_token(LAUNCH_TOKEN)
        cls.server = HTTPServer(("127.0.0.1", 0), SalehaAPIHandler)
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        cls.server_thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.server_thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def _call(
        self,
        path: str,
        body: Optional[Dict[str, Any]] = None,
        token: Optional[str] = LAUNCH_TOKEN,
    ) -> Dict[str, Any]:
        url = self.base + path
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"}
        if token:
            headers["X-Saleha-Token"] = token
        req = urllib.request.Request(url, data=data, headers=headers)
        with urllib.request.urlopen(req) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def test_unauthorized_access_rejected(self) -> None:
        url = self.base + "/api/research/millennium/problems"
        req = urllib.request.Request(url, headers={"Content-Type": "application/json"})
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(req)
        self.assertEqual(ctx.exception.code, 401)

    def test_get_problems_list(self) -> None:
        res = self._call("/api/research/millennium/problems")
        self.assertIn("problems", res)
        self.assertEqual(res["total_problems"], 7)
        domains = [p["domain"] for p in res["problems"]]
        self.assertIn("RIEMANN_HYPOTHESIS", domains)
        self.assertIn("YANG_MILLS", domains)

    def test_get_isomorphisms_and_status(self) -> None:
        iso = self._call("/api/research/millennium/isomorphisms")
        self.assertIn("bridges", iso)
        self.assertGreaterEqual(iso["total_bridges"], 4)

        status = self._call("/api/research/millennium/status")
        self.assertEqual(status["status"], "online")
        self.assertIn("Z3 SMT", status["formal_verifiers"])

    def test_get_cegis_specs(self) -> None:
        specs = self._call("/api/research/millennium/cegis/specs")
        self.assertIn("supported_specs", specs)
        self.assertIn("YANG_MILLS_BPS_BOUND", specs["supported_specs"])
        self.assertIn("BSD_HASSE_BOUND", specs["supported_specs"])

    def test_post_research_cycle(self) -> None:
        payload = {
            "domain": "YANG_MILLS",
            "statement": "Action satisfies BPS lower bound",
            "strategy": "bps_instanton_check",
        }
        res = self._call("/api/research/millennium/cycle", body=payload)
        self.assertEqual(res["domain"], "YANG_MILLS")
        self.assertTrue(res["numerical_passed"])
        self.assertFalse(res["counterexample_found"])

    def test_post_cegis_verification(self) -> None:
        payload = {
            "spec": "YANG_MILLS_BPS_BOUND",
            "max_iterations": 5,
            "initial_guess": 50.0,
        }
        res = self._call("/api/research/millennium/cegis", body=payload)
        self.assertEqual(res["spec_name"], "YANG_MILLS_BPS_BOUND")
        self.assertTrue(res["verified"])
        self.assertIsNotNone(res["certified_parameter"])
        self.assertIsNotNone(res["proof_receipt_hash"])

    def test_post_export_lean(self) -> None:
        payload = {"domain": "YANG_MILLS"}
        res = self._call("/api/research/millennium/export-lean", body=payload)
        self.assertIn("export", res)
        self.assertEqual(res["export"]["domain"], "YANG_MILLS")
        self.assertIn("theorem", res["export"]["lean_code"])
        self.assertIn("soundness_audit", res)

    def test_post_autonomous_prove_campaign(self) -> None:
        payload = {
            "domains": ["YANG_MILLS"],
            "generations": 1,
        }
        res = self._call("/api/research/millennium/prove", body=payload)
        self.assertGreaterEqual(res["theorems_proved"], 1)
        self.assertEqual(res["target_domains"], ["YANG_MILLS"])
        self.assertGreaterEqual(len(res["verified_receipts"]), 1)
        receipt = res["verified_receipts"][0]
        self.assertEqual(receipt["domain"], "YANG_MILLS")
        self.assertTrue(receipt["is_machine_checked"])

    def test_get_sse_stream(self) -> None:
        url = self.base + "/api/research/millennium/stream?domain=YANG_MILLS"
        req = urllib.request.Request(
            url, headers={"X-Saleha-Token": LAUNCH_TOKEN}
        )
        with urllib.request.urlopen(req) as resp:
            content = resp.read().decode("utf-8")
            self.assertIn("event", content)
            self.assertIn("data:", content)
            self.assertIn("verified_theorem", content)
            self.assertIn("complete", content)


if __name__ == "__main__":
    unittest.main()
