"""Compile Tasmota with Docker (the docker-tasmota image) and return its binaries.

Work in progress. The build ran once by hand (tasmota32c6, v16.0.0, 3:46 min cold; docs/research/tasmota.md). Same shape as
compile.py: commands are lists without a shell, the toolchain and the Tasmota source live in a named Docker volume.
The image is our own (docker/tasmota/Dockerfile, PlatformIO 6.2.0): blakadder/docker-tasmota ships 6.2.0.post1, which
Tasmota's platform refuses, and its entrypoint exits 0 after a failed build, so the exit code alone proves nothing.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
import shutil
import subprocess

from . import compile as esphome_compile
from .compile import CompileError, docker_running

# Fixed on purpose, like compile.DEFAULT_IMAGE: the same project should give the same build next month.
DEFAULT_IMAGE = "free-shelly-tasmota-build:1"       # built from docker/tasmota/Dockerfile
DEFAULT_TAG = "v16.0.0"                             # released 2026-10-16, has tasmota32c6
CACHE_VOLUME = "free-shelly-tasmota-cache"
_SRC = "/tasmota"                                   # the Tasmota source, in the volume


@dataclass
class TasmotaBuild:
    app: Path                    # firmware.bin
    bootloader: Path | None      # the bootloader, if the build produced one next to the app
    environment: str


def build_command(environment: str, project: Path, image: str = DEFAULT_IMAGE, *, tag: str = DEFAULT_TAG,
                  uid_gid: tuple[int, int] | None = None) -> list[str]:
    """`docker run` that builds one PlatformIO environment.

    The volume holds the Tasmota clone (checked out at `tag`) and PlatformIO's cache. The project folder (with
    user_config_override.h and optionally platformio_override.ini) is mounted read-only; the files are copied into the
    source tree inside the container, so nothing is written to the checkout.
    """
    project = Path(project).resolve()
    cmd = ["docker", "run", "--rm", "-v", f"{CACHE_VOLUME}:{_SRC}", "-v", f"{project}:/project:ro",
           "-e", "PLATFORMIO_BUILD_CACHE_DIR=/tmp/pio-build-cache"]   # compiled objects must not outlive the build
    if uid_gid is not None:
        cmd += ["-e", f"HOST_UID={uid_gid[0]}", "-e", f"HOST_GID={uid_gid[1]}"]
    return cmd + [image, "pio", "run", "-e", environment]


def prepare_command(project: Path, image: str = DEFAULT_IMAGE, *, tag: str = DEFAULT_TAG) -> list[str]:
    """Clone Tasmota at `tag` into the volume (once) and put the project's override files into it.

    The override files are always replaced (or removed, if the project has none), so a header from an earlier build with
    other credentials can never be compiled in by accident.
    """
    script = (f'[ -d {_SRC}/.git ] || git clone --depth 1 --branch {tag} https://github.com/arendst/Tasmota.git {_SRC} || exit 1; '
              f'rm -f {_SRC}/tasmota/user_config_override.h {_SRC}/platformio_override.ini; '
              f'[ -f /project/user_config_override.h ] && cp /project/user_config_override.h {_SRC}/tasmota/; '
              f'[ -f /project/platformio_override.ini ] && cp /project/platformio_override.ini {_SRC}/; true')
    return ["docker", "run", "--rm", "-v", f"{CACHE_VOLUME}:{_SRC}", "-v", f"{Path(project).resolve()}:/project:ro",
            "--entrypoint", "sh", image, "-c", script]


def copy_back_command(project: Path, environment: str, image: str = DEFAULT_IMAGE) -> list[str]:
    """Copy the environment's binaries from the volume to <project>/.tasmota/<environment>/ (the project mount is read-only
    for the build, so this step mounts it writable)."""
    script = (f'mkdir -p /project/.tasmota/{environment} && cd {_SRC}/.pio/build/{environment} && '
              f'cp -p bootloader.bin partitions.bin firmware.bin firmware.factory.bin /project/.tasmota/{environment}/')
    return ["docker", "run", "--rm", "-v", f"{CACHE_VOLUME}:{_SRC}", "-v", f"{Path(project).resolve()}:/project",
            "--entrypoint", "sh", image, "-c", script]


# Everything in the volume that is made from the override header and so may hold the Wi-Fi and MQTT passwords: the header
# itself, the build folders (binaries, ELF, objects), Tasmota's copies in build_output, the generated list of all defines, and
# an object cache of an older version of this tool. The source tree and the downloaded toolchain stay.
_LEFTOVERS = ("tasmota/user_config_override.h", "tasmota/tasmota_defines_for_berry.h", "tasmota/tasmota_defines_for_berry.be",
              ".pio/build", "build_output", ".cache")


def cleanup_command(image: str = DEFAULT_IMAGE) -> list[str]:
    """Remove what the build made from the volume."""
    script = "rm -rf " + " ".join(f"{_SRC}/{name}" for name in _LEFTOVERS)
    return ["docker", "run", "--rm", "-v", f"{CACHE_VOLUME}:{_SRC}", "--entrypoint", "sh", image, "-c", script]


def ensure_image(image: str, run: Callable[..., "subprocess.CompletedProcess"] = subprocess.run) -> None:
    """Build our own tool image from docker/tasmota/Dockerfile if it is not there yet (Docker caches its layers)."""
    have = run(["docker", "image", "inspect", image], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    if have.returncode == 0:
        return
    if image != DEFAULT_IMAGE:
        raise CompileError(f"The Docker image {image} does not exist here. Build it, or leave --image out.")
    context = Path(__file__).resolve().parent.parent / "docker" / "tasmota"
    if not (context / "Dockerfile").is_file():
        raise CompileError(f"{context / 'Dockerfile'} is missing.")
    done = run(["docker", "build", "-t", image, str(context)], check=False)
    if done.returncode != 0:
        raise CompileError("Could not build the Docker image for the Tasmota compile (the messages above say why).")


def find_binaries(project: Path, environment: str, since: float = 0.0) -> TasmotaBuild:
    folder = Path(project) / ".tasmota" / environment
    app = folder / "firmware.bin"
    if not app.is_file() or app.stat().st_mtime < since:
        raise CompileError(f"The build ended, but {app} was not written.")
    boot = folder / "bootloader.bin"
    return TasmotaBuild(app, boot if boot.is_file() else None, environment)


def compile_tasmota(project: Path, environment: str, image: str = DEFAULT_IMAGE, *, tag: str = DEFAULT_TAG,
                    run: Callable[..., "subprocess.CompletedProcess"] = subprocess.run,
                    which: Callable[[str], str | None] = shutil.which) -> TasmotaBuild:
    """Build `environment` (for example tasmota32c6) from the project folder and return the binaries."""
    project = Path(project)
    if not project.is_dir():
        raise CompileError(f"Tasmota project folder not found: {project}")
    if not which("docker"):
        raise CompileError(f"'docker' was not found in the PATH. {esphome_compile._install_hint('docker')}")
    if not docker_running(run):
        start = "Start Docker Desktop" if esphome_compile.os.name == "nt" else "Start the Docker service"
        raise CompileError(f"Docker is installed but not running. {start} and try again.")
    ensure_image(image, run)
    started = time.time() - 2
    stale = Path(project) / ".tasmota" / environment
    if stale.is_dir():
        shutil.rmtree(stale)      # a failed build must not hand back the files of an earlier one
    try:
        for step, cmd in (("preparing the source", prepare_command(project, image, tag=tag)),
                          ("compile", build_command(environment, project, image, tag=tag)),
                          ("copying the binaries", copy_back_command(project, environment, image))):
            try:
                done = run(cmd, check=False)
            except OSError as e:
                raise CompileError(f"Could not start docker: {e}") from e
            if done.returncode != 0:
                raise CompileError(f"The Tasmota build failed at '{step}' (exit code {done.returncode}). The messages above say why.")
    finally:      # also after a failed or interrupted build: no passwords stay in the volume
        try:
            cleaned = run(cleanup_command(image), check=False).returncode == 0
        except OSError:
            cleaned = False
        if not cleaned:
            print(f"WARNING: the build output could not be removed from the Docker volume {CACHE_VOLUME}; it may hold your "
                  "Wi-Fi password.")
    return find_binaries(project, environment, since=started)
