"""
Saleha Standalone Binary Packager (PyInstaller / Nuitka Engine)

Freezes the complete Saleha multi-agent AI framework into a single, zero-dependency
standalone binary (saleha.exe / saleha) so users can run it without Python or pip.
"""

import argparse
import contextlib
import os
import shutil
import subprocess
import sys

if sys.stdout.encoding is not None and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")


HEAVY_ML_EXCLUDES = (
    "torch",
    "torchvision",
    "torchaudio",
    "tensorflow",
    "keras",
    "onnxruntime",
    "scipy",
    "sklearn",
    "matplotlib",
    "cv2",
    "pandas",
    "transformers",
    "sentence_transformers",
    "sympy",
    "jupyter",
    "notebook",
    "IPython",
    "win32com",
    "pythoncom",
    "pywintypes",
    "playwright",
    "selenium",
    "chromadb",
    "accelerate",
    "peft",
    "trl",
    "datasets",
    "bitsandbytes",
)


def build_binary(clean: bool = False, use_nuitka: bool = False, include_ml: bool = False):
    print("=" * 60)
    print("📦 Saleha Standalone Binary Packager")
    print("=" * 60)

    root_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    dist_dir = os.path.join(root_dir, "dist")
    build_dir = os.path.join(root_dir, "build")
    # saleha/__main__.py imports the `cli` group and runs it. Freezing
    # saleha/cli/commands/__init__.py directly ran that file as __main__ with
    # a `cli` of its own, so every command registered elsewhere -- `serve`
    # among them -- was missing from the binary.
    entrypoint = os.path.join(root_dir, "saleha", "__main__.py")
    if not os.path.isfile(entrypoint):
        raise SystemExit(f"CLI entrypoint not found: {entrypoint}")

    if clean:
        print("🧹 Cleaning previous build artifacts...")
        shutil.rmtree(dist_dir, ignore_errors=True)
        shutil.rmtree(build_dir, ignore_errors=True)

    if use_nuitka:
        print("🚀 Compiling with Nuitka C++ Native Compiler...")
        cmd = [
            sys.executable, "-m", "nuitka",
            "--onefile",
            "--assume-yes-for-downloads",
            f"--output-dir={dist_dir}",
            "--output-filename=saleha",
            entrypoint
        ]
    else:
        print("⚡ Compiling with PyInstaller Bundler...")
        cmd = [
            sys.executable, "-m", "PyInstaller",
            "--onefile",
            "--name=saleha",
            f"--distpath={dist_dir}",
            f"--workpath={build_dir}",
            "--hidden-import=rich",
            "--hidden-import=click",
            "--hidden-import=pydantic",
            "--hidden-import=anyio",
            "--hidden-import=saleha",
            # The server imports these only inside request handlers (lazy, so
            # start-up stays fast). PyInstaller's static scan misses lazy
            # imports, and the frozen engine then answered those endpoints
            # with a dropped connection. Listed explicitly, they are bundled.
            "--hidden-import=saleha.server.studio_api",
            "--hidden-import=saleha.server.mcp_api",
            "--hidden-import=saleha.server.agents_api",
            "--hidden-import=saleha.server.account_api",
            "--hidden-import=saleha.server.admin_metrics",
            "--hidden-import=saleha.server.swarm_stream_hub",
            "--hidden-import=saleha.core.platform.mcp_registry",
            "--hidden-import=saleha.core.platform.mcp_runtime",
            "--hidden-import=saleha.core.platform.agent_store",
            "--hidden-import=saleha.core.skills.custom_tools",
            # The agents (saleha/skills/*.md) and souls (souls/) are data files
            # read from disk at runtime. PyInstaller only bundles code, so the
            # desktop engine started with 0 agents and 0 souls, and every chat
            # with an agent failed with "unknown agent".
            f"--add-data={os.path.join(root_dir, 'saleha', 'skills')}{os.pathsep}saleha/skills",
            f"--add-data={os.path.join(root_dir, 'souls')}{os.pathsep}souls",
        ]
        # z3 finds libz3.dll next to its package at import time, and PyInstaller
        # has no hook that collects it: without this the frozen engine died at
        # startup with "libz3.dll not found".
        import importlib.util
        if importlib.util.find_spec("z3") is not None:
            cmd.append("--collect-binaries=z3")
        if not include_ml:
            for mod in HEAVY_ML_EXCLUDES:
                cmd.append(f"--exclude-module={mod}")
        cmd.append(entrypoint)

    print(f"Executing: {' '.join(cmd)}")
    # A failed compile used to print a warning and return normally, so callers
    # (build_desktop_sidecar.py, and `turbo run build` above it) carried on as
    # if a binary had been produced. Raise instead: a build that did not build
    # must not report as one.
    try:
        res = subprocess.run(cmd, cwd=root_dir, check=False)
    except FileNotFoundError as exc:
        raise SystemExit(
            "PyInstaller / Nuitka not installed. Run: pip install pyinstaller"
        ) from exc

    if res.returncode != 0:
        raise SystemExit(f"Compilation failed with exit code {res.returncode}")
    binary = os.path.join(dist_dir, "saleha.exe" if os.name == "nt" else "saleha")
    if os.environ.get("SALEHA_SKIP_SMOKE") != "1":
        smoke_test(binary)
        smoke_test_server(binary)
    print(f"\nStandalone binary successfully compiled in {binary}")


def smoke_test(binary: str) -> None:
    """Run the built binary once, the way the desktop app does. A freeze can
    succeed and still produce a binary that crashes on its first import (a
    native library left out) or lacks the `serve` command the app starts --
    and the desktop app then shows only "the engine stopped"."""
    try:
        res = subprocess.run([binary, "serve", "--help"], capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=300)
    except subprocess.TimeoutExpired as exc:
        raise SystemExit(f"Built binary did not answer `serve --help` within 300s: {binary}") from exc
    if res.returncode != 0:
        tail = (res.stderr or res.stdout or "").strip()[-1500:]
        raise SystemExit(f"Built binary crashes on start (exit {res.returncode}):\n{tail}")

    # Run from a folder that is not the repo, the way the desktop app runs it,
    # so files found only through the current directory do not count.
    import tempfile
    checks = [(["agents"], "agent_software", "the agent profiles"), (["soul", "list"], "sovereign", "the souls")]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as elsewhere:
        for args, needle, what in checks:
            out = subprocess.run([binary, *args], capture_output=True, text=True, encoding="utf-8",
                                 errors="replace", timeout=300, cwd=elsewhere,
                                 env={**os.environ, "COLUMNS": "200"})
            if needle not in (out.stdout + out.stderr):
                raise SystemExit(f"Built binary is missing {what}: `saleha {' '.join(args)}` did not list {needle!r}.")
    print("Smoke test passed: the binary starts, has `serve`, and ships its agents and souls.")


def smoke_test_server(binary: str) -> None:
    """Boot the built engine and hit the lazily-imported endpoints.

    A freeze can bundle every CLI command yet miss a module the server only
    imports while answering (studio_api once dropped every /api/agents call
    with a closed connection). This boots `serve` on a test port and requires
    200 from each of those endpoints, so a bad bundle fails the build.
    """
    import json
    import time
    import urllib.error
    import urllib.request

    def call(path: str, token: str = "", timeout: int = 30) -> tuple:
        req = urllib.request.Request(f"http://127.0.0.1:{port}{path}",
                                     headers={"X-Saleha-Token": token,
                                              "Origin": "http://127.0.0.1:5173",
                                              "Referer": "http://127.0.0.1:5173/"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            return err.code, {}

    proc = None
    port = 18003
    try:
        for attempt in range(3):
            port = 18003 + attempt
            proc = subprocess.Popen(
                [binary, "serve", "--host", "127.0.0.1", "--port", str(port), "--no-open"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            deadline = time.time() + 180
            up = False
            while time.time() < deadline:
                if proc.poll() is not None:
                    break  # died at once; next port won't help, fail below
                try:
                    if call("/api/health")[0] == 200:
                        up = True
                        break
                except OSError:
                    time.sleep(2)
            if up:
                break
            _kill_tree(proc)
            proc = None
        if proc is None or proc.poll() is not None:
            raise SystemExit("Built binary's `serve` did not come up for the endpoint check.")
        status, paired = call("/api/studio/pair")
        token = paired.get("token", "") if status == 200 else ""
        if not token:
            raise SystemExit("Built binary refused local pairing; cannot check endpoints.")
        for path in ("/api/agents", "/api/tools/custom", "/api/mcp/installed",
                     "/api/settings/providers", "/api/mcp/servers"):
            status, _ = call(path, token)
            if status != 200:
                raise SystemExit(f"Built binary answers {path} with HTTP {status}, not 200.")
    finally:
        if proc is not None:
            _kill_tree(proc)
    print("Smoke test passed: the frozen engine serves the lazily-imported endpoints.")


def _kill_tree(proc: "subprocess.Popen") -> None:
    """Stop a test server and every child it started (MCP servers, if any)."""
    try:
        if proc.poll() is None:
            proc.terminate()
            with contextlib.suppress(subprocess.TimeoutExpired):
                proc.wait(timeout=10)
        if proc.poll() is None:
            if sys.platform == "win32":
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                               capture_output=True, creationflags=0x08000000)
            else:
                proc.kill()
    except Exception:
        pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build Saleha Standalone Binary")
    parser.add_argument("--clean", action="store_true", help="Clean build directories before build")
    parser.add_argument("--nuitka", action="store_true", help="Use Nuitka native compiler instead of PyInstaller")
    parser.add_argument("--with-ml", action="store_true", help="Include heavy ML packages (torch/onnxruntime/etc.)")
    args = parser.parse_args()

    build_binary(clean=args.clean, use_nuitka=args.nuitka, include_ml=args.with_ml)

