"""
Saleha Core: Sandbox Environment Sanitizer.

Prevents ambient secret leakage (API keys, cloud tokens, database credentials)
from reaching untrusted sandboxed code during test or execution runs.
"""

from __future__ import annotations

import os
import re
from typing import Dict, Optional, Set

# Sensitive pattern matching secret variable names
_SECRET_PATTERN = re.compile(
    r"(?:KEY|SECRET|TOKEN|PASSWORD|PASSWD|AUTH|CREDENTIAL|PRIVATE|CERT)",
    re.IGNORECASE
)

# Standard safe system variables needed for Python & subprocess execution
_SAFE_SYSTEM_VARS = {
    "PATH", "SYSTEMROOT", "COMSPEC", "TEMP", "TMP", "USERPROFILE",
    "HOMEDRIVE", "HOMEPATH", "HOME", "LANG", "LC_ALL", "TZ",
    "WINDIR", "PROGRAMFILES", "PROGRAMFILES(X86)", "COMMONPROGRAMFILES",
    "APPDATA", "LOCALAPPDATA", "SYSTEMDRIVE", "NUMBER_OF_PROCESSORS",
    "OS", "PROCESSOR_ARCHITECTURE", "PROCESSOR_IDENTIFIER",
}


def sanitize_environment(
    base_env: Optional[Dict[str, str]] = None,
    allow_vars: Optional[Set[str]] = None,
    extra_env: Optional[Dict[str, str]] = None,
) -> Dict[str, str]:
    """
    Produces a sanitized environment dictionary for sandboxed processes.

    - Strips all API keys, access tokens, passwords, and private credentials.
    - Preserves critical system paths for Python and runtime operation.
    - Forces deterministic UTF-8 encoding and disables stale bytecode.
    """
    source = dict(base_env if base_env is not None else os.environ)
    allowed = set(allow_vars or ())

    clean: Dict[str, str] = {}

    for k, v in source.items():
        k_upper = k.upper()

        # Always keep explicitly allowed variables
        if k in allowed or k_upper in allowed:
            clean[k] = v
            continue

        # Reject secrets
        if _SECRET_PATTERN.search(k_upper):
            continue

        # Reject common cloud credential variables
        if k_upper.startswith(("AWS_", "GCP_", "GOOGLE_", "AZURE_", "GITHUB_TOKEN", "SALEHA_API_")):
            continue

        # Keep safe system variables or standard runtime configuration
        if k_upper in _SAFE_SYSTEM_VARS or k_upper.startswith(("PYTHON", "VIRTUAL_ENV")):
            clean[k] = v

    # Add extra custom environment overrides
    if extra_env:
        clean.update(extra_env)

    # Force secure and deterministic Python defaults
    clean["PYTHONUNBUFFERED"] = "1"
    clean["PYTHONDONTWRITEBYTECODE"] = "1"
    clean["PYTHONIOENCODING"] = "utf-8"

    return clean
