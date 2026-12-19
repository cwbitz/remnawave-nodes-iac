#!/usr/bin/env python3
"""Check and apply upstream updates for pinned container images.

Reads the ``# renovate: datasource=docker depName=<image>`` pins in
``roles/*/vars/main.yml`` and ``roles/*/defaults/main.yml``, queries Docker Hub
or GHCR for the newest stable tag with the same prefix/suffix shape, then
either reports the result (``check``) or confirms and rewrites the pins
(``apply``). The ``apply`` subcommand exits 10 after changing files so the
Makefile can deploy them; 0 means nothing changed.

Standard library only, so a plain ``python3`` can run it.
"""
from __future__ import annotations

import argparse
import contextlib
import dataclasses
import json
import os
import pathlib
import re
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request

EXIT_CHANGED = 10
RENOVATE_RE = re.compile(
    r"^\s*#\s*renovate:\s*datasource=docker\s+depName=(?P<dep>\S+)"
    r"(?:\s+versioning=(?P<versioning>\S+))?\s*$"
)
ASSIGN_RE = re.compile(
    r"^(?P<indent>\s*)(?P<name>[A-Za-z_][A-Za-z0-9_]*)(?P<sep>\s*:\s*)"
    r"(?P<quote>[\"']?)(?P<value>[^\"'\s#]+)(?P=quote)(?P<tail>\s*(?:#.*)?)$"
)
TAG_RE = re.compile(
    r"^(?P<prefix>v?)(?P<major>\d+)\.(?P<minor>\d+)\.(?P<patch>\d+)(?P<suffix>.*)$"
)


class UpdateError(Exception):
    pass


@contextlib.contextmanager
def progress(message: str):
    stream = sys.stdout
    interactive = stream.isatty()
    stop = threading.Event()
    thread: threading.Thread | None = None
    if interactive:
        def animate() -> None:
            dots = 0
            while not stop.is_set():
                stream.write(f"\r\033[2K{message}{'.' * (dots % 3 + 1)}")
                stream.flush()
                dots += 1
                stop.wait(0.4)

        thread = threading.Thread(target=animate, daemon=True)
        thread.start()
    try:
        yield
    finally:
        if interactive and thread is not None:
            stop.set()
            thread.join()
            stream.write("\r\033[2K")
            stream.flush()


@dataclasses.dataclass(frozen=True)
class ImagePin:
    file: pathlib.Path
    line: int
    variable: str
    dependency: str
    version: str


@dataclasses.dataclass(frozen=True)
class CheckResult:
    pin: ImagePin
    latest: str | None
    update_available: bool
    error: str | None = None


def parse_tag(tag: str) -> tuple[str, tuple[int, int, int], str] | None:
    match = TAG_RE.match(tag)
    if not match:
        return None
    version = (int(match.group("major")), int(match.group("minor")), int(match.group("patch")))
    return match.group("prefix"), version, match.group("suffix")


def latest_tag(tags: list[str], current: str) -> str | None:
    current_parts = parse_tag(current)
    if current_parts is None:
        raise UpdateError(f"cannot parse pinned version tag {current!r}")
    current_prefix, current_version, current_suffix = current_parts
    candidates: list[tuple[tuple[int, int, int], str]] = []
    for tag in tags:
        parts = parse_tag(tag)
        if parts is None:
            continue
        prefix, version, suffix = parts
        if prefix == current_prefix and suffix == current_suffix:
            candidates.append((version, tag))
    if not candidates:
        return None
    best_version, best_tag = max(candidates)
    if best_version <= current_version:
        return current
    return best_tag


def discover_pins(root: pathlib.Path) -> list[ImagePin]:
    files = sorted(root.glob("roles/*/vars/main.yml")) + sorted(root.glob("roles/*/defaults/main.yml"))
    pins: list[ImagePin] = []
    for path in files:
        lines = path.read_text(encoding="utf-8").splitlines()
        index = 0
        while index < len(lines):
            annotation = RENOVATE_RE.match(lines[index])
            if not annotation:
                index += 1
                continue
            target = index + 1
            while target < len(lines) and not lines[target].strip():
                target += 1
            if target < len(lines) and not lines[target].lstrip().startswith("#"):
                assignment = ASSIGN_RE.match(lines[target].rstrip("\r\n"))
                if assignment:
                    pins.append(
                        ImagePin(
                            file=path,
                            line=target,
                            variable=assignment.group("name"),
                            dependency=annotation.group("dep"),
                            version=assignment.group("value"),
                        )
                    )
                    index = target + 1
                    continue
            index += 1
    return pins


def http_json(url: str, headers: dict[str, str] | None = None, timeout: float = 15.0) -> dict:
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": "remnawave-nodes-iac-image-updates",
            **(headers or {}),
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.load(response)
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as error:
        raise UpdateError(str(error)) from error
    if not isinstance(payload, dict):
        raise UpdateError("registry returned a non-object JSON document")
    return payload


def docker_hub_tags(dependency: str, hub_url: str, timeout: float) -> list[str]:
    repository = dependency.removeprefix("docker.io/")
    if "/" not in repository:
        repository = f"library/{repository}"
    quoted = urllib.parse.quote(repository, safe="/")
    tags: list[str] = []
    seen: set[str] = set()
    for page in range(1, 4):
        url = (
            f"{hub_url}/v2/repositories/{quoted}/tags"
            f"?page_size=100&ordering=last_updated&page={page}"
        )
        try:
            payload = http_json(url, timeout=timeout)
        except UpdateError:
            if tags:
                break
            raise
        results = payload.get("results")
        if not isinstance(results, list):
            raise UpdateError("Docker Hub returned no results list")
        if not results:
            break
        for result in results:
            name = result.get("name") if isinstance(result, dict) else None
            if isinstance(name, str) and name not in seen:
                seen.add(name)
                tags.append(name)
        if len(results) < 100:
            break
    if not tags:
        raise UpdateError("no tags returned")
    return tags


def ghcr_tags(repository: str, ghcr_url: str, timeout: float) -> list[str]:
    quoted = urllib.parse.quote(repository, safe="/")
    token_payload = http_json(
        f"{ghcr_url}/token?scope=repository:{quoted}:pull&service=ghcr.io",
        timeout=timeout,
    )
    token = token_payload.get("token")
    if not isinstance(token, str) or not token:
        raise UpdateError("GHCR returned no anonymous token")
    payload = http_json(
        f"{ghcr_url}/v2/{quoted}/tags/list?n=1000",
        headers={"Authorization": f"Bearer {token}"},
        timeout=timeout,
    )
    tags = payload.get("tags")
    if not isinstance(tags, list) or not tags:
        raise UpdateError("GHCR returned no tags")
    return [tag for tag in tags if isinstance(tag, str)]


def registry_tags(dependency: str, hub_url: str, ghcr_url: str, timeout: float) -> list[str]:
    if dependency.startswith("ghcr.io/"):
        return ghcr_tags(dependency.removeprefix("ghcr.io/"), ghcr_url, timeout)
    host = dependency.split("/", 1)[0]
    if "." in host or ":" in host or host == "localhost":
        raise UpdateError(f"unsupported container registry in {dependency!r}")
    return docker_hub_tags(dependency, hub_url, timeout)


def check_pins(
    pins: list[ImagePin], hub_url: str, ghcr_url: str, timeout: float
) -> list[CheckResult]:
    cache: dict[str, list[str] | UpdateError] = {}
    results: list[CheckResult] = []
    for pin in pins:
        if pin.dependency not in cache:
            try:
                cache[pin.dependency] = registry_tags(pin.dependency, hub_url, ghcr_url, timeout)
            except UpdateError as error:
                cache[pin.dependency] = error
        cached = cache[pin.dependency]
        if isinstance(cached, UpdateError):
            results.append(CheckResult(pin, None, False, str(cached)))
            continue
        try:
            latest = latest_tag(cached, pin.version)
        except UpdateError as error:
            results.append(CheckResult(pin, None, False, str(error)))
            continue
        if latest is None:
            results.append(
                CheckResult(pin, None, False, f"no tag matches the {pin.version!r} shape")
            )
            continue
        results.append(CheckResult(pin, latest, latest != pin.version))
    return results


def print_results(results: list[CheckResult]) -> None:
    headers = ("IMAGE", "VARIABLE", "CURRENT", "LATEST", "STATUS")
    rows = []
    for result in results:
        status = "ERROR" if result.error else ("update available" if result.update_available else "up to date")
        rows.append(
            (
                result.pin.dependency,
                result.pin.variable,
                result.pin.version,
                result.latest or "-",
                status,
            )
        )
    widths = [
        max(len(headers[column]), *(len(row[column]) for row in rows))
        for column in range(len(headers))
    ]
    print("  ".join(header.ljust(widths[index]) for index, header in enumerate(headers)))
    print("  ".join("-" * width for width in widths))
    for row in rows:
        print("  ".join(value.ljust(widths[index]) for index, value in enumerate(row)))
    errors = [result for result in results if result.error]
    for result in errors:
        print(
            f"ERROR: could not check {result.pin.dependency} ({result.pin.variable}): {result.error}",
            file=sys.stderr,
        )


def rewrite_pin(text: str, pin: ImagePin, new_version: str) -> str:
    lines = text.splitlines(keepends=True)
    if pin.line >= len(lines):
        raise UpdateError(f"{pin.file}: line {pin.line + 1} no longer exists")
    original = lines[pin.line]
    assignment = ASSIGN_RE.match(original.rstrip("\r\n"))
    if (
        assignment is None
        or assignment.group("name") != pin.variable
        or assignment.group("value") != pin.version
    ):
        raise UpdateError(f"{pin.file}: line {pin.line + 1} changed since it was scanned")
    start, end = assignment.span("value")
    lines[pin.line] = original[:start] + new_version + original[end:]
    return "".join(lines)


def confirm_and_apply(results: list[CheckResult]) -> int:
    updates = [result for result in results if result.update_available and not result.error]
    if not updates:
        print("All pinned image versions are up to date.")
        return 0

    print("\nPlanned updates:")
    for result in updates:
        print(
            f"  {result.pin.dependency}: {result.pin.version} -> {result.latest} "
            f"({result.pin.variable} in {result.pin.file})"
        )
    print(
        "\nWARNING: applying updates can have serious consequences. Proceed with caution.\n"
        "  - Containers are recreated on the selected nodes; the proxy node, overlay agent,\n"
        "    monitoring services and CrowdSec can restart.\n"
        "  - Active proxy connections drop and a node can be unreachable from the Panel or\n"
        "    clients until the replacement container is healthy.\n"
        "  - New upstream images can contain breaking changes, regressions or incompatible\n"
        "    configuration; the update does not roll back automatically.\n"
        "  - The deploy runs after the pins are rewritten. If it fails, the working tree stays\n"
        "    modified until you restore the previous pins and re-run the deploy.\n"
        "Use a maintenance window and keep a recovery path ready.",
        flush=True,
    )
    try:
        answer = input("Continue? [N/y]: ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        print("\nUpdate cancelled; no files were changed.", file=sys.stderr)
        return 1
    if answer not in ("y", "yes"):
        print("Update cancelled; no files were changed.", file=sys.stderr)
        return 1

    replacements: dict[pathlib.Path, str] = {}
    for result in updates:
        pin = result.pin
        text = replacements.get(pin.file)
        if text is None:
            text = pin.file.read_text(encoding="utf-8")
        replacements[pin.file] = rewrite_pin(text, pin, result.latest or pin.version)

    for path, content in replacements.items():
        mode = path.stat().st_mode & 0o777
        temporary = path.with_name(f".{path.name}.tmp.{os.getpid()}")
        try:
            temporary.write_text(content, encoding="utf-8")
            temporary.chmod(mode)
            os.replace(temporary, path)
        finally:
            if temporary.exists():
                temporary.unlink()

    print("\nUpdated pinned versions:")
    for result in updates:
        print(f"  {result.pin.file}: {result.pin.variable} {result.pin.version} -> {result.latest}")
    return EXIT_CHANGED


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("check", "apply"))
    parser.add_argument(
        "--root",
        type=pathlib.Path,
        default=pathlib.Path(__file__).resolve().parents[1],
        help="Repository root to scan for role version pins",
    )
    parser.add_argument("--hub-url", default="https://hub.docker.com")
    parser.add_argument("--ghcr-url", default="https://ghcr.io")
    parser.add_argument("--timeout", type=float, default=15.0)
    args = parser.parse_args(argv)

    root = args.root.resolve()
    pins = discover_pins(root)
    if not pins:
        print(f"ERROR: no pinned container images found under {root}", file=sys.stderr)
        return 1

    with progress("Checking for updates"):
        results = check_pins(pins, args.hub_url.rstrip("/"), args.ghcr_url.rstrip("/"), args.timeout)
    print_results(results)

    if args.command == "check":
        if any(result.error for result in results):
            return 1
        updates = sum(1 for result in results if result.update_available)
        if updates:
            print(f"\n{updates} image update(s) available. Run 'make update' to review and apply them.")
        else:
            print("\nAll pinned image versions are up to date.")
        return 0

    if any(result.error for result in results):
        print("ERROR: update aborted because some images could not be checked; no files were changed.", file=sys.stderr)
        return 1
    return confirm_and_apply(results)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        raise SystemExit(130)
