"""`saleha clone` pipeline: evidence -> feature spec -> gap diff -> build.

Four stages, each returning ``done``, ``failed``, ``unavailable`` or
``skipped`` with a real reason. No stage ever substitutes a plausible
default for a step that did not run:

- evidence: REA (the ``rea`` MCP server) analyzes a local artifact. A
  loose JavaScript file is copied unchanged into a temp extracted-app
  directory first (REA accepts directories/asar only; original sha256 is
  recorded, the copy is deleted afterwards), and a response over REA's
  stdio budget falls back to the same-session retained-evidence summary.
  If the server is not running and will not start, the stage is
  ``unavailable``.
- spec: a local model turns the evidence into a JSON feature list. If no
  model answers or the answer is not a parseable, non-empty feature list,
  the stage ``failed`` -- a fabricated inventory is refused.
- diff: Saleha's registered CLI commands are token-matched against the
  features (an explicit name heuristic, labelled as such). Pure Python, no
  model. Gaps are features with no match.
- build: only when requested; the real AgentLoop writes code and runs the
  repository's own test command.

``run_clone`` returns a JSON-serialisable report; ``success`` is true only
when evidence, spec and diff all finished ``done`` (and build ``done`` or
legitimately skipped) -- never when any stage failed or was unavailable.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from saleha.core.platform.mcp_runtime import MCPError, mcp_manager, result_text
from saleha.core.platform.model_provider import default_provider

REA_SERVER = "rea"
EVIDENCE_CHAR_BUDGET = 14000
FEATURE_DESCRIPTION_LIMIT = 300

_JS_SUFFIXES = {".js", ".mjs", ".cjs"}
_PE_SUFFIXES = {".exe", ".dll"}
_ELF_SUFFIXES = {".so"}

_JS_ANALYZER = "analyze_javascript_application"
_JS_ANALYZER_ARGS = {"detail": "summary", "max_semantic_nodes": 2000}

SUPPORTED_KINDS = (
    "a JavaScript file/bundle or Electron app dir (package.json), "
    "a Windows PE image (.exe/.dll), "
    "an Android APK, a WebAssembly module (.wasm), "
    "a SQLite database (.sqlite/.db)"
)

SPEC_PROMPT = """You are given raw evidence extracted by REA (Reverse Engineer
Anything) from a software product. Turn it into a feature inventory.

Return ONLY JSON, no prose:
{{"features": [{{"name": "...", "area": "...", "description": "..."}}]}}

Rules: every feature must come from the evidence below -- do not invent,
generalise or add features you recognise from similar products. Names are
short kebab-or-space-case labels of user-visible capabilities. If the
evidence shows no features, return {{"features": []}}.

Evidence:
{evidence}
"""

_STOP_WORDS = frozenset(
    [
        "the", "a", "an", "and", "or", "for", "with", "of", "to", "in", "on",
        "by", "from", "your", "its", "it", "is", "be", "that", "this", "all",
        "any", "each", "when", "how", "what", "which", "are", "was", "were",
        "has", "have", "can", "will", "would", "should", "into", "as", "at",
        "not", "no",
    ]
)


def _stage(name: str, status: str, detail: str, **data: Any) -> Dict[str, Any]:
    return {"name": name, "status": status, "detail": detail, "data": data}


def _analyzer_target(
    target: Path,
) -> Tuple[Optional[Tuple[str, Dict[str, Any]]], Optional[Path]]:
    """(tool, args) for the target, plus a temp dir to clean up if repackaged.

    REA's JavaScript application analyzer accepts only a directory or an
    .asar file, so a loose .js file is copied byte-for-byte into a temporary
    extracted-app directory (original sha256 recorded) -- never modified.
    """
    if target.is_dir():
        if (target / "package.json").is_file():
            return (_JS_ANALYZER, {"input_path": str(target.resolve())}), None
        return (None, None), None
    suffix = target.suffix.lower()
    if target.name.endswith(".asar"):
        return (_JS_ANALYZER, {"input_path": str(target.resolve())}), None
    if suffix in _JS_SUFFIXES:
        repack = Path(tempfile.mkdtemp(prefix="saleha_clone_"))
        shutil.copyfile(target, repack / target.name)
        (repack / "package.json").write_text(
            json.dumps({"name": "saleha-clone-target", "version": "0.0.0", "main": target.name}),
            encoding="utf-8",
        )
        return (_JS_ANALYZER, {"input_path": str(repack)}), repack
    if suffix in _PE_SUFFIXES:
        return ("inspect_pe_resources", {"path": str(target.resolve())}), None
    if suffix == ".apk":
        return ("inspect_android_package", {"path": str(target.resolve())}), None
    if suffix == ".wasm":
        return ("inspect_wasm_artifact", {"path": str(target.resolve())}), None
    if suffix in {".sqlite", ".db"}:
        return ("inspect_sqlite_database", {"path": str(target.resolve())}), None
    if suffix in _ELF_SUFFIXES:
        return ("inspect_binary_layout", {"path": str(target.resolve())}), None
    return None, None


def _evidence_bundle_fallback() -> Optional[str]:
    """Same-session retained-evidence summary after an overflow error, or None."""
    try:
        result = mcp_manager.call(REA_SERVER, "get_evidence_bundle", {"detail": "summary"})
    except MCPError:
        return None
    if result.get("isError"):
        return None
    text = result_text(result)
    if not text.strip():
        return None
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return None
    node = payload.get("result") if isinstance(payload.get("result"), dict) else payload
    try:
        retained = int(node.get("total_retained_records") or 0)
    except (TypeError, ValueError):
        return None
    return text if retained >= 1 else None


def _stage_evidence(target: str) -> Tuple[Dict[str, Any], Optional[str]]:
    path = Path(target)
    if not path.exists():
        return _stage("evidence", "failed", f"target not found: {path.resolve()}"), None
    try:
        session = mcp_manager.session(REA_SERVER)
    except MCPError:
        try:
            session = mcp_manager.start(REA_SERVER)
        except MCPError as exc:
            return (
                _stage(
                    "evidence",
                    "unavailable",
                    f"REA server '{REA_SERVER}' not running and start failed: {exc}",
                ),
                None,
            )
    repack: Optional[Path] = None
    try:
        picked, repack = _analyzer_target(path)
    except OSError as exc:
        if repack is not None:
            shutil.rmtree(repack, ignore_errors=True)
        return _stage("evidence", "failed", f"copying target for analysis failed: {exc}"), None
    try:
        if picked is None:
            return (
                _stage(
                    "evidence",
                    "unavailable",
                    f"no REA analyzer for '{path.name}'; supported: {SUPPORTED_KINDS}",
                ),
                None,
            )
        tool, args = picked
        if tool == _JS_ANALYZER:
            args = {**args, **_JS_ANALYZER_ARGS}
        try:
            tool_names = {t.get("name") for t in session.list_tools()}
        except Exception as exc:
            return _stage("evidence", "failed", f"listing REA tools failed: {exc}"), None
        if tool not in tool_names:
            return (
                _stage(
                    "evidence",
                    "unavailable",
                    f"REA does not offer '{tool}' (server has {len(tool_names)} tools)",
                ),
                None,
            )
        try:
            result = mcp_manager.call(REA_SERVER, tool, args)
        except MCPError as exc:
            return _stage("evidence", "failed", f"{tool} call failed: {exc}"), None
        if result.get("isError"):
            raw = result_text(result)
            if "resource_constraint" in raw:
                fallback = _evidence_bundle_fallback()
                if fallback:
                    return (
                        _stage(
                            "evidence",
                            "done",
                            f"{tool} response exceeded REA's MCP budget; used the "
                            "same-session retained-evidence summary instead",
                            tool=tool,
                            arguments=args,
                            evidence_chars=len(fallback),
                            evidence_excerpt=fallback[:EVIDENCE_CHAR_BUDGET],
                            fallback="get_evidence_bundle",
                        ),
                        fallback,
                    )
            return (
                _stage("evidence", "failed", f"{tool} reported an error: {raw[:400]}"),
                None,
            )
        text = result_text(result)
        if not text.strip():
            return _stage("evidence", "failed", f"{tool} returned empty evidence"), None
        if repack is not None:
            detail = (
                f"{tool} returned {len(text)} chars of evidence "
                "(single file copied unchanged into a temp extracted-app dir)"
            )
            extra: Dict[str, Any] = {
                "repackaged": True,
                "original_path": str(path),
                "original_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
        else:
            detail = f"{tool} returned {len(text)} chars of evidence"
            extra = {"repackaged": False}
        return (
            _stage(
                "evidence",
                "done",
                detail,
                tool=tool,
                arguments=args,
                evidence_chars=len(text),
                evidence_excerpt=text[:EVIDENCE_CHAR_BUDGET],
                **extra,
            ),
            text,
        )
    finally:
        if repack is not None:
            shutil.rmtree(repack, ignore_errors=True)


def _pick_model() -> Optional[str]:
    from saleha.core.platform.smart_router import get_installed_ollama_models

    installed = get_installed_ollama_models()
    # qwen3.5:4b with thinking off beats qwen3:8b non-thinking on every
    # published benchmark checked (GPQA-Diamond 76.2 vs 39.3,
    # LiveCodeBench v6 55.8 vs 22.8) and is the local suite's full-score
    # model (EVALS.md); its default think phase must stay off or every
    # call times out (EVALS.md, 12/12). qwen2.5-coder:3b is the fallback:
    # fastest here and the hard-suite leader (17/24 vs the 4B's 14/24).
    for preferred in ("qwen3.5:4b", "qwen2.5-coder:3b"):
        if preferred in installed:
            return preferred
    return sorted(installed)[0] if installed else None


def _parse_features(content: str) -> Optional[List[Dict[str, str]]]:
    """Model output -> feature list, or None if it is not a JSON list.

    A parsed-but-empty list comes back as ``[]`` and is handled separately
    by the caller: "no features found" and "the model did not answer in
    shape" are different failures and must not be reported as one.
    """
    text = content.strip()
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fenced:
        text = fenced.group(1).strip()
    candidates = [text]
    if text[:1] not in ("{", "["):
        start = min([i for i in (text.find("{"), text.find("[")) if i >= 0], default=-1)
        if start >= 0:
            end = max(text.rfind("}"), text.rfind("]"))
            if end > start:
                candidates.append(text[start : end + 1])
    data: Any = None
    for candidate in candidates:
        try:
            data = json.loads(candidate)
            break
        except json.JSONDecodeError:
            continue
    if data is None:
        return None
    if isinstance(data, dict):
        data = data.get("features")
    if not isinstance(data, list):
        return None
    features: List[Dict[str, str]] = []
    for item in data:
        if isinstance(item, str) and item.strip():
            features.append({"name": item.strip(), "area": "", "description": ""})
        elif isinstance(item, dict) and str(item.get("name") or "").strip():
            features.append(
                {
                    "name": str(item["name"]).strip(),
                    "area": str(item.get("area") or ""),
                    "description": str(item.get("description") or "")[:FEATURE_DESCRIPTION_LIMIT],
                }
            )
    return features


def _stage_spec(evidence: Optional[str], model: Optional[str]) -> Tuple[Dict[str, Any], Optional[List[Dict[str, str]]]]:
    if evidence is None:
        return _stage("spec", "skipped", "evidence stage did not finish"), None
    if not default_provider.is_available():
        return (
            _stage("spec", "failed", f"no model provider: {default_provider.unavailable_reason()}"),
            None,
        )
    chosen = model or _pick_model()
    if not chosen:
        return (
            _stage("spec", "failed", "no local model installed (ollama list is empty or unreachable)"),
            None,
        )
    # disable_reasoning sends Ollama think:false. A reasoning model
    # (qwen3.5:4b) left thinking answers nothing inside the budget
    # (EVALS.md: 12/12 timeouts); turning it off is the measured fix
    # (OllamaProvider.generate: 140.4s -> 9.0s, same correct answer).
    # Harmless for models that do not think; other providers ignore it.
    response = default_provider.generate(
        chosen,
        SPEC_PROMPT.format(evidence=evidence[:EVIDENCE_CHAR_BUDGET]),
        disable_reasoning=True,
    )
    if not response.success:
        return (
            _stage("spec", "failed", f"model call failed: {response.error_message[:300]}"),
            None,
        )
    features = _parse_features(response.content)
    if features is None:
        return (
            _stage(
                "spec",
                "failed",
                "model did not return a JSON feature list; refusing to invent one",
                model_used=response.model_used or chosen,
                raw_excerpt=response.content[:400],
            ),
            None,
        )
    if not features:
        return (
            _stage(
                "spec",
                "failed",
                "model returned an empty feature list; nothing to diff",
                model_used=response.model_used or chosen,
            ),
            [],
        )
    return (
        _stage(
            "spec",
            "done",
            f"{len(features)} feature(s) from model {response.model_used or chosen}",
            model_used=response.model_used or chosen,
            feature_count=len(features),
        ),
        features,
    )


def _tokens(text: str) -> set:
    return {
        word
        for word in re.findall(r"[a-z0-9]+", text.lower())
        if len(word) >= 3 and word not in _STOP_WORDS
    }


def _stem(word: str) -> str:
    """Plural-only stem: 'agents' -> 'agent', 'status' stays 'status'."""
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def _stage_diff(features: Optional[List[Dict[str, str]]]) -> Tuple[Dict[str, Any], Optional[List[Dict[str, str]]]]:
    if features is None:
        return _stage("diff", "skipped", "spec stage did not finish"), None
    from saleha.cli.commands import cli

    inventory = []
    for command in cli.commands.values():
        if getattr(command, "hidden", False):
            continue
        help_first = ((command.help or "").strip().splitlines() or [""])[0]
        inventory.append({"name": command.name or "", "help": help_first})
    name_token_sets = [
        (entry["name"], tokens)
        for entry, tokens in ((entry, _tokens(entry["name"])) for entry in inventory)
        if tokens
    ]
    stemmed_union = set()
    for _, tokens in name_token_sets:
        stemmed_union |= {_stem(token) for token in tokens}
    gaps: List[Dict[str, str]] = []
    matched = 0
    for feature in features:
        feature_tokens = _tokens(feature["name"])
        hit = False
        if feature_tokens:
            stemmed_hits = sum(1 for token in feature_tokens if _stem(token) in stemmed_union)
            hit = (stemmed_hits / len(feature_tokens)) >= 0.5
            if not hit:
                hit = any(
                    len(name) >= 5 and tokens <= feature_tokens
                    for name, tokens in name_token_sets
                )
        if hit:
            matched += 1
        else:
            gaps.append(feature)
    return (
        _stage(
            "diff",
            "done",
            f"{len(features)} feature(s) vs {len(inventory)} Saleha commands; "
            f"{matched} matched, {len(gaps)} gap(s) (name heuristic: "
            "half the feature's words or a whole command name)",
            saleha_commands=len(inventory),
            matched=matched,
            heuristic="stemmed word overlap >= 0.5 or full command name present",
        ),
        gaps,
    )


def _build_goal(gaps: List[Dict[str, str]]) -> str:
    lines = [
        "Implement the missing product features listed below in this repository,",
        "one at a time. For each: locate the right place, write the code, then",
        "run the repository's real test command. Never claim a feature works",
        "without that test run; if tests cannot run, say so.",
        "",
        "Missing features:",
    ]
    for gap in gaps:
        description = gap.get("description") or ""
        lines.append(f"- {gap['name']}" + (f": {description}" if description else ""))
    return "\n".join(lines)


def _stage_build(
    gaps: Optional[List[Dict[str, str]]], root_dir: str, model: Optional[str]
) -> Dict[str, Any]:
    if gaps is None:
        return _stage("build", "skipped", "diff stage did not finish")
    if not gaps:
        return _stage("build", "skipped", "no gaps to build")
    from saleha.agents.base_agent import BaseAgent
    from saleha.core.loop.agentic_loop import AgentLoop

    loop = AgentLoop(
        agent=BaseAgent(role="Product", model=model or "auto"),
        root_dir=root_dir,
        max_steps=12,
        allow_write=True,
        timeout_sec=900.0,
    )
    result = loop.run(_build_goal(gaps))
    status = "done" if result.success else "failed"
    detail = (
        f"agent loop success={result.success}, verification={result.verification or 'none'}, "
        f"steps={len(result.steps)}"
    )
    return _stage(
        "build",
        status,
        detail,
        success=result.success,
        verification=result.verification,
        error=result.error,
        final_message=(result.final_message or "")[:500],
    )


def run_clone(
    target: str,
    model: Optional[str] = None,
    build: bool = False,
    root_dir: str = ".",
) -> Dict[str, Any]:
    """Run the full clone pipeline and return a JSON-serialisable report."""
    stages: List[Dict[str, Any]] = []
    evidence_stage, evidence = _stage_evidence(target)
    stages.append(evidence_stage)

    spec_stage, features = _stage_spec(evidence, model)
    stages.append(spec_stage)

    diff_stage, gaps = _stage_diff(features)
    stages.append(diff_stage)

    if build:
        build_stage = _stage_build(gaps, root_dir, model)
    else:
        build_stage = _stage("build", "skipped", "not requested (pass --build)")
    stages.append(build_stage)

    success = (
        evidence_stage["status"] == "done"
        and spec_stage["status"] == "done"
        and diff_stage["status"] == "done"
        and build_stage["status"] in ("done", "skipped")
    )
    return {
        "target": str(target),
        "success": success,
        "stages": stages,
        "features": features,
        "gaps": gaps,
    }