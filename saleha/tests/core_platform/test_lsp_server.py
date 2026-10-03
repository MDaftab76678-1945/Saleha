"""Unit tests for Standard JSON-RPC LSP Daemon."""

from __future__ import annotations

import os
import unittest

from saleha.core.platform.lsp_server import SalehaLSPServer


class LSPServerTests(unittest.TestCase):

    def setUp(self):
        self.server = SalehaLSPServer(root_dir=".")

    def test_initialize_request(self):
        req = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"rootUri": "file:///workspace"}
        }
        res = self.server.handle_request(req)
        self.assertIsNotNone(res)
        self.assertEqual(res["id"], 1)
        self.assertTrue(res["result"]["capabilities"]["definitionProvider"])
        self.assertTrue(self.server.is_initialized)

    def test_did_open_generates_diagnostics(self):
        # Valid code
        req = {
            "jsonrpc": "2.0",
            "method": "textDocument/didOpen",
            "params": {
                "textDocument": {
                    "uri": "file:///test.py",
                    "text": "def valid_func():\n    return 42\n"
                }
            }
        }
        res = self.server.handle_request(req)
        assert res is not None
        self.assertEqual(res["method"], "textDocument/publishDiagnostics")
        self.assertEqual(len(res["params"]["diagnostics"]), 0)

        # Invalid syntax code
        req_invalid = {
            "jsonrpc": "2.0",
            "method": "textDocument/didOpen",
            "params": {
                "textDocument": {
                    "uri": "file:///broken.py",
                    "text": "def broken_func( ::::"
                }
            }
        }
        res_invalid = self.server.handle_request(req_invalid)
        assert res_invalid is not None
        self.assertEqual(len(res_invalid["params"]["diagnostics"]), 1)
        self.assertEqual(res_invalid["params"]["diagnostics"][0]["severity"], 1)

    def test_completion_request(self):
        req = {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "textDocument/completion",
            "params": {}
        }
        res = self.server.handle_request(req)
        self.assertIsNotNone(res)
        self.assertIn("items", res["result"])

    def test_definition_and_hover_and_document_symbols(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmpdir:
            server = SalehaLSPServer(root_dir=tmpdir)
            f_code = (
                "def calculate_total(price: float, tax: float) -> float:\n"
                '    """Calculates final price."""\n'
                "    return price + tax\n\n"
                "def process_order():\n"
                "    return calculate_total(100.0, 15.0)\n"
            )
            file_p = os.path.join(tmpdir, "pricing.py")
            with open(file_p, "w", encoding="utf-8") as f:
                f.write(f_code)

            server.engine.index_workspace(force=True)
            uri = f"file:///{file_p.replace(os.sep, '/')}"

            # Open document
            server.handle_request({
                "jsonrpc": "2.0",
                "method": "textDocument/didOpen",
                "params": {"textDocument": {"uri": uri, "text": f_code}}
            })

            # textDocument/definition for calculate_total (called on line 5, index 5)
            def_res = server.handle_request({
                "jsonrpc": "2.0",
                "id": 10,
                "method": "textDocument/definition",
                "params": {
                    "textDocument": {"uri": uri},
                    "position": {"line": 5, "character": 15}
                }
            })
            self.assertIsNotNone(def_res)
            self.assertTrue(len(def_res["result"]) > 0)
            self.assertEqual(def_res["result"][0]["range"]["start"]["line"], 0)

            # textDocument/references for calculate_total (defined on line 0, index 0)
            ref_res = server.handle_request({
                "jsonrpc": "2.0",
                "id": 11,
                "method": "textDocument/references",
                "params": {
                    "textDocument": {"uri": uri},
                    "position": {"line": 0, "character": 5}
                }
            })
            self.assertIsNotNone(ref_res)
            self.assertTrue(len(ref_res["result"]) > 0)
            self.assertEqual(ref_res["result"][0]["range"]["start"]["line"], 5)

            # textDocument/hover
            hover_res = server.handle_request({
                "jsonrpc": "2.0",
                "id": 12,
                "method": "textDocument/hover",
                "params": {
                    "textDocument": {"uri": uri},
                    "position": {"line": 0, "character": 5}
                }
            })
            self.assertIsNotNone(hover_res)
            self.assertIn("calculate_total", hover_res["result"]["contents"]["value"])
            self.assertIn("Calculates final price.", hover_res["result"]["contents"]["value"])

            # textDocument/documentSymbol
            doc_syms = server.handle_request({
                "jsonrpc": "2.0",
                "id": 13,
                "method": "textDocument/documentSymbol",
                "params": {"textDocument": {"uri": uri}}
            })
            self.assertIsNotNone(doc_syms)
            names = [s["name"] for s in doc_syms["result"]]
            self.assertIn("calculate_total", names)
            self.assertIn("process_order", names)

            # workspace/symbol
            ws_syms = server.handle_request({
                "jsonrpc": "2.0",
                "id": 14,
                "method": "workspace/symbol",
                "params": {"query": "calculate"}
            })
            self.assertIsNotNone(ws_syms)
            ws_names = [s["name"] for s in ws_syms["result"]]
            self.assertIn("calculate_total", ws_names)


if __name__ == "__main__":
    unittest.main()


