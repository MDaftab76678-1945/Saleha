"""
Saleha Nexus Mobile Mainframe Bridge.
Provides:
- Local command routing and authorization checks for mobile bridge messages
- ASCII-safe system vitals and intruder alert payload formatting
"""

from __future__ import annotations

import os
import platform
import time
from dataclasses import dataclass
from typing import Any, Dict


@dataclass
class MobileCommandResponse:
    command: str
    reply_text: str
    execution_success: bool
    timestamp: float


class NexusMobileBridge:
    """
    Handles mobile message authorization, local vitals reporting, and alert formatting.
    """

    def __init__(self) -> None:
        self.authorized_chat_ids = {"100293849"}  # Registered mobile devices

    def process_incoming_mobile_message(self, chat_id: str, message: str) -> MobileCommandResponse:
        if chat_id not in self.authorized_chat_ids:
            return MobileCommandResponse(
                command=message,
                reply_text="Unauthorized chat_id: command rejected.",
                execution_success=False,
                timestamp=time.time(),
            )

        cmd = message.strip().lower()
        success = False

        if cmd in ("status", "/status", "vitals"):
            cpu_count = os.cpu_count() or 1
            os_label = f"{platform.system()} {platform.release()}".strip()
            reply = f"CPU cores: {cpu_count} | OS: {os_label} | Bridge: online"
            success = True
        elif cmd in ("benchmark", "/benchmark"):
            reply = "Benchmark not executed: run `saleha benchmark-local` via CLI."
        elif cmd in ("deploy", "/deploy"):
            reply = "Deploy not executed: no live deployment target configured."
        elif "shutdown" in cmd:
            reply = "Shutdown not executed: remote shutdown is disabled."
        else:
            reply = f"Command '{message.strip()}' not routed: no mobile executor attached."

        return MobileCommandResponse(
            command=message,
            reply_text=reply,
            execution_success=success,
            timestamp=time.time(),
        )

    def format_intruder_push_alert(self, intruder_name: str = "Unknown Person") -> Dict[str, Any]:
        return {
            "title": "SECURITY ALERT: Workstation Intruder Detected",
            "body": f"Unauthorized subject ({intruder_name}) spotted at primary desk.",
            "priority": "HIGH",
            "timestamp": time.time(),
        }


nexus_mobile_bridge = NexusMobileBridge()

