"""
Saleha Web Studio 2.0 & REST API Server (Silicon Valley Master Synthesis Edition).
Zero-dependency local HTTP server providing:
1. Complete REST API endpoints for all Saleha AI engines:
   - Core & Swarm Engine (/api/status, /api/agents, /api/tools, /api/memory, /api/team, /api/workflow/dag, /api/stream/team)
   - Codebase Indexer & Diff (/api/scan, /api/diff/preview, /api/diff/patch, /api/ast/merge)
   - Polyglot Sandbox & Execution (/api/exec, /api/terminal/exec, /api/project/export, /api/workspace/sync)
   - Vision & Senses (/api/vision/generate, /api/vision/diff, /api/vision/liveness, /api/browser/preview)
   - Voice & Audio (/api/voice/dispatch, /api/voice/duplex)
   - Quality & SRE (/api/fuzz/run, /api/rag/query, /api/deploy/generate, /api/sre/analyze, /api/loadtest/run)
   - Database & Secrets (/api/db/query, /api/db/seed, /api/vault/list, /api/vault/set, /api/vault/ticker, /api/vault/whale, /api/vault/trade)
   - Future Engines (/api/wasm/manifest, /api/p2p/fuzz, /api/formal/verify, /api/spatial/generate, /api/pqc/encrypt, /api/native/compile)
   - Hardware & Silicon (/api/hardware/accel, /api/unimax/vcd, /api/unimax/gate, /api/unimax/zeroize)
   - Security & Web3 (/api/sentinel/scan, /api/saleha/insurance/create, /api/saleha/insurance/settle)
   - Mobile & IoT (/api/mobile/message, /api/iot/focus)
   - Collaborative Editing (/api/collab/*)
   - GitHub PR Generator (/api/git/pr/generate)
2. Ultra-Luxury Sovereign Master UI Studio:
   - Dynamic In-Browser React 18 + Tailwind + Babel Standalone Live Sandbox.
   - Multi-File Virtual File System (VFS) with Tab Switcher and File Tree.
   - Live Token-by-Token Streaming Agent Reasoning Timeline.
   - Zero Alert Popups, Complete Glassmorphic Modals & Non-Blocking Toast Engine.
"""

import contextlib
import io
import json
import os
import re
import secrets
import sqlite3
import subprocess
import sys
import time
import urllib.parse
import webbrowser
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List, Optional

from saleha import __version__
from saleha.core.devops.deployer import cloud_deployer
from saleha.core.devops.load_tester import load_tester
from saleha.core.devops.sre_responder import sre_responder
from saleha.core.graph.codebase_indexer import CodebaseIndexer, SmartPatcher
from saleha.core.memory.memory_store import memory_store
from saleha.core.platform.agent_profile_loader import profile_registry
from saleha.core.platform.collab import CollabError, collab_store
from saleha.core.polyglot.polyglot_executor import polyglot_executor
from saleha.core.rag.graph_rag import graph_rag
from saleha.core.research.doom_vault import doom_vault_engine
from saleha.core.research.iot_domotics import iot_domotics_engine
from saleha.core.research.nexus_mobile_bridge import nexus_mobile_bridge
from saleha.core.research.saleha_chain_bridge import ChainUnavailableError, saleha_chain_bridge
from saleha.core.research.saleha_economy import saleha_economy_engine
from saleha.core.research.unimax_bridge import unimax_bridge_engine
from saleha.core.security.api_fuzzer import api_fuzzer
from saleha.core.security.sentinel_rs import sentinel_rs_engine
from saleha.core.security.vault import vault
from saleha.core.skills.tool_calling import global_tool_registry
from saleha.core.swarm.team_orchestrator import TeamOrchestrator
from saleha.core.vision.vision_coder import vision_coder

# Singularity Engines
from saleha.core.vision.vision_liveness import EyeLandmarks, vision_liveness_engine
from saleha.core.voice.full_duplex_voice import full_duplex_voice
from saleha.harness.reporter import reporter as harness_reporter

MAX_BODY_BYTES = 10 * 1024 * 1024  # 10 MB cap
_AUTH_TOKEN: Optional[str] = None


def set_auth_token(token: str) -> None:
    global _AUTH_TOKEN
    _AUTH_TOKEN = token


def _is_allowed_origin(origin: str) -> bool:
    """Only local dev servers and the Tauri desktop webview may use CORS here.

    The API is token-authenticated, so a wildcard Access-Control-Allow-Origin
    would let any visited website probe it. Reflecting only known-local origins
    keeps the web Studio (localhost:3000) and the desktop app working.
    """
    try:
        parsed = urllib.parse.urlparse(origin)
    except Exception:
        return False

    host = (parsed.hostname or "").lower()
    scheme = (parsed.scheme or "").lower()

    if scheme == "tauri" and host == "localhost":
        return True
    return bool(scheme in ("http", "https") and host in ("localhost", "127.0.0.1", "::1", "tauri.localhost"))


def _is_loopback_host(host_header: str) -> bool:
    """True when a Host header names this computer: localhost, 127.0.0.1 or [::1]."""
    host = (host_header or "").strip().lower()
    if host.startswith("["):
        host = host[1:host.find("]")] if "]" in host else host[1:]
    elif host.count(":") == 1:
        host = host.split(":", 1)[0]
    return host in ("localhost", "127.0.0.1", "::1")


def get_auth_token() -> str:
    global _AUTH_TOKEN
    if not _AUTH_TOKEN:
        _AUTH_TOKEN = os.environ.get("SALEHA_STUDIO_TOKEN") or secrets.token_urlsafe(32)
    return _AUTH_TOKEN


HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta http-equiv="refresh" content="1;url=http://localhost:3000/">
  <title>Saleha AI Web Studio — Backend Gateway</title>
  <script>
    window.SALEHA_AUTH_TOKEN = "__INJECTED_AUTH_TOKEN__";
  </script>
  <style>
    body {
      font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
      background: #0b1120;
      color: #f8fafc;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      height: 100vh;
      margin: 0;
    }
    .card {
      background: rgba(30, 41, 59, 0.7);
      border: 1px solid rgba(255, 255, 255, 0.1);
      border-radius: 16px;
      padding: 32px 40px;
      text-align: center;
      max-width: 480px;
      box-shadow: 0 20px 40px rgba(0,0,0,0.5);
    }
    h1 { margin: 0 0 8px; font-size: 24px; color: #38bdf8; }
    p { margin: 0 0 24px; color: #94a3b8; font-size: 14px; line-height: 1.5; }
    .btn {
      display: inline-block;
      background: #0284c7;
      color: #fff;
      padding: 10px 22px;
      border-radius: 8px;
      text-decoration: none;
      font-weight: 500;
      transition: background 0.2s;
    }
    .btn:hover { background: #0369a1; }
    .badge {
      display: inline-block;
      background: rgba(34, 197, 94, 0.15);
      color: #4ade80;
      padding: 4px 12px;
      border-radius: 999px;
      font-size: 12px;
      margin-bottom: 16px;
      font-weight: 600;
    }
    .endpoints {
      margin-top: 24px;
      padding-top: 16px;
      border-top: 1px solid rgba(255, 255, 255, 0.08);
      font-size: 12px;
      color: #64748b;
    }
    .endpoints a { color: #38bdf8; text-decoration: none; margin: 0 6px; }
  </style>
  <script>
    setTimeout(function() {
      window.location.href = "http://localhost:3000/";
    }, 800);
  </script>
</head>
<body>
  <div class="card">
    <div class="badge">&#9679; Backend Engine Active (Port 8000)</div>
    <h1>Saleha AI Engine v__SALEHA_VERSION__</h1>
    <p>This is the headless AI execution & REST API engine.<br>Redirecting to <strong>The Saleha Studio</strong> on port 3000...</p>
    <a href="http://localhost:3000/" class="btn">Open The Saleha Studio</a>
    <div class="endpoints">
      APIs:
      <a href="/api/health">/api/health</a>
      <a href="/api/status">/api/status</a>
      <a href="/api/agents">/api/agents</a>
      <a href="/api/tools">/api/tools</a>
    </div>
  </div>
</body>
</html>
"""

HTML_PAGE = HTML_PAGE.replace("__SALEHA_VERSION__", __version__)


class SalehaAPIHandler(BaseHTTPRequestHandler):

    # HTTP/1.1 so clients may reuse a connection. This is only safe because
    # every bounded response below sends Content-Length; the one unbounded
    # response (the SSE stream) opts out explicitly with Connection: close.
    protocol_version = "HTTP/1.1"

    def _send_json(self, status_code: int, data: Any) -> None:
        # Content-Length is required, not optional: without it a client has no
        # framing for the body and must read until the socket closes, so every
        # response ends in an abort (ConnectionAbortedError on Windows) and no
        # connection can ever be reused.
        body = json.dumps(data, indent=2, ensure_ascii=False).encode('utf-8')
        try:
            self.send_response(status_code)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self._send_cors_headers()
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            # The client hung up before reading the response. That is its
            # right, and it says nothing about whether the request was
            # handled -- so drop the connection quietly instead of raising a
            # stack trace out of the handler thread.
            self.close_connection = True

    def _send_cors_headers(self) -> None:
        # Lets the Next.js web app (different port) and the Tauri desktop webview
        # (different origin scheme) call this API, without ever emitting a wildcard:
        # the API is token-authenticated and a wildcard would let any site probe it.
        origin = self.headers.get('Origin', '')
        if not origin or not _is_allowed_origin(origin):
            return
        self.send_header('Access-Control-Allow-Origin', origin)
        self.send_header('Vary', 'Origin')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type, X-Saleha-Token')

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self._send_cors_headers()
        self.end_headers()

    def _presented_token(self, parsed: Optional[urllib.parse.ParseResult]) -> str:
        provided = self.headers.get('X-Saleha-Token', '') or ''
        if not provided and parsed is not None:
            query = urllib.parse.parse_qs(parsed.query)
            provided = (query.get('token') or [''])[0]
        return provided

    def _current_user(self, parsed: Optional[urllib.parse.ParseResult]) -> Any:
        """Resolves the caller to a user account, or None.

        The shared launch token predates user accounts and still works: it is
        held by whoever started the server, so it is treated as an admin
        credential and also keeps the bootstrap path open when no accounts
        exist yet. A session token from a real account resolves to that account.
        """
        from saleha.core.platform.user_store import User, user_store

        provided = self._presented_token(parsed)
        if not provided:
            return None

        if secrets.compare_digest(provided, get_auth_token()):
            return User(
                id="shared-launch-token",
                username="shared-launch-token",
                role="admin",
                created_at="",
            )
        try:
            return user_store.resolve_session(provided)
        except Exception:
            return None

    def _is_authorized(self, parsed: Optional[urllib.parse.ParseResult]) -> bool:
        return self._current_user(parsed) is not None

    def _is_admin(self, parsed: Optional[urllib.parse.ParseResult]) -> bool:
        user = self._current_user(parsed)
        return bool(user and user.role == "admin")

    def _may_pair(self) -> bool:
        """May this request be handed the launch token, so nobody has to copy it?

        Only a browser page on this computer: the connection is loopback, the
        Origin is a local page (a browser sets it, and a website cannot fake
        it), and the Host is a local name, which a DNS-rebinding page cannot
        produce. That widens the token from "whoever reads the terminal or the
        page at /" to "any page served from localhost" -- the same trust the
        CORS policy above already gives local origins.
        """
        peer = self.client_address[0] if self.client_address else ""
        if peer not in ("127.0.0.1", "::1") and not peer.startswith("::ffff:127."):
            return False
        origin = self.headers.get('Origin', '')
        if not origin or not _is_allowed_origin(origin):
            return False
        return _is_loopback_host(self.headers.get('Host', ''))

    def _reject_unauthorized(self) -> None:
        self._send_json(401, {"error": "Unauthorized: valid X-Saleha-Token header required"})

    def _reject_forbidden(self) -> None:
        self._send_json(403, {"error": "Forbidden: this endpoint requires an admin account"})

    def _handle_auth_post(
        self, path: str, parsed: Optional[urllib.parse.ParseResult], payload: Dict[str, Any]
    ) -> bool:
        """Authenticated /api/auth/* writes. Returns True if the path was handled.

        Login is not here: it has to run before the authorization check, so it
        is handled directly in do_POST.
        """
        from saleha.core.platform.user_store import UserStoreError, user_store

        if path == "/api/auth/logout":
            revoked = user_store.revoke_session(self._presented_token(parsed))
            self._send_json(200, {"revoked": revoked})
            return True

        if path == "/api/auth/profile":
            # Each person edits their own name and email. The shared launch
            # token is not an account, so it has no profile to edit.
            caller = self._current_user(parsed)
            if caller is None:
                self._reject_unauthorized()
                return True
            if caller.id == "shared-launch-token":
                self._send_json(400, {"error": "Sign in to an account to edit a profile."})
                return True
            try:
                user = user_store.update_profile(caller.username, payload.get("display_name"), payload.get("email"))
            except UserStoreError as err:
                self._send_json(400, {"error": str(err)})
                return True
            self._send_json(200, {"user": user.to_dict()})
            return True

        if path == "/api/auth/password":
            # A user may change their own password; an admin may change anyone's.
            caller = self._current_user(parsed)
            target = str(payload.get("username") or (caller.username if caller else ""))
            if caller is None:
                self._reject_unauthorized()
                return True
            if target != caller.username and caller.role != "admin":
                self._reject_forbidden()
                return True
            try:
                user_store.set_password(target, str(payload.get("password", "")))
            except UserStoreError as err:
                self._send_json(400, {"error": str(err)})
                return True
            self._send_json(200, {"status": "password updated", "sessions_revoked": True})
            return True

        # Everything below manages other people's accounts.
        if not self._is_admin(parsed):
            self._reject_forbidden()
            return True

        try:
            if path == "/api/auth/users/create":
                user = user_store.create_user(
                    str(payload.get("username", "")),
                    str(payload.get("password", "")),
                    str(payload.get("role", "user")),
                )
                self._send_json(200, {"user": user.to_dict()})
                return True

            if path == "/api/auth/users/role":
                user = user_store.set_role(
                    str(payload.get("username", "")), str(payload.get("role", "user"))
                )
                self._send_json(200, {"user": user.to_dict()})
                return True

            if path == "/api/auth/users/delete":
                user_store.delete_user(str(payload.get("username", "")))
                self._send_json(200, {"status": "deleted"})
                return True
        except UserStoreError as err:
            self._send_json(400, {"error": str(err)})
            return True

        return False

    def _collab_error(self, err: CollabError) -> None:
        code_map = {"not_found": 404, "conflict": 409, "not_joined": 409, "limit": 429, "too_large": 413}
        self._send_json(code_map.get(err.code, 400), {"error": str(err), "code": err.code})

    def _handle_collab_get(self, path: str, parsed: urllib.parse.ParseResult) -> bool:
        if path == "/api/collab/list":
            self._send_json(200, {"rooms": collab_store.list_rooms()})
            return True
        if path == "/api/collab/poll":
            query = urllib.parse.parse_qs(parsed.query)
            room_id = (query.get("room_id") or [""])[0]
            since = int((query.get("since") or ["0"])[0])
            try:
                self._send_json(200, collab_store.poll(room_id, since))
            except CollabError as err:
                self._collab_error(err)
            return True
        if path == "/api/collab/state":
            query = urllib.parse.parse_qs(parsed.query)
            room_id = (query.get("room_id") or [""])[0]
            try:
                self._send_json(200, collab_store.get_state(room_id))
            except CollabError as err:
                self._collab_error(err)
            return True
        return False

    def _handle_collab_post(self, path: str, payload: dict) -> bool:
        user = payload.get("user", "anonymous")
        try:
            if path == "/api/collab/create":
                room = collab_store.create_room(
                    doc_name=payload.get("doc_name", "untitled"),
                    initial_content=payload.get("content", ""),
                    creator=user,
                )
                self._send_json(200, {"room_id": room.room_id, "doc_name": room.doc_name, "version": room.version})
                return True
            if path == "/api/collab/join":
                room = collab_store.join(payload.get("room_id", ""), user, int(payload.get("cursor_line", 0)))
                self._send_json(200, {"joined": user, "room_id": room.room_id, "current_version": room.version, "content": room.content[:2000]})
                return True
            if path == "/api/collab/update":
                out = collab_store.update_content(
                    payload.get("room_id", ""), user, payload.get("content", ""),
                    int(payload.get("base_version", -1)), int(payload.get("cursor_line", 0))
                )
                self._send_json(200, {"saved": True, **out})
                return True
            if path == "/api/collab/leave":
                left = collab_store.leave(payload.get("room_id", ""), user)
                self._send_json(200, {"left": left})
                return True
        except CollabError as err:
            self._collab_error(err)
            return True
        return False

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path in ('/', '/index.html'):
            token = get_auth_token()
            page_bytes = HTML_PAGE.replace("__INJECTED_AUTH_TOKEN__", token).encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(page_bytes)))
            self.end_headers()
            self.wfile.write(page_bytes)
            return

        if path == "/api/health":
            # `authorized` lets the studio tell "Saleha is not running" from
            # "running, but this token is not accepted" -- it showed
            # "Connected" for both, while every real call was refused.
            self._send_json(200, {"status": "ok", "version": __version__,
                                  "authorized": self._is_authorized(parsed)})
            return

        if path == "/api/studio/pair":
            if self._may_pair():
                self._send_json(200, {"token": get_auth_token()})
            else:
                self._send_json(403, {"error": "Pairing works only for a Saleha studio page open on this computer."})
            return

        if path == "/api/auth/setup":
            # Public: the sign-in screen needs to know whether to offer
            # "create the first account" or "sign up" before anyone has a token.
            from saleha.core.platform.user_store import user_store
            from saleha.server.account_api import setup_state
            self._send_json(200, setup_state(user_store))
            return

        if path.startswith('/api/') and not self._is_authorized(parsed):
            self._reject_unauthorized()
            return

        if path == "/api/settings/providers":
            from saleha.server.account_api import providers_status
            self._send_json(200, {"providers": providers_status(vault)})
            return

        if path == "/api/settings/cloud":
            from saleha.core.platform.model_provider import get_cloud_settings
            self._send_json(200, {"cloud": get_cloud_settings()})
            return

        if path.startswith("/api/mcp/") and path != "/api/mcp/servers":
            from saleha.server import mcp_api
            if mcp_api.handle_get(self, path, parsed):
                return

        if path.startswith("/api/agents/") or path.startswith("/api/tools"):
            from saleha.server import agents_api
            agents_api.tool_store()  # custom tools are in the registry before anything lists it
            if agents_api.handle_get(self, path, parsed):
                return

        if path.startswith("/api/research/millennium/"):
            from saleha.server import millennium_api
            if millennium_api.handle_get(self, path, parsed):
                return

        if self._handle_collab_get(path, parsed):
            return

        if path == "/api/status":
            self._send_json(200, {
                "status": "healthy",
                "version": __version__,
                "agent_profiles_count": len(profile_registry.list_profiles()),
                "tools_count": len(global_tool_registry.get_schemas()),
                "memory_entries_count": len(memory_store.list_all())
            })
            return

        if path == "/api/agents":
            # AgentProfile has no persona/specialties/tools attributes, so the
            # old getattr defaults sent every agent with empty fields.
            from saleha.server.studio_api import agents_payload
            self._send_json(200, {"profiles": agents_payload()})
            return

        if path.startswith("/api/fix/"):
            from saleha.server.studio_api import fix_jobs
            job = fix_jobs.get(path[len("/api/fix/"):])
            if job is None:
                self._send_json(404, {"error": "no such fix run"})
            else:
                self._send_json(200, job)
            return

        if path == "/api/agents/stream":
            # Live agent runs: replay past events, then follow new ones until
            # the run ends. ?id=<job>&after=<last event index seen>.
            from saleha.server.studio_api import agent_jobs
            query = urllib.parse.parse_qs(parsed.query)
            job_id = (query.get("id") or [""])[0]
            try:
                after = int((query.get("after") or ["-1"])[0])
            except ValueError:
                after = -1
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "close")
            self.close_connection = True
            self.end_headers()

            def _send_event(event: Dict[str, Any]) -> bool:
                try:
                    self.wfile.write(f"data: {json.dumps(event)}\n\n".encode("utf-8"))
                    self.wfile.flush()
                    return True
                except (BrokenPipeError, ConnectionResetError):
                    return False

            last = after
            while True:
                events = agent_jobs.wait_events(job_id, last, timeout=20.0)
                if events is None:
                    _send_event({"i": last + 1, "t": 0, "type": "error",
                                 "message": f"no such agent run '{job_id}'"})
                    break
                for event in events:
                    if not _send_event(event):
                        return  # the page went away; the run continues
                    last = int(event.get("i", last))
                snapshot = agent_jobs.get(job_id)
                if snapshot is None or snapshot["status"] not in ("running", "awaiting_approval"):
                    break
            return

        if path == "/api/selfloop/latest":
            # Saleha reviewing Saleha: the newest saved daily review, if any.
            from saleha.core import self_loop
            self._send_json(200, {"review": self_loop.latest_review()})
            return

        if path.startswith("/api/agents/job/"):
            from saleha.server.studio_api import agent_jobs
            job = agent_jobs.get(path[len("/api/agents/job/"):])
            if job is None:
                self._send_json(404, {"error": "no such agent run"})
            else:
                # ?after=N returns only newer events: long runs stay cheap to poll.
                query = urllib.parse.parse_qs(parsed.query)
                try:
                    after = int((query.get("after") or ["-1"])[0])
                except ValueError:
                    after = -1
                if after >= 0:
                    job = dict(job)
                    job["events"] = [e for e in job.get("events", []) if int(e.get("i", -1)) > after]
                self._send_json(200, job)
            return

        if path == "/api/tools":
            self._send_json(200, {"tools": global_tool_registry.get_schemas()})
            return

        if path in ("/api/memory", "/api/memory/project"):
            entries = [
                {
                    "id": e.id,
                    "goal": e.goal,
                    "solution_preview": e.code[:150] + "...",
                    "tags": e.tags,
                    "timestamp": e.timestamp
                }
                for e in memory_store.list_all()
            ]
            self._send_json(200, {
                "total_entries": len(entries),
                "stats": {"total": len(entries), "tags_count": len(set(t for e in entries for t in e.get("tags", [])))},
                "entries": entries
            })
            return

        if path == "/api/harness/leaderboard":
            history = harness_reporter.load_history()
            self._send_json(200, {"leaderboard": history})
            return

        if path == "/api/vault/list":
            secrets_list = [getattr(s, "key", str(s)) for s in vault.list_secrets()]
            self._send_json(200, {"secrets": secrets_list})
            return

        if path == "/api/scheduler/list":
            from dataclasses import asdict as _asdict

            from saleha.core.daemons.task_scheduler import task_scheduler
            self._send_json(200, {"tasks": [_asdict(t) for t in task_scheduler.list_tasks()]})
            return

        if path == "/api/vault/ticker":
            # Fixed mock prices for the paper-trading simulator, not a live
            # feed -- see doom_vault.py's module docstring.
            prices = doom_vault_engine.get_ticker_prices()
            self._send_json(200, {"prices": prices, "is_live_feed": False})
            return

        if path == "/api/unimax/vcd":
            vcd = unimax_bridge_engine.generate_vcd_waveform_trace(clock_cycles=8)
            self._send_json(200, {"vcd_trace": vcd})
            return

        if path == "/api/workflow/dag":
            # Previously a fixed node/edge literal for every request, with
            # hardcoded "completed"/"active"/"pending" statuses that never
            # reflected a real run. swarm_pipeline_engine.SwarmRouter already
            # computes a real, goal-dependent stage sequence
            # (route_goal_to_dag) -- reused here instead of a second,
            # divergent hardcoded pipeline description. No run has actually
            # happened yet at this point, so every stage is honestly reported
            # "not_started" rather than a fabricated "completed"/"active".
            from saleha.core.swarm.swarm_pipeline_engine import swarm_engine

            query = urllib.parse.parse_qs(parsed.query)
            goal = (query.get("goal") or ["Build a Python microservice"])[0]
            role_sequence = swarm_engine.router.route_goal_to_dag(goal)
            nodes = [
                {"id": f"stage_{i}_{role.lower()}", "name": role, "status": "not_started"}
                for i, role in enumerate(role_sequence, start=1)
            ]
            edges = [
                {"from": nodes[i]["id"], "to": nodes[i + 1]["id"]}
                for i in range(len(nodes) - 1)
            ]
            self._send_json(200, {
                "goal": goal,
                "note": "Projected stage sequence for this goal; no run has executed yet. POST /api/v2/swarm/execute for real per-stage status.",
                "nodes": nodes,
                "edges": edges,
            })
            return

        if path.startswith("/api/stream/team"):
            query = urllib.parse.parse_qs(parsed.query)
            goal = query.get("goal", ["Build Service"])[0]
            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream')
            self.send_header('Cache-Control', 'no-cache')
            # This body has no Content-Length, so under HTTP/1.1 the socket
            # must close to frame it. keep-alive here would leave the client
            # waiting for a next response that never comes.
            self.send_header('Connection', 'close')
            self.close_connection = True
            self.end_headers()

            def _sse_event(event: Dict[str, Any]) -> None:
                payload = json.dumps({"stage": event.get("stage", ""), "content": event.get("content", "")})
                self.wfile.write(f"data: {payload}\n\n".encode("utf-8"))
                self.wfile.flush()

            orchestrator = TeamOrchestrator()
            try:
                result = orchestrator.run_team_workflow(goal=goal, on_event=_sse_event)
            except (BrokenPipeError, ConnectionResetError):
                return

            try:
                payload = json.dumps({"stage": "Complete", "success": result.success})
                self.wfile.write(f"data: {payload}\n\n".encode("utf-8"))
                self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                pass
            return

        if path.startswith("/api/stream/octopus"):
            query = urllib.parse.parse_qs(parsed.query)
            goal = query.get("goal", ["Design and implement an autonomous rate limiter"])[0]
            model = query.get("model", ["auto"])[0]
            supremacy = query.get("supremacy", ["false"])[0].lower() in ("true", "1", "yes")

            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream')
            self.send_header('Cache-Control', 'no-cache')
            self.send_header('Connection', 'close')
            self.close_connection = True
            self.end_headers()

            from saleha.core.swarm.octopus_coordinator import ArmBrainOutput, OctopusCoordinator

            def _on_brain(out: ArmBrainOutput) -> None:
                payload = json.dumps({
                    "event": "brain_output",
                    "role": out.brain_role,
                    "name": out.brain_name,
                    "status": out.status,
                    "summary": out.summary,
                    "duration_ms": out.duration_ms,
                })
                try:
                    self.wfile.write(f"data: {payload}\n\n".encode("utf-8"))
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    pass

            coordinator = OctopusCoordinator(model=model, use_supremacy=supremacy)
            try:
                res = coordinator.coordinate(goal=goal, callback=_on_brain)
                final_payload = json.dumps({
                    "event": "complete",
                    "execution_id": res.execution_id,
                    "success": res.success,
                    "adr_title": res.adr_title,
                    "tests_passed": res.tests_passed,
                    "security_clean": res.security_clean,
                    "resilience_score": res.resilience_score,
                    "review_approved": res.review_approved,
                    "total_duration_ms": res.total_duration_ms,
                })
                self.wfile.write(f"data: {final_payload}\n\n".encode("utf-8"))
                self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                pass
            return

        if path == "/api/desktop/status":
            try:
                from saleha.desktop.app import LocalLLMManager
                mgr = LocalLLMManager()
                llm_status = mgr.check_status()
                self._send_json(200, {
                    "version": __version__,
                    "llm_status": {
                        "is_running": llm_status.is_running,
                        "server_url": llm_status.server_url,
                        "active_model": llm_status.active_model,
                        "gpu_available": llm_status.gpu_available,
                        "message": llm_status.message,
                        "models": [
                            {"name": m.name, "size_bytes": m.size_bytes, "family": m.family}
                            for m in llm_status.models
                        ]
                    },
                    "agents_count": len(profile_registry.list_profiles()),
                    "tools_count": len(global_tool_registry.get_schemas()),
                    "memory_entries": len(memory_store.list_all())
                })
            except Exception as ex:
                self._send_json(200, {"version": __version__, "error": str(ex)})
            return

        if path == "/api/hardware/accel":
            # npu_detected/webgpu_supported/throughput are unmeasured (None):
            # see webgpu_accelerator.py's module docstring for why a plain
            # Python process cannot actually determine them.
            from saleha.core.research.webgpu_accelerator import webgpu_accelerator
            rep = webgpu_accelerator.detect_hardware()
            self._send_json(200, {
                "os_name": rep.os_name,
                "machine_arch": rep.machine_arch,
                "npu_detected": rep.npu_detected,
                "npu_type": rep.npu_type,
                "webgpu_supported": rep.webgpu_supported,
                "shader_pipeline": rep.shader_pipeline,
                "estimated_tokens_per_sec": rep.estimated_tokens_per_sec,
                "energy_efficiency_score": rep.energy_efficiency_score,
                "detection_note": rep.detection_note,
            })
            return

        if path == "/api/mcp/servers":
            import shutil as _shutil

            from saleha.core.platform.mcp_hub import mcp_hub
            # Whether the launch command resolves is the one thing checked here;
            # nothing is started, so no server is reported as "connected".
            self._send_json(200, {"servers": [
                {
                    "name": s.name,
                    "description": s.description,
                    "category": s.category,
                    "transport": s.transport,
                    "command": " ".join([s.command, *s.args]),
                    "launch_command_found": _shutil.which(s.command) is not None,
                }
                for s in mcp_hub.list_servers()
            ]})
            return

        if path == "/api/souls":
            from saleha.core.cognitive.soul_engine import soul_engine
            souls = soul_engine.list_souls()
            active_name = soul_engine.get_active_soul_name()
            self._send_json(200, {
                "active_soul": active_name,
                "total_souls": len(souls),
                "souls": [s.to_dict() for s in souls]
            })
            return

        # Admin panel. Each route reads data the system actually recorded during
        # real use; see saleha/server/admin_metrics.py for which telemetry-shaped
        # sources are deliberately excluded and why.
        if path.startswith("/api/admin/"):
            from saleha.server import admin_metrics

            # Operational data is admin-only. Ordinary accounts pass the
            # _is_authorized check above but must not read the audit log.
            if not self._is_admin(parsed):
                self._reject_forbidden()
                return

            query = urllib.parse.parse_qs(parsed.query)
            try:
                limit = int((query.get("limit") or ["20"])[0])
            except ValueError:
                limit = 20
            limit = max(1, min(limit, 200))

            admin_routes = {
                "/api/admin/overview": lambda: admin_metrics.overview(),
                "/api/admin/runs": lambda: admin_metrics.runs(limit),
                "/api/admin/audit": lambda: admin_metrics.audit(limit),
                "/api/admin/history": lambda: admin_metrics.history(limit),
                "/api/admin/models": lambda: admin_metrics.models(),
            }
            handler = admin_routes.get(path)
            if handler is None:
                self._send_json(404, {"error": "Endpoint not found"})
                return
            try:
                self._send_json(200, handler())
            except Exception as exc:
                self._send_json(500, {"error": f"{type(exc).__name__}: {exc}"})
            return

        if path == "/api/auth/me":
            user = self._current_user(parsed)
            if user is None:
                self._reject_unauthorized()
                return
            self._send_json(200, {"user": user.to_dict()})
            return

        if path == "/api/auth/users":
            from saleha.core.platform.user_store import user_store

            if not self._is_admin(parsed):
                self._reject_forbidden()
                return
            self._send_json(200, {
                "users": [u.to_dict() for u in user_store.list_users()],
                "active_sessions": user_store.active_session_count(),
            })
            return

        self._send_json(404, {"error": "Endpoint not found"})

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        content_len = int(self.headers.get('Content-Length', 0))
        if content_len > MAX_BODY_BYTES:
            self.close_connection = True
            self._send_json(413, {"error": "Request body too large"})
            return
        body = self.rfile.read(content_len).decode('utf-8')

        # Saleha Cloud subscription API. Bearer-key auth lives in cloud_api
        # (per-key hashes, quotas) -- deliberately separate from the session
        # token gate that guards /api/* below.
        if path == "/v1/generate":
            from saleha.server.cloud_api import handle_generate
            status, payload = handle_generate(self.headers.get("Authorization", ""), body)
            self._send_json(status, payload)
            return

        if path == "/v1/cloud/keys/issue":
            from saleha.server.cloud_api import handle_key_issue
            status, payload = handle_key_issue(self.headers.get("Authorization", ""), body)
            self._send_json(status, payload)
            return

        # Login must be reachable without credentials, so it is handled before
        # the authorization check below.
        if path == "/api/auth/login":
            from saleha.core.platform.user_store import AuthenticationError, user_store

            try:
                credentials = json.loads(body) if body else {}
            except Exception:
                credentials = {}
            try:
                session = user_store.authenticate(
                    credentials.get("username", ""), credentials.get("password", "")
                )
            except AuthenticationError as err:
                # 401 with a deliberately non-specific message: distinguishing
                # "no such user" from "wrong password" would enumerate accounts.
                self._send_json(401, {"error": str(err)})
                return
            except Exception as err:
                self._send_json(500, {"error": f"{type(err).__name__}: {err}"})
                return
            self._send_json(200, {
                "token": session.token,
                "expires_at": session.expires_at,
                "user": session.user.to_dict(),
            })
            return

        if path == "/api/auth/register":
            # Like login, reachable without credentials: it is how the first
            # account (the admin) is made, and how people sign up when the
            # server owner has opened sign-up.
            from saleha.core.platform.user_store import UserStoreError, user_store
            from saleha.server.account_api import register
            try:
                data = json.loads(body) if body else {}
            except Exception:
                data = {}
            try:
                session = register(user_store, str(data.get("username", "")), str(data.get("password", "")),
                                   str(data.get("display_name", "")), str(data.get("email", "")))
            except PermissionError as err:
                self._send_json(403, {"error": str(err)})
                return
            except UserStoreError as err:
                self._send_json(400, {"error": str(err)})
                return
            self._send_json(200, {"token": session.token, "expires_at": session.expires_at, "user": session.user.to_dict()})
            return

        if not self._is_authorized(parsed):
            self.close_connection = True
            self._reject_unauthorized()
            return

        try:
            payload = json.loads(body) if body else {}
        except Exception:
            payload = {}

        if path.startswith("/api/mcp/"):
            from saleha.server import mcp_api
            if mcp_api.handle_post(self, path, parsed, payload):
                return

        if path.startswith("/api/agents/") or path.startswith("/api/tools/"):
            from saleha.server import agents_api
            agents_api.tool_store()
            if agents_api.handle_post(self, path, parsed, payload):
                return

        if path.startswith("/api/research/millennium/"):
            from saleha.server import millennium_api
            if millennium_api.handle_post(self, path, parsed, payload):
                return

        if path == "/api/settings/providers":
            if not self._is_admin(parsed):
                self._reject_forbidden()
                return
            from saleha.server.account_api import set_provider_key
            try:
                status = set_provider_key(vault, str(payload.get("provider", "")), payload.get("key"))
            except ValueError as err:
                self._send_json(400, {"error": str(err)})
                return
            except OSError as err:
                self._send_json(500, {"error": str(err)})
                return
            self._send_json(200, {"provider": status})
            return

        if path == "/api/settings/cloud":
            # Cloud fallback: when the local model fails, the engine retries
            # with the user's own cloud keys. Admin-only, like the keys.
            from saleha.core.platform.model_provider import save_cloud_settings
            if not self._is_admin(parsed):
                self._reject_forbidden()
                return
            try:
                saved = save_cloud_settings(payload.get("enabled", True),
                                            payload.get("models") or {})
            except (OSError, ValueError, TypeError, AttributeError) as err:
                self._send_json(400, {"error": f"Bad request: {err}"})
                return
            self._send_json(200, {"cloud": saved})
            return

        if path.startswith("/api/auth/") and self._handle_auth_post(path, parsed, payload):
            return

        if self._handle_collab_post(path, payload):
            return

        if path == "/api/agents/run":
            from saleha.server.studio_api import run_agent, run_agent_with_tools
            try:
                if payload.get("use_tools") or payload.get("tools"):
                    # An agent that calls tools (built-in, custom, MCP) while it works.
                    result = run_agent_with_tools(str(payload.get("agent", "")), str(payload.get("task", "")),
                                                  str(payload.get("model") or "auto"),
                                                  [str(t) for t in (payload.get("tools") or [])] or None,
                                                  max_steps=max(1, min(int(payload.get("max_steps") or 6), 12)))
                else:
                    result = run_agent(str(payload.get("agent", "")), str(payload.get("task", "")),
                                       str(payload.get("model") or "auto"))
            except LookupError as err:
                self._send_json(404, {"error": str(err)})
                return
            except ValueError as err:
                self._send_json(400, {"error": str(err)})
                return
            except Exception as err:
                self._send_json(500, {"error": f"{type(err).__name__}: {err}"})
                return
            self._send_json(200, result)
            return

        if path == "/api/agents/start":
            # A live run: tokens, tool steps and approvals arrive on
            # GET /api/agents/stream?id=. Same privilege as /api/agents/run.
            from saleha.server.studio_api import agent_jobs
            try:
                job_id = agent_jobs.start(
                    str(payload.get("agent", "")), str(payload.get("task", "")),
                    str(payload.get("model") or "auto"),
                    [str(t) for t in (payload.get("tools") or [])] or None,
                    None if payload.get("max_steps") is None else int(payload.get("max_steps")),
                    str(payload.get("effort") or "medium"),
                    bool(payload.get("require_approval")),
                    bool(payload.get("goal")),
                    bool(payload.get("computer")),
                    bool(payload.get("plan")))
            except LookupError as err:
                self._send_json(404, {"error": str(err)})
                return
            except (ValueError, TypeError) as err:
                self._send_json(400, {"error": str(err)})
                return
            self._send_json(200, {"job": job_id})
            return

        if path == "/api/agents/cancel":
            from saleha.server.studio_api import agent_jobs
            stopped = agent_jobs.cancel(str(payload.get("job", "")))
            self._send_json(200, {"cancelled": stopped})
            return

        if path == "/api/selfloop/run":
            # Run one self-review now (read-only) and save it.
            from saleha.core import self_loop
            try:
                doc = self_loop.daily_review()
            except Exception as err:
                self._send_json(500, {"error": f"{type(err).__name__}: {err}"})
                return
            self._send_json(200, {"path": doc.pop("path", ""), "review": doc})
            return

        if path == "/api/agents/approve":
            # Answer a run waiting on a tool approval.
            from saleha.server.studio_api import agent_jobs
            try:
                status = agent_jobs.approve(str(payload.get("job", "")),
                                            bool(payload.get("approved")),
                                            bool(payload.get("for_all")))
            except LookupError as err:
                self._send_json(404, {"error": str(err)})
                return
            self._send_json(200, {"status": status})
            return

        if path == "/api/fix":
            from saleha.server.studio_api import fix_jobs
            try:
                job_id = fix_jobs.start(str(payload.get("repo", "")), payload.get("model") or None,
                                        use_model=not bool(payload.get("no_model")),
                                        harden=bool(payload.get("harden")))
            except ValueError as err:
                self._send_json(400, {"error": str(err)})
                return
            self._send_json(202, {"job_id": job_id})
            return

        if path == "/api/scan":
            scan_path = payload.get("path", ".")
            indexer = CodebaseIndexer(root_dir=scan_path)
            indexed = indexer.scan()
            summary = indexer.get_summary()
            self._send_json(200, {"summary": summary, "files_count": len(indexed)})
            return

        if path == "/api/team":
            goal = payload.get("goal", "")
            debate = payload.get("debate", False)
            if not goal:
                self._send_json(400, {"error": "goal is required"})
                return
            orchestrator = TeamOrchestrator()
            result = orchestrator.run_team_workflow(goal=goal, debate=debate)
            # TeamResult has no `plan`; reading one raised AttributeError on
            # every call to this endpoint. The real record of what ran is
            # stages_completed.
            self._send_json(200, {
                "success": result.success,
                "goal": result.goal,
                "stages_completed": result.stages_completed,
                "total_steps": len(result.stages_completed),
                "execution_error": result.execution_error,
            })
            return

        if path == "/api/exec":
            lang = payload.get("language", "python")
            code = payload.get("code", "")
            res = polyglot_executor.execute(code=code, language=lang)
            self._send_json(200, {
                "success": res.success,
                "output": res.output,
                "error": res.error,
                "exit_code": res.exit_code,
                "execution_time_ms": res.execution_time
            })
            return

        if path == "/api/vision/generate":
            framework = payload.get("framework", "react")
            prompt = payload.get("prompt", "A modern login component")
            image_b64 = payload.get("image_base64", "")
            use_llm = payload.get("use_llm", False)
            res = vision_coder.synthesize_ui(layout_spec=prompt, framework=framework, image_source=image_b64 or None, use_llm=use_llm, dry_run=not (image_b64 or use_llm))
            self._send_json(200, {"framework": res.framework, "component_name": res.component_name, "code": res.code, "used_vision": res.used_vision, "model_used": res.model_used, "source": res.source_note})
            return

        if path == "/api/fuzz/run":
            code = payload.get("code", "def handle(v): return v")
            report = api_fuzzer.fuzz_function(code=code, func_name="handle", mutations=4)
            self._send_json(200, {"total_mutations": report.total_mutations, "crashes": report.crashes_found, "vulnerabilities": report.vulnerabilities_found})
            return

        if path == "/api/rag/query":
            q = payload.get("question", "")
            ans = graph_rag.query(question=q)
            self._send_json(200, {"question": ans.question, "answer": ans.answer, "relevant_files": ans.relevant_files})
            return

        if path == "/api/deploy/generate":
            name = payload.get("app_name", "saleha-production-service")
            port = payload.get("port", 8000)
            pkg = cloud_deployer.generate_package(app_name=name, port=port)
            self._send_json(200, {
                "app_name": pkg.app_name,
                "runtime": pkg.runtime,
                "port": pkg.port,
                "dockerfile": pkg.dockerfile,
                "k8s_manifest": getattr(pkg, "k8s_manifest", "apiVersion: apps/v1\nkind: Deployment"),
            })
            return

        if path == "/api/sre/analyze":
            log_text = payload.get("log", "")
            report = sre_responder.analyze_log(log_text)
            self._send_json(200, {
                "error_type": report.error_type,
                "severity": report.severity,
                "rca": report.root_cause_analysis,
                "hotfix": report.hotfix_patch,
                # The hotfix is a generic snippet selected by exception type,
                # not code derived from the specific failing file -- flagged
                # explicitly rather than presented as a tailored fix.
                "hotfix_is_generic_template": report.hotfix_is_generic_template,
            })
            return

        if path == "/api/loadtest/run":
            # Previously this always passed dry_run=True regardless of what
            # was requested, silently returning fixed numbers (0.12s, 2.4ms
            # avg latency, literal constants) dressed up as a live load-test
            # result. It now actually generates the requested HTTP traffic
            # unless dry_run is explicitly requested, with bounds so a
            # request can't accidentally launch an unbounded flood.
            url = payload.get("url", "http://localhost:8000/api/status")
            reqs = max(1, min(int(payload.get("requests", 20)), 500))
            concurrency = max(1, min(int(payload.get("concurrency", 10)), 50))
            dry_run = bool(payload.get("dry_run", False))
            try:
                res = load_tester.run_load_test(
                    url=url, concurrency=concurrency, total_requests=reqs, dry_run=dry_run
                )
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})
                return
            self._send_json(200, {
                "url": res.url,
                "dry_run": dry_run,
                "total_requests": res.total_requests,
                "successful_requests": res.successful_requests,
                "failed_requests": res.failed_requests,
                "duration_sec": res.duration_sec,
                "rps": res.requests_per_sec,
                "avg_latency_ms": res.avg_latency_ms,
                "p50_ms": res.p50_ms,
                "p95_ms": res.p95_ms,
                "p99_ms": res.p99_ms,
            })
            return

        if path == "/api/vault/set":
            key = payload.get("key", "")
            val = payload.get("value", "")
            if not key:
                self._send_json(400, {"error": "key is required"})
                return
            vault.set_secret(key, val)
            self._send_json(200, {"status": "success", "key": key})
            return

        if path == "/api/vault/delete":
            key = payload.get("key", "")
            if not key:
                self._send_json(400, {"error": "key is required"})
                return
            deleted = vault.delete_secret(key)
            self._send_json(200, {"status": "deleted" if deleted else "not_found", "key": key})
            return

        if path == "/api/scheduler/add":
            from dataclasses import asdict as _asdict

            from saleha.core.daemons.task_scheduler import task_scheduler
            cron = str(payload.get("cron_expression", "")).strip()
            goal = str(payload.get("goal", "")).strip()
            if not cron or not goal:
                self._send_json(400, {"error": "cron_expression and goal are required"})
                return
            try:
                task = task_scheduler.register_task(cron, goal, str(payload.get("agent") or "Swarm"))
            except ValueError as err:
                self._send_json(400, {"error": str(err)})
                return
            self._send_json(200, {"task": _asdict(task)})
            return

        if path == "/api/scheduler/cancel":
            from saleha.core.daemons.task_scheduler import task_scheduler
            task_id = str(payload.get("task_id", ""))
            if not task_scheduler.cancel_task(task_id):
                self._send_json(404, {"error": f"No such task: {task_id}"})
                return
            self._send_json(200, {"cancelled": task_id})
            return

        if path == "/api/scheduler/trigger":
            from saleha.core.daemons.task_scheduler import task_scheduler
            task_id = payload.get("task_id", "")
            result = task_scheduler.trigger_task_now(task_id)
            if result is None:
                self._send_json(404, {"error": f"No such task: {task_id}"})
                return
            self._send_json(200, result)
            return

        if path == "/api/sandbox/execute":
            # Real tiered sandbox (docker -> subprocess), distinct from
            # /api/terminal/exec's fixed shell-command allowlist: this runs
            # arbitrary code and reports which isolation tier actually ran it.
            from saleha.core.sandbox.hardened_sandbox import HardenedSandboxEngine

            code = payload.get("code", "")
            language = payload.get("language", "python")
            prefer_docker = bool(payload.get("prefer_docker", True))
            engine = HardenedSandboxEngine(prefer_docker=prefer_docker)
            result = engine.execute_code(code, language=language, timeout=15)
            self._send_json(200, {
                "success": result.success,
                "output": result.output,
                "error": result.error,
                "sandbox_tier": result.sandbox_tier,
            })
            return

        if path == "/api/diff/preview":
            old_code = payload.get("old_code", "")
            new_code = payload.get("new_code", "")
            file_path = payload.get("file_path", "module.py")
            from saleha.core.editing.diff_engine import DiffEngine
            de = DiffEngine()
            diff_res = de.compute_diff(file_path=file_path, old_content=old_code, new_content=new_code)
            self._send_json(200, {
                "file_path": diff_res.file_path, "additions": diff_res.lines_added, "deletions": diff_res.lines_removed,
                "risk_score": diff_res.risk_score, "unified_diff": diff_res.unified_diff, "is_safe": diff_res.is_safe,
            })
            return

        if path == "/api/diff/patch":
            content = payload.get("content", "")
            search = payload.get("search", "")
            replace = payload.get("replace", "")
            if not search:
                self._send_json(400, {"error": "search block is required"})
                return
            ok, patched, err = SmartPatcher.apply_search_replace(content, search, replace)
            self._send_json(200, {"success": ok, "patched": patched if ok else content, "error": err})
            return

        if path == "/api/voice/dispatch":
            # This endpoint only classifies intent by keyword match -- it
            # does not dispatch to any agent or trigger real work. success
            # was previously hardcoded True and action_summary claimed
            # "Auto-healing initiated" regardless of whether anything ran;
            # neither was true for any input. Callers that want the FIX
            # intent actually acted on should route it to /api/team or
            # /api/v2/swarm/execute themselves.
            transcript = payload.get("transcript", "")
            speak = payload.get("speak", False)
            intent = "FIX" if any(w in transcript.lower() for w in ["fix", "error", "bug", "repair"]) else "GENERATE"
            self._send_json(200, {
                "transcript": transcript,
                "intent": intent,
                "dispatched": False,
                "note": "Intent classified only; no agent was dispatched by this endpoint.",
                "speak_audio": speak,
            })
            return

        if path == "/api/browser/preview":
            html = payload.get("html", "")
            self._send_json(200, {
                "status": "ready",
                "viewport_width": 1280,
                "viewport_height": 800,
                "rendered_preview": html,
            })
            return

        if path == "/api/project/export":
            files = payload.get("files", {})
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
                for fname, content in files.items():
                    zf.writestr(fname, content)
            archive = buf.getvalue()
            self.send_response(200)
            self.send_header('Content-Type', 'application/zip')
            self.send_header('Content-Disposition', 'attachment; filename="saleha-project-export.zip"')
            self.send_header('Content-Length', str(len(archive)))
            self.end_headers()
            self.wfile.write(archive)
            return

        if path == "/api/workspace/sync":
            target_dir = payload.get("directory", "./workspace")
            files = payload.get("files", {})
            synced_count = 0
            os.makedirs(target_dir, exist_ok=True)
            for fname, content in files.items():
                safe_fname = os.path.basename(fname)
                fpath = os.path.join(target_dir, safe_fname)
                with open(fpath, "w", encoding="utf-8") as f:
                    f.write(content)
                synced_count += 1
            self._send_json(200, {
                "success": True,
                "synced_files": synced_count,
                "target_directory": os.path.abspath(target_dir),
            })
            return

        if path == "/api/ast/merge":
            # Previously plain string concatenation labelled a "3-Way AST
            # Merge Engine", with ast_valid/conflicts_resolved hardcoded
            # regardless of input. Routed through the real ConflictResolver
            # (saleha/core/git/conflict_resolver.py): parses actual git conflict
            # markers, applies AST-aware merge strategies for same-function
            # edits, and verifies the result actually parses.
            from saleha.core.git.conflict_resolver import conflict_resolver

            ours = payload.get("ours", "")
            theirs = payload.get("theirs", "")
            file_path = payload.get("file_path", "merged.py")
            conflict_text = f"<<<<<<< ours\n{ours}\n=======\n{theirs}\n>>>>>>> theirs\n"
            result = conflict_resolver.resolve_content(conflict_text, file_path=file_path)
            self._send_json(200, {
                "success": result.status == "RESOLVED",
                "status": result.status,
                "merged_code": result.resolved_content,
                "conflicts_resolved": result.conflicts_found,
                "ast_valid": result.is_valid_ast,
                "summary": result.summary,
            })
            return

        if path == "/api/db/query":
            query = payload.get("query", "SELECT 1")
            schema_sql = payload.get("schema_sql", "")
            try:
                conn = sqlite3.connect(":memory:")
                cursor = conn.cursor()
                if schema_sql:
                    cursor.executescript(schema_sql)
                cursor.execute(query)
                cols = [d[0] for d in cursor.description] if cursor.description else ["result"]
                rows = cursor.fetchall() if cursor.description else []
                conn.close()
                self._send_json(200, {
                    "success": True,
                    "columns": cols,
                    "rows": rows,
                    "row_count": len(rows),
                })
            except Exception as e:
                self._send_json(200, {"success": False, "error": str(e), "columns": [], "rows": []})
            return

        if path == "/api/db/seed":
            table = payload.get("table", "subscriptions")
            # Identifiers cannot be parameterized: reject anything that is
            # not a plain table name rather than interpolating it.
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", str(table)):
                self._send_json(200, {
                    "success": False,
                    "inserted_records": 0,
                    "table": table,
                    "error": "invalid table name: plain identifier expected",
                })
                return
            count = min(int(payload.get("count", 5)), 50)
            schema_sql = payload.get("schema_sql", "")
            try:
                conn = sqlite3.connect(":memory:")
                cursor = conn.cursor()
                if schema_sql:
                    cursor.executescript(schema_sql)
                for i in range(1, count + 1):
                    cursor.execute(  # noqa: SEC001 -- table identifier validated above; values are parameterized
                        f"INSERT INTO {table} (user_id, plan, mrr_cents) VALUES (?, ?, ?)",
                        (100 + i, f"Pro_Tier_{i}", 4900 * i)
                    )
                conn.commit()
                conn.close()
                self._send_json(200, {"success": True, "inserted_records": count, "table": table})
            except Exception as e:
                # Previously reported success=True here with "Mock records
                # synthesized" tucked into an optional note field, so a
                # caller checking only `success` saw a false positive for a
                # seed that never happened. Report the real failure instead.
                self._send_json(200, {
                    "success": False,
                    "inserted_records": 0,
                    "table": table,
                    "error": f"{type(e).__name__}: {e}",
                })
            return

        if path == "/api/git/pr/generate":
            # Previously every field below Files Touched was a hardcoded
            # literal -- "0 Memory Leaks", "OWASP Top 10 Security Audit
            # Clean", "10-Department Swarm Consensus Achieved" -- printed
            # unconditionally with no check behind any of them, the same
            # fabrication /autopr shipped before its pass-13 fix. Each line
            # below now runs a real check (ast.parse for syntax,
            # ASTSecurityScanner for the OWASP claim) and renders an
            # unchecked box with the real reason when a check does not pass,
            # instead of a pre-ticked checkbox.
            import ast as _ast

            from saleha.core.verification.security_scanner import ASTSecurityScanner

            files = payload.get("files", {})
            scanner = ASTSecurityScanner()

            syntax_errors: List[str] = []
            all_vulns = []
            for fname, content in files.items():
                if fname.endswith(".py"):
                    try:
                        _ast.parse(content)
                    except SyntaxError as exc:
                        syntax_errors.append(f"{fname}: {exc}")
                all_vulns.extend(scanner.scan_code(content, filename=fname))

            ast_clean = not syntax_errors
            security_clean = not all_vulns
            ast_line = (
                "[x] Static AST Verification Passed"
                if ast_clean
                else f"[ ] Static AST Verification Failed: {'; '.join(syntax_errors)}"
            )
            sec_line = (
                "[x] Security Scan Clean (0 findings)"
                if security_clean
                else f"[ ] Security Scan Found {len(all_vulns)} Issue(s): "
                     f"{', '.join(sorted({v.rule_id for v in all_vulns}))}"
            )

            pr_title = f"feat: update {len(files)} file(s)"
            pr_body = f"""# Pull Request: {pr_title}

## Summary of Changes
- Total Files Modified: {len(files)} files
- Files Touched: {', '.join(files.keys()) or '(none)'}

## Verification
- {ast_line}
- {sec_line}

---
Generated by Saleha AI Studio 2.0. Test suite execution and human review are
still required before merging -- neither ran here."""
            self._send_json(200, {
                "success": ast_clean and security_clean,
                "pr_title": pr_title,
                "pr_markdown": pr_body,
                "ast_clean": ast_clean,
                "security_clean": security_clean,
                "vulnerabilities_found": len(all_vulns),
            })
            return

        if path == "/api/terminal/exec":
            command = payload.get("command", "echo 'Saleha Shell'")
            disallowed_chars = [";", "&&", "||", "|", "&", ">", "<", "`", "$(", "${", "\n", "\r"]
            if any(char in command for char in disallowed_chars):
                self._send_json(200, {
                    "success": False,
                    "output": "Command rejected: shell chaining and redirection operators are restricted for security.",
                })
                return

            try:
                import shlex
                import shutil
                import sys
                parts = shlex.split(command, posix=False)
            except Exception as e:
                self._send_json(200, {"success": False, "output": f"Invalid command syntax: {str(e)}"})
                return

            if not parts:
                self._send_json(200, {"success": False, "output": "Empty command provided."})
                return

            allowed_prefixes = ["echo", "python", "pytest", "git", "saleha", "dir", "ls", "node", "npm"]
            first_word = parts[0].strip("\"'").lower()
            if first_word not in allowed_prefixes:
                self._send_json(200, {
                    "success": False,
                    "output": f"Command '{first_word}' restricted. Safe shell allowed: {', '.join(allowed_prefixes)}",
                })
                return

            # The desktop app runs commands in the folder the user opened; without
            # a cwd they ran wherever the engine process happened to start.
            cwd = str(payload.get("cwd") or "").strip() or None
            if cwd is not None and not os.path.isdir(cwd):
                self._send_json(200, {"success": False, "output": f"Folder not found: {cwd}", "exit_code": None})
                return

            try:
                if sys.platform == "win32" and first_word in ["dir", "echo"]:
                    exec_args = ["cmd.exe", "/c"] + parts
                else:
                    resolved = shutil.which(parts[0])
                    exec_args = [resolved or parts[0]] + parts[1:]

                out = subprocess.check_output(
                    exec_args,
                    stderr=subprocess.STDOUT,
                    timeout=15,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    cwd=cwd,
                )
                self._send_json(200, {"success": True, "output": out.strip(), "exit_code": 0})
            except subprocess.CalledProcessError as e:
                self._send_json(200, {"success": False, "output": e.output.strip(), "exit_code": e.returncode})
            except Exception as e:
                self._send_json(200, {"success": False, "output": str(e)})
            return

        if path == "/api/vision/diff":
            base_html = payload.get("base_html", "")
            curr_html = payload.get("current_html", "")
            from saleha.core.vision.visual_diff import visual_diff_engine
            res = visual_diff_engine.compare_layouts(base_html, curr_html)
            self._send_json(200, {
                "is_match": res.is_match,
                "similarity_score": res.similarity_score,
                "regressions_detected": res.regressions_detected,
                "viewport_width": res.viewport_width,
                "viewport_height": res.viewport_height,
                "delta_details": res.delta_details,
            })
            return

        if path == "/api/wasm/manifest":
            runtime = payload.get("runtime", "pyodide")
            entrypoint = payload.get("entrypoint", "main.py")
            from saleha.core.sandbox.wasm_runner import wasm_engine
            m = wasm_engine.generate_manifest(runtime=runtime, entrypoint=entrypoint)
            self._send_json(200, {
                "runtime": m.runtime,
                "version": m.version,
                "packages": m.packages,
                "entrypoint": m.entrypoint,
                "memory_limit_mb": m.memory_limit_mb,
            })
            return

        if path == "/api/p2p/fuzz":
            # NOTE: this is a single-process batched fuzz run, not
            # distributed peer-to-peer computation -- see
            # saleha/core/p2p_swarm.py docstring.
            code = payload.get("code", "def fn(): pass")
            mutations = int(payload.get("mutations", 100))
            from saleha.core.swarm.p2p_swarm import batched_fuzzing_engine
            res = batched_fuzzing_engine.distribute_mutation_fuzzing(code=code, total_mutations=mutations)
            self._send_json(200, {
                "task_id": res.task_id,
                "total_trials_requested": res.total_trials_requested,
                "total_trials_run": res.total_trials_run,
                "batches_run": res.batches_run,
                "trials_passed": res.trials_passed,
                "trials_failed": res.trials_failed,
                "resilience_pct": res.resilience_pct,
                "duration_ms": res.duration_ms,
                "note": "single-process batched fuzzing, not distributed peer-to-peer",
            })
            return

        if path == "/api/formal/verify":
            func_name = payload.get("function_name", "compute_balance")
            code = payload.get("code", "def compute_balance(x, y): return x / y")
            from saleha.core.verification.formal_smt_verifier import formal_smt_verifier
            from saleha.core.verification.formal_verifier import (
                formal_verifier,
                lean_toolchain_available,
            )

            lean_scaffold = formal_verifier.synthesize_proof_for_function(func_name=func_name, code=code)
            smt_result = formal_smt_verifier.verify_function_contract(code, func_name)
            self._send_json(200, {
                "lean_scaffold": {
                    "is_valid_syntax": lean_scaffold.is_valid_syntax,
                    "theorem_name": lean_scaffold.theorem_name,
                    "lean4_code": lean_scaffold.lean4_code,
                    "lean_verified": lean_scaffold.lean_verified,
                    "lean_toolchain_available": lean_toolchain_available(),
                    "correctness_guarantee": lean_scaffold.correctness_guarantee,
                },
                "smt_division_check": {
                    "z3_available": smt_result.z3_available,
                    "divisions_found": smt_result.divisions_found,
                    "divisions_proven_safe": smt_result.divisions_proven_safe,
                    "divisions_not_analyzed": smt_result.divisions_not_analyzed,
                    "checks": [
                        {"line": c.line_number, "divisor": c.divisor_expr, "status": c.status, "detail": c.detail}
                        for c in smt_result.checks
                    ],
                    "certificate": smt_result.mathematical_certificate,
                },
            })
            return

        if path == "/api/spatial/generate":
            prompt = payload.get("prompt", "3D SaaS Revenue Dashboard")
            from saleha.core.research.spatial_coder import spatial_coder
            res = spatial_coder.synthesize_spatial_ui(prompt=prompt)
            self._send_json(200, {
                "framework": res.framework,
                "scene_name": res.scene_name,
                "code": res.code,
                "spatial_features": res.spatial_features,
                "webxr_ready": res.webxr_ready,
            })
            return

        if path == "/api/pqc/encrypt":
            plaintext = payload.get("plaintext", "Secret Data")
            from saleha.core.security.pqc_guard import sha3_vault_guard
            km = sha3_vault_guard.generate_key_material()
            enc = sha3_vault_guard.encrypt_symmetric(plaintext, km.public_key_b64)
            self._send_json(200, {
                "algorithm": enc.algorithm,
                "ciphertext_b64": enc.ciphertext_b64,
                "key_hash": enc.key_hash,
                "public_key_b64": km.public_key_b64,
                "note": "SHA3/SHAKE-256 symmetric cipher, not post-quantum cryptography",
            })
            return

        if path == "/api/native/compile":
            c_code = payload.get("code", "int main() { return 0; }")
            binary_name = payload.get("binary_name", "saleha_app")
            from saleha.core.polyglot.native_compiler import native_compiler
            res = native_compiler.compile_c_standalone(c_code=c_code, binary_name=binary_name)
            self._send_json(200, {
                "success": res.success,
                "target_triple": res.target_triple,
                "binary_size_bytes": res.binary_size_bytes,
                "compilation_time_ms": res.compilation_time_ms,
                "compiler_used": res.compiler_used,
                "error_message": res.error_message,
            })
            return

        # 8 Grand Singularity Endpoints
        if path == "/api/unimax/gate":
            qubit_id = int(payload.get("qubit_id", 0))
            gate = payload.get("gate", "H")
            unimax_bridge_engine.apply_quantum_gate(qubit_id, gate)
            rep = unimax_bridge_engine.measure_quantum_state(qubit_id)
            self._send_json(200, {
                "qubit_id": qubit_id,
                "num_qubits": rep.num_qubits,
                "active_gates": rep.active_gates_applied,
                "fidelity": rep.fidelity_score,
                "probability_1": rep.measured_probability_1,
            })
            return

        if path == "/api/unimax/zeroize":
            zeroize_res = unimax_bridge_engine.trigger_ouroboros_zeroize()
            self._send_json(200, {
                "status": zeroize_res.status,
                "qubits_zeroized": zeroize_res.qubits_zeroized,
                "zero_state_verified": zeroize_res.zero_state_verified,
                "zeroize_latch_asserted": zeroize_res.zeroize_latch_asserted,
                "landauer_energy_joules": zeroize_res.landauer_energy_joules,
            })
            return

        if path == "/api/sentinel/scan":
            host = payload.get("host", "127.0.0.1")
            res = sentinel_rs_engine.scan_target(host=host, ports=[80, 443, 8000, 11434])
            self._send_json(200, {
                "target_host": res.target_host,
                "open_ports": res.open_ports,
                "vulnerabilities": res.vulnerabilities,
                "scan_duration_ms": res.scan_duration_ms,
                "is_safe": res.is_safe,
            })
            return

        if path == "/api/vault/whale":
            sym = payload.get("symbol", "BTC")
            amt = float(payload.get("amount_usd", 2500000.0))
            whale = doom_vault_engine.detect_whale_movement(sym, amt)
            self._send_json(200, {
                "symbol": whale.symbol,
                "amount_usd": whale.amount_usd,
                "transaction_type": whale.transaction_type,
                "risk_level": whale.risk_level,
            })
            return

        if path == "/api/vault/trade":
            sym = payload.get("symbol", "BTC")
            action = payload.get("action", "BUY")
            qty = float(payload.get("quantity", 0.5))
            order = doom_vault_engine.execute_paper_trade(sym, action, qty)
            self._send_json(200, {
                "order_id": order.order_id,
                "symbol": order.symbol,
                "action": order.action,
                "quantity": order.quantity,
                "status": order.status,
            })
            return

        if path == "/api/saleha/insurance/create":
            client = payload.get("client", "0xClient")
            agent = payload.get("agent", "0xAgent")
            code = payload.get("code", "def fn(): pass")
            stake = float(payload.get("stake", 1000.0))
            # Off-chain bookkeeping (policy id generation, dashboard state) stays
            # authoritative regardless of chain availability.
            pol = saleha_economy_engine.create_insurance_policy(client, agent, code, stake)
            resp = {
                "policy_id": pol.policy_id,
                "staked_saleha": pol.staked_saleha,
                "coverage_amount_saleha": pol.coverage_amount_saleha,
                "status": pol.status,
            }
            # Real on-chain leg: actually call M2MEscrow.createEscrow via web3.py.
            # Never silently pretend this succeeded -- surface a clear error if
            # there's no reachable chain / configured contract instead.
            try:
                tx = saleha_chain_bridge.create_escrow(
                    escrow_id=pol.policy_id,
                    client_address=client,
                    agent_address=agent,
                    code_hash=pol.code_hash,
                    stake_amount=stake,
                )
                resp["chain_status"] = "ON_CHAIN"
                resp["chain_tx_hash"] = tx.tx_hash
                resp["chain_contract_address"] = tx.contract_address
                resp["chain_rpc_url"] = tx.rpc_url
            except ChainUnavailableError as exc:
                resp["chain_status"] = "UNAVAILABLE_MOCK_ONLY"
                resp["chain_error"] = str(exc)
            self._send_json(200, resp)
            return

        if path == "/api/saleha/insurance/settle":
            pol_id = payload.get("policy_id", "")
            pol = saleha_economy_engine.settle_insurance_claim(pol_id)
            is_valid = bool(pol.ast_valid)
            resp = {
                "policy_id": pol.policy_id,
                "status": pol.status,
                "is_settled": pol.is_settled,
                "ast_valid": is_valid,
            }
            try:
                tx = saleha_chain_bridge.settle_escrow(
                    escrow_id=pol.policy_id,
                    is_ast_valid=is_valid,
                    client_address=pol.client_address,
                )
                resp["chain_status"] = "ON_CHAIN"
                resp["chain_tx_hash"] = tx.tx_hash
                resp["chain_function"] = tx.function
            except ChainUnavailableError as exc:
                resp["chain_status"] = "UNAVAILABLE_MOCK_ONLY"
                resp["chain_error"] = str(exc)
            self._send_json(200, resp)
            return

        if path == "/api/vision/liveness":
            open_eye = EyeLandmarks(
                p1=(0, 0), p2=(2, 2), p3=(4, 2), p4=(6, 0), p5=(4, -2), p6=(2, -2)
            )
            res = vision_liveness_engine.process_eye_frame(open_eye, is_admin_face=True)
            self._send_json(200, {
                "is_live_human": res.is_live_human,
                "ear_score": res.ear_score,
                "intruder_detected": res.intruder_detected,
                "status_message": res.status_message,
            })
            return

        if path == "/api/voice/duplex":
            energy = float(payload.get("audio_energy", 0.0))
            interrupted = full_duplex_voice.handle_user_barge_in(energy)
            state = full_duplex_voice.get_state()
            self._send_json(200, {
                "is_speaking": state.is_speaking,
                "is_listening": state.is_listening,
                "barge_in_triggered": interrupted,
            })
            return

        if path == "/api/mobile/message":
            chat_id = payload.get("chat_id", "100293849")
            msg = payload.get("message", "status")
            m_resp = nexus_mobile_bridge.process_incoming_mobile_message(chat_id, msg)
            self._send_json(200, {
                "command": m_resp.command,
                "reply_text": m_resp.reply_text,
                "success": m_resp.execution_success,
            })
            return

        if path == "/api/iot/focus":
            active = bool(payload.get("active", True))
            f_state = iot_domotics_engine.trigger_cyberpunk_focus_mode(active)
            self._send_json(200, {
                "is_deep_focus_active": f_state.is_deep_focus_active,
                "ambient_color_hex": f_state.ambient_color_hex,
                "audio_preset": f_state.audio_preset,
            })
            return

        if path == "/api/v2/swarm/execute":
            from saleha.core.memory.task_history import TaskHistory
            from saleha.core.swarm.swarm_pipeline_engine import swarm_engine
            goal = payload.get("goal", "Build a high-performance Python microservice")
            res = swarm_engine.execute_swarm(goal)
            # The swarm pipeline has its own checkpoint/semantic-memory
            # persistence, but never wrote to history.jsonl, so a run through
            # the web app's main feature was invisible to /api/admin/history
            # and /api/admin/runs -- the operator's most-used action left no
            # trace in the panel built to show real usage.
            # Never let history logging fail the actual request.
            with contextlib.suppress(Exception):
                TaskHistory().log(
                    goal=res.goal,
                    model="swarm_pipeline",
                    success=res.success,
                    attempts=1,
                    code=res.final_code,
                    execution_id=res.execution_id,
                    total_duration_ms=res.total_duration_ms,
                )
            self._send_json(200, {
                "execution_id": res.execution_id,
                "goal": res.goal,
                "success": res.success,
                "adr_title": res.adr_title,
                "security_clean": res.security_clean,
                "tests_passed": res.tests_passed,
                "token_savings_pct": res.token_savings_pct,
                "total_duration_ms": res.total_duration_ms,
                "stages": [
                    {
                        "stage_id": s.stage_id,
                        "agent_role": s.agent_role,
                        "status": s.status,
                        "duration_ms": s.duration_ms,
                        "output_summary": s.output_summary,
                    }
                    for s in res.stages
                ],
                "final_code": res.final_code,
            })
            return

        if path == "/api/v2/swarm/events":
            from saleha.core.swarm.agent_message_bus import message_bus
            hist = message_bus.get_history(limit=50)
            self._send_json(200, {
                "events": [
                    {
                        "event_id": e.event_id,
                        "event_type": e.event_type,
                        "sender_agent": e.sender_agent,
                        "timestamp": e.timestamp,
                    }
                    for e in hist
                ]
            })
            return

        if path == "/api/v2/memory/search":
            from saleha.core.memory.semantic_memory_cache import semantic_memory
            q = payload.get("query", "")
            matches = semantic_memory.search_memory(q, top_k=5)
            self._send_json(200, {
                "query": q,
                "results": [
                    {
                        "memory_id": m.memory_id,
                        "category": m.category,
                        "title": m.title,
                        "content": m.content,
                        "tags": m.tags,
                        "score": round(score, 3),
                    }
                    for m, score in matches
                ]
            })
            return

        if path == "/api/souls/use":
            target = payload.get("soul") or payload.get("name")
            if not target:
                self._send_json(400, {"error": "Soul name is required"})
                return
            from saleha.core.cognitive.soul_engine import soul_engine
            try:
                activated = soul_engine.set_active_soul(target)
                self._send_json(200, {
                    "status": "success",
                    "active_soul": activated.name,
                    "display_name": activated.display_name,
                    "archetype": activated.archetype,
                    "cognitive_params": activated.cognitive_params
                })
            except KeyError as err:
                self._send_json(404, {"error": str(err)})
            except OSError as err:
                self._send_json(500, {"error": f"could not persist active soul: {err}"})
            return

        if path == "/api/octopus/run":
            goal = payload.get("goal", "")
            if not goal:
                self._send_json(400, {"error": "goal is required"})
                return
            model = payload.get("model", "auto")
            supremacy = bool(payload.get("supremacy", False))
            timeout = float(payload.get("timeout", 120.0))

            from saleha.core.swarm.octopus_coordinator import OctopusCoordinator
            coordinator = OctopusCoordinator(model=model, use_supremacy=supremacy, timeout_sec=timeout)
            res = coordinator.coordinate(goal=goal)
            self._send_json(200, {
                "execution_id": res.execution_id,
                "goal": res.goal,
                "success": res.success,
                "adr_title": res.adr_title,
                "security_clean": res.security_clean,
                "tests_passed": res.tests_passed,
                "resilience_score": res.resilience_score,
                "review_approved": res.review_approved,
                "total_duration_ms": res.total_duration_ms,
                "final_code": res.final_code,
                "brain_outputs": {
                    k: {
                        "name": v.brain_name,
                        "status": v.status,
                        "summary": v.summary,
                        "duration_ms": v.duration_ms,
                        "payload": v.payload,
                    }
                    for k, v in res.brain_outputs.items()
                },
            })
            return

        if path == "/api/supremacy/run":
            problem = payload.get("problem", "")
            if not problem:
                self._send_json(400, {"error": "problem is required"})
                return
            test_suite = payload.get("test_suite", "")
            model = payload.get("model", "auto")
            trajectories = int(payload.get("num_trajectories", 4))
            refinements = int(payload.get("max_refinements", 2))

            from saleha.core.loop.local_supremacy import LocalSupremacyEngine
            engine = LocalSupremacyEngine(
                model=model,
                num_trajectories=trajectories,
                max_refinements=refinements,
            )
            res = engine.solve(problem=problem, test_suite=test_suite)
            self._send_json(200, {
                "success": res.passed,
                "winner_code": res.winner_code,
                "winner_strategy": res.winner_strategy,
                "passed": res.passed,
                "single_shot_passed": res.single_shot_passed,
                "amplification_factor": res.amplification_factor,
                "total_candidates": res.total_candidates,
                "total_repairs": res.total_repairs,
                "total_duration_ms": res.total_duration_ms,
                "summary": res.summary,
            })
            return

        if path == "/api/solve/run":
            task_or_issue = payload.get("issue_ref") or payload.get("task") or payload.get("goal") or ""
            if not task_or_issue:
                self._send_json(400, {"error": "issue_ref, task, or goal is required"})
                return
            model = payload.get("model", "auto")
            test_cmd = payload.get("test_command")
            max_steps = int(payload.get("max_steps", 15))
            autonomous = bool(payload.get("autonomous", True))

            from saleha.core.github.issue_resolver import issue_resolver
            res = issue_resolver.resolve_issue(
                issue_ref=task_or_issue,
                model=model,
                autonomous=autonomous,
                max_steps=max_steps,
                test_command=test_cmd,
            )
            self._send_json(200, {
                "success": res.success,
                "issue_number": res.issue.issue_number,
                "issue_title": res.issue.title,
                "branch_name": res.branch_name,
                "tests_passed": res.tests_passed,
                "test_output": res.test_output,
                "summary": res.summary,
                "diff": res.diff_result.unified_diff if res.diff_result else None,
                "caveats": res.caveats,
            })
            return

        if path == "/api/tools/forge":
            tool_name = payload.get("name") or payload.get("tool_name")
            auto_commit = bool(payload.get("auto_commit", False))

            if not tool_name:
                from saleha.core.skills.tool_forge import tool_forge
                forge_res = tool_forge.forge_next_unbuilt_tool(auto_commit=auto_commit)
                self._send_json(200, {
                    "tool_name": forge_res.tool_name,
                    "status": forge_res.status,
                    "detail": forge_res.detail,
                    "tool_path": forge_res.tool_path,
                    "test_path": forge_res.test_path,
                    "quality_score": forge_res.quality_score,
                    "tests_passed": forge_res.tests_passed,
                })
                return

            class_name = payload.get("class_name") or ("".join(part.capitalize() for part in tool_name.split("_")) + "Tool")
            description = payload.get("description", f"Dynamic autonomous tool for {tool_name}")
            parameters = payload.get("parameters") or {"type": "object", "properties": {}}
            domain = payload.get("domain", "general")

            from saleha.core.skills.tool_forge import ToolForge, ToolSpecification
            forge = ToolForge()
            spec = ToolSpecification(
                name=tool_name,
                class_name=class_name,
                description=description,
                parameters=parameters,
                domain=domain,
            )
            forge_res = forge.forge_tool(spec, auto_commit=auto_commit)
            self._send_json(200, {
                "tool_name": forge_res.tool_name,
                "status": forge_res.status,
                "detail": forge_res.detail,
                "tool_path": forge_res.tool_path,
                "test_path": forge_res.test_path,
                "quality_score": forge_res.quality_score,
                "tests_passed": forge_res.tests_passed,
            })
            return

        if path == "/api/workflow/list":
            from saleha.core.workflow.dsl import list_registered_workflows
            wfs = list_registered_workflows()
            self._send_json(200, {
                "status": "success",
                "workflows": [w.to_dict() for w in wfs],
                "total": len(wfs),
            })
            return

        if path == "/api/workflow/execute":
            from saleha.core.workflow.dsl import get_workflow
            from saleha.core.workflow.workflow_engine import WorkflowDAG
            wf_id = payload.get("workflow_id") or payload.get("id") or payload.get("name")
            wf_definition = payload.get("workflow") or payload.get("dag")

            dag = None
            if wf_definition and isinstance(wf_definition, dict):
                try:
                    dag = WorkflowDAG.from_dict(wf_definition)
                except Exception as e:
                    self._send_json(400, {"error": f"Malformed workflow definition: {e}"})
                    return
            elif wf_id:
                dag = get_workflow(wf_id)
                if not dag:
                    self._send_json(404, {"error": f"Workflow '{wf_id}' not found in registry"})
                    return
            else:
                self._send_json(400, {"error": "Must provide workflow_id or workflow DAG definition"})
                return

            try:
                res = dag.execute()
                self._send_json(200, {
                    "success": res.success,
                    "workflow_id": res.workflow_id,
                    "execution_id": res.execution_id,
                    "total_nodes": res.total_nodes,
                    "completed_nodes": res.completed_nodes,
                    "healed_nodes": res.healed_nodes,
                    "failed_nodes": res.failed_nodes,
                    "skipped_nodes": res.skipped_nodes,
                    "total_duration_ms": res.total_duration_ms,
                    "node_results": res.node_results,
                    "logs": res.logs,
                })
            except Exception as e:
                self._send_json(500, {"error": f"Workflow execution error: {str(e)}"})
            return

        if path == "/api/workflow/validate":
            from saleha.core.workflow.workflow_engine import WorkflowDAG
            wf_definition = payload.get("workflow") or payload.get("dag")
            if not wf_definition or not isinstance(wf_definition, dict):
                self._send_json(400, {"error": "workflow DAG definition required"})
                return
            try:
                dag = WorkflowDAG.from_dict(wf_definition)
                batches = dag.get_topological_batches()
                self._send_json(200, {
                    "valid": True,
                    "total_nodes": len(dag.nodes),
                    "total_stages": len(batches),
                    "stages": [[n.id for n in b] for b in batches],
                })
            except Exception as e:
                self._send_json(200, {
                    "valid": False,
                    "error": str(e),
                })
            return

        if path == "/api/pc/list":
            from saleha.core.sandbox.agent_pc import list_active_agent_pcs
            pcs = list_active_agent_pcs()
            self._send_json(200, {
                "status": "success",
                "agent_pcs": pcs,
                "total": len(pcs),
            })
            return

        if path == "/api/pc/inspect":
            from saleha.core.sandbox.agent_pc import get_agent_pc
            role = payload.get("agent_role") or payload.get("role") or "coder"
            pc = get_agent_pc(role)
            summary = pc.get_pc_summary()
            self._send_json(200, {
                "status": "success",
                "summary": summary,
            })
            return

        if path == "/api/pc/replay":
            from saleha.core.sandbox.agent_pc import get_agent_pc
            role = payload.get("agent_role") or payload.get("role") or "coder"
            limit = int(payload.get("limit", 50))
            pc = get_agent_pc(role)
            trace = pc.blackbox.replay(limit=limit)
            self._send_json(200, {
                "status": "success",
                "agent_role": role,
                "events_count": len(trace),
                "timeline": trace,
            })
            return

        if path == "/api/pc/execute":
            from saleha.core.sandbox.agent_pc import get_agent_pc
            role = payload.get("agent_role") or payload.get("role") or "coder"
            code = payload.get("code", "")
            filename = payload.get("filename", "task.py")
            verify_ast = bool(payload.get("verify_ast", True))
            pc = get_agent_pc(role)
            res = pc.execute_code(code=code, filename=filename, verify_ast=verify_ast)
            self._send_json(200, {
                "status": "success" if res.passed else "failed",
                "passed": res.passed,
                "output": res.output,
                "error": res.error,
                "exit_code": res.exit_code,
                "execution_time_ms": res.execution_time_ms,
                "memory_limit_hit": res.memory_limit_hit,
                "timed_out": res.timed_out,
            })
            return

        if path == "/api/pc/clean":
            from saleha.core.sandbox.agent_pc import get_agent_pc
            role = payload.get("agent_role") or payload.get("role") or "coder"
            all_data = bool(payload.get("all_data", False))
            pc = get_agent_pc(role)
            deleted = pc.workspace.clear_workspace(preserve_metadata=not all_data)
            self._send_json(200, {
                "status": "success",
                "agent_role": role,
                "deleted_files_count": deleted,
            })
            return

        self._send_json(404, {"error": "Endpoint not found"})

    def log_message(self, format: str, *args: Any) -> None:
        pass


def tick_once(last_review_date: str = "") -> str:
    """One background round: due scheduled tasks, plus one self-review a day.

    Never raises: a ticker that crashes the server is worse than a skipped
    round. Returns the (possibly new) last-review date for the next round.
    """
    try:
        from saleha.core.daemons.task_scheduler import task_scheduler
        task_scheduler.run_due_tasks()
    except Exception:
        pass
    today = time.strftime("%Y-%m-%d")
    if today != last_review_date:
        try:
            from saleha.core import self_loop
            self_loop.daily_review()
            return today
        except Exception:
            pass
    return last_review_date


def start_background_ticker(interval_seconds: float = 60.0) -> None:
    """Run tick_once() forever in a daemon thread. Scheduled tasks never ran
    on their own before this: 284 sat PENDING because nothing called
    run_due_tasks(). The same tick saves one self-review a day."""
    import threading

    def _loop() -> None:
        last_review = ""
        while True:
            try:
                time.sleep(interval_seconds)
            except Exception:
                return
            last_review = tick_once(last_review)

    thread = threading.Thread(target=_loop, name="saleha-ticker", daemon=True)
    thread.start()


def run_web_studio(host: str = "127.0.0.1", port: int = 8000, open_browser: bool = True) -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfig = getattr(stream, "reconfigure", None)
        if callable(reconfig):
            with contextlib.suppress(Exception):
                reconfig(encoding="utf-8", errors="replace")

    token = get_auth_token()
    # Cloud keys saved in Settings live in the vault; the model gateway reads
    # the environment, so put them there before the first request.
    try:
        from saleha.server.account_api import load_provider_keys_into_env
        load_provider_keys_into_env(vault)
    except Exception as exc:  # a broken vault must not stop the server
        print(f"  (could not load saved provider keys: {exc})")
    try:
        from saleha.server.agents_api import tool_store
        tool_store()  # put tools people added into the registry
    except Exception as exc:
        print(f"  (could not load custom tools: {exc})")
    start_background_ticker()
    server_address = (host, port)
    httpd = ThreadingHTTPServer(server_address, SalehaAPIHandler)
    url = f"http://{host}:{port}"
    print("=" * 62)
    print("  * Saleha AI Web Studio 2.0 (Silicon Valley Master Edition)")
    print(f"  URL   : {url}")
    print(f"  Token : {token}")
    print("=" * 62)
    if open_browser:
        webbrowser.open(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    host = os.environ.get("SALEHA_HOST", "127.0.0.1")
    port = int(os.environ.get("SALEHA_PORT", 8000))
    run_web_studio(host=host, port=port, open_browser=False)

