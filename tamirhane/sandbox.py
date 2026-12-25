"""Run one command in a locked-down Docker container.

Every test command and, later, every agent command goes through Sandbox.run:
no network, unprivileged user, read-only root, no capabilities, CPU, memory and
process limits, and a hard timeout. The network opens only for the dependency
prepare step (network=True), which never runs agent-written code.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import threading
import time
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from tamirhane.config import Settings

OUTPUT_LIMIT = 200_000  # bytes of output kept (the tail)
WORK_DIR = "/work"  # where commands and tests find the repository
TMP_DIR = "/tmp"
# The docker client exits with 125 when the failure is Docker's own (the daemon cannot be reached, the image is missing,
# the daemon lost the container) and says so in one of these ways. Such a run tells nothing about the code under test.
DOCKER_FAILED_EXIT = 125
DOCKER_FAILED_MARKS = ("docker: ", "error waiting for container")
_CA_DIR = "/tamirhane-ca"
_CA_ENV = ("SSL_CERT_FILE", "PIP_CERT", "REQUESTS_CA_BUNDLE", "NODE_EXTRA_CA_CERTS", "npm_config_cafile", "CURL_CA_BUNDLE")


class SandboxError(RuntimeError):
    pass


@dataclass(frozen=True)
class Mount:
    source: Path
    target: str
    readonly: bool = False


@dataclass
class ExecResult:
    exit_code: int  # 124 when the run timed out
    output: str  # stdout and stderr together, tail only
    duration_s: float
    timed_out: bool


class Sandbox:
    def __init__(self, settings: Settings):
        self.settings = settings

    def _mount_args(self, mount: Mount) -> list[str]:
        suffix = ",readonly" if mount.readonly else ""
        if not self.settings.volume:
            return ["--mount", f"type=bind,src={mount.source},dst={mount.target}{suffix}"]
        try:
            relative = mount.source.resolve().relative_to(self.settings.home)
        except ValueError:
            raise SandboxError(f"{mount.source} is outside the data folder {self.settings.home}") from None
        subpath = f",volume-subpath={relative.as_posix()}" if relative.parts else ""
        # volume-nocopy: Docker would otherwise fill an empty folder from the image path it is mounted on and
        # copy that path's owner too, and a folder mounted on the working directory would end up owned by root.
        return ["--mount", f"type=volume,src={self.settings.volume},dst={mount.target}{subpath},volume-nocopy{suffix}"]

    def _ca_dir(self) -> Path:
        """Copy the configured CA bundle under the data folder so that it can be mounted in every mode."""
        target = self.settings.home / "ca"
        target.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(self.settings.ca_bundle, target / "ca-bundle.crt")
        return target

    def build_args(self, image: str, command: str, *, mounts: Sequence[Mount], env: Mapping[str, str] | None,
                   workdir: str, network: bool, writable_root: bool, name: str) -> list[str]:
        s = self.settings
        args = [
            s.docker_bin, "run", "--rm", "--init",
            "--name", name,
            "--label", "tamirhane=1",
            "--user", s.sandbox_user,
            "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges",
            "--pids-limit", str(s.pids_limit),
            "--cpus", str(s.cpus),
            "--memory", s.memory,
            "--memory-swap", s.memory,
            "--workdir", workdir,
            "-e", "HOME=/tmp",
        ]
        if not writable_root:
            args.append("--read-only")
            if all(mount.target != TMP_DIR for mount in mounts):  # Docker refuses two mounts in one place
                args += ["--tmpfs", f"{TMP_DIR}:rw,exec,nosuid,size=512m"]
        extra_mounts = []
        if network:
            args += ["--network", s.prepare_network]
            for key, value in s.proxy_env.items():
                args += ["-e", f"{key}={value}"]
            if s.ca_bundle:
                extra_mounts.append(Mount(s.home / "ca", _CA_DIR, readonly=True))
                for key in _CA_ENV:
                    args += ["-e", f"{key}={_CA_DIR}/ca-bundle.crt"]
        else:
            args += ["--network", "none"]
        for mount in [*mounts, *extra_mounts]:
            args += self._mount_args(mount)
        for key, value in (env or {}).items():
            args += ["-e", f"{key}={value}"]
        return [*args, image, "sh", "-c", command]

    def prepare_dir(self, path: Path) -> None:
        """Create a directory the sandbox user can write to (and hand over what is already in it)."""
        path.mkdir(parents=True, exist_ok=True)
        geteuid = getattr(os, "geteuid", None)
        if geteuid is None or geteuid() != 0:
            return  # the sandbox runs as this very user
        uid, gid = (int(part) for part in self.settings.sandbox_user.split(":"))
        os.chown(path, uid, gid)
        for root, dirs, files in os.walk(path):
            for entry in (*dirs, *files):
                os.chown(os.path.join(root, entry), uid, gid, follow_symlinks=False)

    def run(self, image: str, command: str, *, mounts: Sequence[Mount] = (), env: Mapping[str, str] | None = None,
            workdir: str = WORK_DIR, timeout_s: int = 600, network: bool = False, writable_root: bool = False) -> ExecResult:
        """Run the command and return how it ended. Raises SandboxError when Docker could not run it at all."""
        name = f"tamirhane-{uuid.uuid4().hex[:12]}"
        if network and self.settings.ca_bundle:
            self._ca_dir()
        args = self.build_args(image, command, mounts=mounts, env=env, workdir=workdir, network=network,
                               writable_root=writable_root, name=name)
        tail = bytearray()

        def pump(stream) -> None:
            for chunk in iter(lambda: stream.read(65536), b""):
                tail.extend(chunk)
                if len(tail) > 2 * OUTPUT_LIMIT:
                    del tail[:-OUTPUT_LIMIT]

        started = time.monotonic()
        timed_out = False
        process = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        reader = threading.Thread(target=pump, args=(process.stdout,), daemon=True)
        reader.start()
        try:
            process.wait(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            timed_out = True
        finally:
            if process.poll() is None:
                subprocess.run([self.settings.docker_bin, "kill", name], capture_output=True)
                try:
                    process.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
        reader.join(timeout=10)
        output = bytes(tail[-OUTPUT_LIMIT:]).decode("utf-8", errors="replace")
        if not timed_out and process.returncode == DOCKER_FAILED_EXIT and any(mark in output for mark in DOCKER_FAILED_MARKS):
            said = next(line for line in reversed(output.splitlines()) if any(mark in line for mark in DOCKER_FAILED_MARKS))
            raise SandboxError(f"docker could not run the container: {said.strip()[:300]}")
        return ExecResult(
            exit_code=124 if timed_out else process.returncode,
            output=output,
            duration_s=round(time.monotonic() - started, 2),
            timed_out=timed_out,
        )
