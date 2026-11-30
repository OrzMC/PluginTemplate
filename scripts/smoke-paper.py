#!/usr/bin/env python3
"""Run an isolated, disposable Server smoke test for the current plugin artifact."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

PROJECT = os.environ.get("PLUGIN_TEMPLATE_SERVER_PROJECT", "paper")
REPO_ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_COMMAND = "template"
TEMPLATE_RUNNING_MESSAGE = "OrzMC PluginTemplate is running."
USER_AGENT = "OrzMC-PluginTemplate-CI/1.0.0 (https://github.com/OrzMC/PluginTemplate)"
DEFAULT_VERSION = "26.3"
DEFAULT_BUILD: int | None = 263 if PROJECT == "paper" else None
DEFAULT_SHA256: str | None = "949a1b05063d5bfd9ca324509d1d4726f2051e5bc81bc5f6f5d96f56f3a6e392" if PROJECT == "paper" else None


def request_json(url: str) -> Any:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def resolve_identity(root: Path | None = None) -> tuple[str, str]:
    """Return the root command and startup message this checkout runs.

    Generated projects carry ``project-info.json``, so their command came from
    ``--command-name`` at initialization time; the template repository itself has
    no such file and keeps the template defaults. Without this lookup a generated
    project's smoke test sent the literal ``template`` command, which the renamed
    plugin does not register (found by the M3 fresh-clone acceptance).
    """
    if root is None:
        root = REPO_ROOT
    defaults = (TEMPLATE_COMMAND, TEMPLATE_RUNNING_MESSAGE)
    info_path = root / "project-info.json"
    if not info_path.is_file():
        return defaults
    try:
        info = json.loads(info_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defaults
    if not isinstance(info, dict):
        return defaults
    command = str(info.get("command_name") or defaults[0])
    title = str(info.get("project_title") or "")
    return command, f"{title} is running." if title else defaults[1]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_paper(version: str, build_number: int | None, expected_sha256: str | None, destination: Path) -> dict[str, Any]:
    api_url = f"https://fill.papermc.io/v3/projects/{PROJECT}/versions/{version}/builds"
    builds = request_json(api_url)
    if not isinstance(builds, list):
        raise RuntimeError(f"Unexpected PaperMC API response: {builds!r}")

    stable_builds = [item for item in builds if item.get("channel") == "STABLE"]
    if build_number is None:
        build = max(stable_builds, key=lambda item: item.get("id", -1), default=None)
    else:
        build = next((item for item in stable_builds if item.get("id") == build_number), None)
    if build is None:
        requested = "latest stable" if build_number is None else f"stable build {build_number}"
        raise RuntimeError(f"{PROJECT} {version} {requested} was not found")

    download = build.get("downloads", {}).get("server:default", {})
    url = download.get("url")
    published_sha256 = download.get("checksums", {}).get("sha256")
    if not url or not published_sha256:
        raise RuntimeError("PaperMC API response is missing the server download URL or SHA-256")
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or parsed.hostname != "fill-data.papermc.io":
        raise RuntimeError(f"Refusing unexpected server download URL: {url}")

    expected_sha256 = expected_sha256 or published_sha256
    if published_sha256.lower() != expected_sha256.lower():
        raise RuntimeError(
            f"{PROJECT} checksum metadata changed: expected {expected_sha256}, "
            f"API reports {published_sha256}"
        )

    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    digest = hashlib.sha256()
    with urllib.request.urlopen(request, timeout=90) as response, destination.open("wb") as output:
        while chunk := response.read(1024 * 1024):
            digest.update(chunk)
            output.write(chunk)

    actual_sha256 = digest.hexdigest()
    if actual_sha256.lower() != expected_sha256.lower():
        destination.unlink(missing_ok=True)
        raise RuntimeError(f"Server JAR SHA-256 mismatch: expected {expected_sha256}, got {actual_sha256}")

    return {
        "version": version,
        "build": build.get("id"),
        "channel": build.get("channel"),
        "download_url": url,
        "sha256": actual_sha256,
    }


def probe_paper_help(paper_jar: Path, work_dir: Path) -> dict[str, Any]:
    """Probe CLI help with a hard timeout before creating the EULA file."""
    command = ["java", "-jar", str(paper_jar), "--help"]
    result: dict[str, Any] = {"command": command, "timeout_seconds": 20, "recognized": False}
    try:
        completed = subprocess.run(command, cwd=work_dir, capture_output=True, text=True,
                                   encoding="utf-8", errors="replace", timeout=20, check=False)
        output = (completed.stdout + completed.stderr).strip()
        result.update({"exit_code": completed.returncode,
                       "recognized": completed.returncode == 0 and any(
                           marker in output.lower() for marker in ("usage", "options", "--nogui")),
                       "output": output[-12000:]})
    except subprocess.TimeoutExpired as error:
        stdout = error.stdout or ""
        stderr = error.stderr or ""
        if isinstance(stdout, bytes): stdout = stdout.decode("utf-8", errors="replace")
        if isinstance(stderr, bytes): stderr = stderr.decode("utf-8", errors="replace")
        result.update({"timed_out": True, "output": (str(stdout) + str(stderr))[-12000:]})
    return result

def read_log(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return ""


def wait_for_log(process: subprocess.Popen[str], log_path: Path, marker: str, timeout: int) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        log = read_log(log_path)
        if marker in log:
            return
        if process.poll() is not None:
            raise RuntimeError(f"Paper exited with status {process.returncode} before log marker: {marker}")
        time.sleep(1)
    raise TimeoutError(f"Timed out waiting for Paper log marker: {marker}")


def send_command(process: subprocess.Popen[str], log_path: Path, command: str, marker: str, timeout: int = 30) -> None:
    if process.stdin is None or process.poll() is not None:
        raise RuntimeError(f"Cannot send command to Paper: {command}")
    before = len(read_log(log_path))
    process.stdin.write(command + "\n")
    process.stdin.flush()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        log = read_log(log_path)
        if marker in log[before:]:
            return
        if process.poll() is not None:
            raise RuntimeError(f"Paper exited while waiting for command response: {command}")
        time.sleep(0.25)
    raise TimeoutError(f"Timed out waiting for command response to: {command}")


def tail(path: Path, count: int = 100) -> str:
    lines = read_log(path).splitlines()
    return "\n".join(lines[-count:])


def jar_declares_folia_support(source_jar: Path) -> bool:
    """True when the real descriptor already declares Folia support."""
    with zipfile.ZipFile(source_jar, "r") as source:
        try:
            descriptor = source.read("plugin.yml").decode("utf-8")
        except KeyError as exc:
            raise RuntimeError("Plugin JAR does not contain plugin.yml") from exc
    return "folia-supported:" in descriptor


def prepare_folia_test_jar(source_jar: Path, destination: Path) -> bool:
    """Add Folia's required descriptor flag to a disposable test copy only."""
    changed = False
    found_descriptor = False
    with zipfile.ZipFile(source_jar, "r") as source, zipfile.ZipFile(destination, "w") as output:
        for entry in source.infolist():
            data = source.read(entry.filename)
            if entry.filename == "plugin.yml":
                found_descriptor = True
                descriptor = data.decode("utf-8")
                if "folia-supported:" not in descriptor:
                    descriptor = descriptor.rstrip() + "\nfolia-supported: true\n"
                    data = descriptor.encode("utf-8")
                    changed = True
            output.writestr(entry, data)
    if not found_descriptor:
        destination.unlink(missing_ok=True)
        raise RuntimeError("Plugin JAR does not contain plugin.yml")
    return changed


def run_smoke(args: argparse.Namespace) -> dict[str, Any]:
    work_dir = args.work_dir.resolve()
    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True)
    plugins_dir = work_dir / "plugins"
    plugins_dir.mkdir()
    logs_dir = work_dir / "logs"
    logs_dir.mkdir()

    paper_jar = work_dir / "paper.jar"
    plugin_jar = args.plugin_jar.resolve()
    if not plugin_jar.is_file():
        raise FileNotFoundError(f"Plugin artifact not found: {plugin_jar}")

    folia_test_metadata_injected = False
    if PROJECT == "folia" and not jar_declares_folia_support(plugin_jar):
        # Only rewrite the descriptor for pre-release testing. Once the real artifact
        # declares Folia support, test the exact release JAR so both runs can compare
        # the same SHA-256.
        test_copy = work_dir / "folia-test-plugin.jar"
        folia_test_metadata_injected = prepare_folia_test_jar(plugin_jar, test_copy)
        plugin_jar = test_copy

    plugin_sha256 = sha256_file(plugin_jar)
    harness_jar: Path | None = None
    if PROJECT == "folia":
        if args.harness_jar is None:
            raise RuntimeError("Folia smoke requires the disposable scheduler acceptance harness JAR")
        harness_jar = args.harness_jar.resolve()
        if not harness_jar.is_file():
            raise FileNotFoundError(f"Folia acceptance harness artifact not found: {harness_jar}")
        shutil.copy2(harness_jar, plugins_dir / harness_jar.name)

    paper = download_paper(args.paper_version, args.paper_build, args.paper_sha256, paper_jar)
    shutil.copy2(plugin_jar, plugins_dir / plugin_jar.name)

    # Probe before generating eula.txt; a broken/unsupported --help must not hang CI.
    paper_help = probe_paper_help(paper_jar, work_dir)

    # Defense in depth: the workflow job gate is authoritative, and the runner
    # itself also fails closed if invoked outside that authorized job.
    if os.environ.get("MINECRAFT_EULA_ACCEPTED") != "true":
        raise RuntimeError("EULA not authorized: set MINECRAFT_EULA_ACCEPTED=true only after accepting the Minecraft EULA")
    (work_dir / "eula.txt").write_text("eula=true\n", encoding="utf-8")
    (work_dir / "server.properties").write_text(
        "\n".join(
            [
                "server-ip=127.0.0.1",
                "server-port=25565",
                "enable-rcon=false",
                "enable-query=false",
                "online-mode=false",
                "motd=PluginTemplate CI smoke",
                "max-players=1",
                "view-distance=2",
                "simulation-distance=2",
                "spawn-protection=0",
                "level-name=world",
                "",
            ]
        ),
        encoding="utf-8",
    )

    log_path = logs_dir / "server.log"
    report: dict[str, Any] = {
        "status": "running",
        "server": {"project": PROJECT, **paper},
        "paper_help_probe": paper_help,
        "plugin": {
            "file": plugin_jar.name,
            "sha256": plugin_sha256,
            "folia_test_metadata_injected": folia_test_metadata_injected,
            "source_artifact": str(args.plugin_jar.resolve()),
        },
        "harness": None if harness_jar is None else {
            "file": harness_jar.name,
            "sha256": sha256_file(harness_jar),
        },
        "runtime": {
            "java_version": subprocess.run(["java", "-version"], capture_output=True, text=True, encoding="utf-8", errors="replace", check=False).stderr.strip(),
            "launch_command": ["java", "-Xms512M", "-Xmx1G", "-jar", str(paper_jar), "--nogui"],
            "server_properties": {"server-ip": "127.0.0.1", "server-port": 25565, "online-mode": False, "enable-rcon": False, "enable-query": False},
            "eula_file_generated_after_workflow_authorization": True,
        },
        "checks": {"paper_help_probe_returned": "timed_out" not in paper_help},
    }
    process: subprocess.Popen[str] | None = None

    with log_path.open("w", encoding="utf-8") as log_stream:
        try:
            process = subprocess.Popen(
                ["java", "-Xms512M", "-Xmx1G", "-jar", str(paper_jar), "--nogui"],
                cwd=work_dir,
                stdin=subprocess.PIPE,
                stdout=log_stream,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
            )

            wait_for_log(process, log_path, "Done (", timeout=240)
            startup_log = read_log(log_path)
            if "Plugin enabled." not in startup_log or "Template module started." not in startup_log:
                raise RuntimeError("Paper started, but PluginTemplate startup markers were not found")
            report["checks"]["plugin_enabled"] = True

            command, running_message = resolve_identity()
            send_command(process, log_path, command, running_message, timeout=30)
            report["checks"]["root_command"] = True

            send_command(
                process, log_path, f"{command} reload", "Configuration reloaded.", timeout=30
            )
            report["checks"]["config_reload"] = True

            if harness_jar is not None:
                wait_for_log(process, log_path, "FOLIA_ACCEPTANCE_PASS", timeout=90)
                report["checks"]["folia_scheduler_harness"] = True

            send_command(process, log_path, "stop", "Stopping server", timeout=30)
            exit_code = process.wait(timeout=60)
            if exit_code != 0:
                raise RuntimeError(f"Paper exited with non-zero status: {exit_code}")
            shutdown_log = read_log(log_path)
            if "Template module stopped." not in shutdown_log:
                raise RuntimeError("Plugin module shutdown marker was not found")
            report["checks"]["clean_shutdown"] = True
            report["process_exit_code"] = exit_code
            report["status"] = "passed"
            return report
        finally:
            if process is not None and process.poll() is None:
                try:
                    if process.stdin is not None:
                        process.stdin.write("stop\n")
                        process.stdin.flush()
                    process.wait(timeout=15)
                except Exception:
                    process.terminate()
                    try:
                        process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=10)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plugin-jar", type=Path, required=True)
    parser.add_argument("--harness-jar", type=Path)
    parser.add_argument("--work-dir", type=Path, required=True)
    parser.add_argument("--paper-version", default=DEFAULT_VERSION)
    parser.add_argument("--paper-build", type=int, default=DEFAULT_BUILD)
    parser.add_argument("--paper-sha256", default=DEFAULT_SHA256)
    args = parser.parse_args()

    report_path = args.work_dir.resolve() / "smoke-report.json"
    report: dict[str, Any]
    try:
        report = run_smoke(args)
    except Exception as error:
        report = {"status": "failed", "error": f"{type(error).__name__}: {error}"}
        print(f"Server smoke failed: {report['error']}", file=sys.stderr)
        print("\n".join(tail(args.work_dir.resolve() / "logs" / "server.log").splitlines()), file=sys.stderr)
    finally:
        args.work_dir.resolve().mkdir(parents=True, exist_ok=True)
        # The successful return value is assigned below; failure details are saved in except.
        if "report" in locals():
            report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    if report["status"] != "passed":
        return 1
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
