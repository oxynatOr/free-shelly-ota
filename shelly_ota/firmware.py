"""Official Shelly firmware store: fw/shelly/<Device>/<version>/<Device>.zip + meta.json.

Original OTA ZIPs are kept on disk, one folder per version. Missing firmware is
downloaded via the Shelly update API. TLS is checked against Shelly's root CA, which is taken out of a package and
compared with the fingerprint in cacert.py (shelly_root), unless --insecure or --cafile says otherwise.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import ssl
import urllib.request
import zipfile
from pathlib import Path

from . import MODULE_DIR
from . import cacert
from . import ui
from .builder import OtaError, read_official_manifest, zip_layout_problems

FW_DIR = MODULE_DIR / "fw" / "shelly"
UPDATE_API = "https://updates.shelly.cloud/update/{update_id}"


_PRERELEASE_RE = re.compile(r"-(alpha|beta|rc)", re.IGNORECASE)


def is_prerelease(version: str) -> bool:
    """True for 2.2.0-beta2, alpha and rc builds. Other tags (1.8.99-plugmg3prod0) are not pre-releases."""
    return bool(_PRERELEASE_RE.search(version))


def _version_key(version: str) -> tuple:
    """Sort key: 2.1.0 < 2.2.0-beta1 < 2.2.0-beta2 < 2.2.0 < 2.2.0-prod1.

    A pre-release (alpha, beta, rc) sorts before the release it belongs to; its words and numbers are compared one
    by one (beta2 < beta10). Any other tag after the "-" sorts after the plain release (assumption: no real package
    with such a tag has been seen).
    """
    release, _, tag = version.partition("-")
    numbers = [int(p) if p.isdigit() else 0 for p in release.split(".")]
    while len(numbers) > 1 and numbers[-1] == 0:   # 1.7 and 1.7.0 are the same release
        numbers.pop()
    numbers = tuple(numbers)
    words = tuple((0, int(t)) if t.isdigit() else (1, t.lower()) for t in re.findall(r"\d+|[A-Za-z]+", tag))
    return numbers, not is_prerelease(version), words


def list_versions(device: str, fw_dir: Path = FW_DIR) -> list[str]:
    """Cached versions of a device, oldest first."""
    base = fw_dir / device
    if not base.is_dir():
        return []
    versions = [p.name for p in base.iterdir() if (p / f"{device}.zip").is_file()]
    return sorted(versions, key=_version_key)


def cached_zip(device: str, version: str | None = None, fw_dir: Path = FW_DIR, prerelease: bool = False) -> Path | None:
    """Path of the cached official ZIP, or None.

    Without a version it is the newest stable one (a pre-release such as 2.2.0-beta1, see is_prerelease, has to be
    asked for with its version); only if nothing but pre-releases is cached, the newest of those. prerelease=True (a -beta profile)
    takes the newest pre-release instead, and None if there is none.
    """
    versions = list_versions(device, fw_dir)
    if version is None and prerelease:
        version = ([v for v in versions if is_prerelease(v)] or [None])[-1]
    elif version is None:
        stable = [v for v in versions if not is_prerelease(v)]
        version = (stable or versions or [None])[-1]
    if version is None or version not in versions:
        return None
    return fw_dir / device / version / f"{device}.zip"


def zip_for_layout(variant, version: str | None = None, fw_dir: Path = FW_DIR, prerelease: bool = False) -> Path | None:
    """The newest cached stable ZIP (prerelease=True: pre-release) whose partition table fits this layout variant; with
    `version`: that one, if it fits."""
    wanted = [version] if version else [v for v in reversed(list_versions(variant.package_name, fw_dir))
                                        if is_prerelease(v) == prerelease]
    for v in wanted:
        candidate = cached_zip(variant.package_name, v, fw_dir)
        try:
            if candidate and not zip_layout_problems(variant, candidate):
                return candidate
        except (OtaError, zipfile.BadZipFile, KeyError, OSError):
            continue
    return None


def _ssl_context(insecure: bool = False, cafile: Path | None = None) -> ssl.SSLContext:
    if insecure:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        return ctx
    if cafile:
        return _cafile_context(cafile)
    return ssl.create_default_context()


def _cafile_context(cafile: Path) -> ssl.SSLContext:
    """Trust only the CA certificates in `cafile` (not the system store).

    Python 3.13 turned VERIFY_X509_STRICT on by default, and that refuses Shelly's CA certificate: it has no CA:TRUE.
    Only that flag is cleared, only on this context; host name, chain and validity are still checked.
    """
    try:
        ctx = ssl.create_default_context(cafile=str(cafile))
    except OSError as e:  # missing file, or no PEM certificate in it
        raise OtaError(f"Cannot use --cafile {cafile}: {e}") from None
    ctx.verify_flags &= ~ssl.VERIFY_X509_STRICT
    return ctx


def _http_get(url: str, timeout: int = 60, insecure: bool = False, headers: dict | None = None,
              cafile: Path | None = None) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "ShellyOTA/1.0", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_ssl_context(insecure, cafile)) as resp:
            return resp.read()
    except OSError as e:  # URLError, ssl errors, timeouts
        hint = ""
        if "CERTIFICATE_VERIFY" in str(e):
            hint = (f" (checked against --cafile {cafile}; if Shelly has changed its CA, look for a newer version of this tool)"
                    if cafile else " (Shelly uses a private CA; retry with --cafile PEM or --insecure)")
        raise OtaError(f"Download failed for {url}: {e}{hint}") from e


def query_update_api(update_id: str, insecure: bool = False, from_version: str | None = None,
                     cafile: Path | None = None) -> dict:
    """Return the raw JSON reply of the update API.

    The server answers per installed version, which the device reports in the Shelly-Info header
    (found in the firmware: {id,mac,model,batch,app,ver,fw_id}; the server needs only app and ver).
    Without it you get the newest release (currently only a beta); with e.g. ver 1.4.4 you get the
    stable release that device would be offered (2.0.1).
    """
    headers = None
    if from_version:
        headers = {"Shelly-Info": json.dumps({"app": update_id, "ver": from_version}, separators=(",", ":"))}
    body = _http_get(UPDATE_API.format(update_id=update_id), insecure=insecure, headers=headers, cafile=cafile)
    try:
        return json.loads(body)
    except ValueError:
        raise OtaError(f"Update API returned non-JSON: {body[:200]!r}") from None


def root_file(fw_dir: Path = FW_DIR) -> Path:
    """Where Shelly's root CA is kept once it is known: fw/shelly-ca.pem, also the default output of `ota.py ca`."""
    return fw_dir.parent / "shelly-ca.pem"


def _keep_root(der: bytes, fw_dir: Path) -> Path:
    path = root_file(fw_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(cacert.to_pem(der))
    tmp.replace(path)
    return path


def known_root(fw_dir: Path = FW_DIR) -> Path | None:
    """The PEM file with Shelly's root CA: the one in fw/, else written from a cached package. None if there is neither."""
    path = root_file(fw_dir)
    if path.is_file():
        data = path.read_bytes().replace(b"\r\n", b"\n")
        der = cacert.find_root(data)
        if der is None or data != cacert.to_pem(der):   # every certificate in the file would be trusted, so it may hold only this one
            raise OtaError(f"{path} is not the root CA this tool knows (and nothing else).\n"
                           f"  Fix: delete the file, it is written again; or name it yourself with --cafile \"{path}\".")
        return path
    for package in sorted(fw_dir.glob("*/*/*.zip"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            return _keep_root(cacert.extract_from_zip(package), fw_dir)
        except (OtaError, zipfile.BadZipFile):
            continue
    return None


def _package_urls(reply) -> list[str]:
    """Every package an update API reply names, the variants under "alt" included."""
    urls = []
    for entry in reply.values() if isinstance(reply, dict) else ():
        if isinstance(entry, dict):
            if isinstance(entry.get("url"), str) and entry["url"].startswith("https://"):
                urls.append(entry["url"])
            urls += _package_urls(entry)
    return urls


def shelly_root(update_id: str, from_version: str | None = None, fw_dir: Path = FW_DIR) -> tuple[Path, dict[str, bytes]]:
    """The PEM file to check TLS against, and what had to be downloaded to get it ({url: data}, nothing of it checked by TLS).

    Shelly's servers do not send their root CA, but every package holds it. If none is at hand yet, one is downloaded without
    the TLS check, only to take the certificate out of it: its fingerprint is fixed in cacert.py, so a wrong one is not taken.
    Nothing else from that download may be used unless a reply checked with the root confirms it (see fetch).
    """
    path = known_root(fw_dir)
    if path:
        return path, {}
    ui.say("Getting Shelly's root CA out of a package first (needed once, to check the connection) ...")
    problem = "the update API names no package"
    for version in dict.fromkeys((from_version, "1.4.4")):      # some models are listed only for a device with an older version
        reply = query_update_api(update_id, True, version) if version else query_update_api(update_id, True)
        for url in _package_urls(reply)[:3]:
            data = _http_get(url, timeout=300, insecure=True)
            fw_dir.mkdir(parents=True, exist_ok=True)
            tmp = fw_dir / ".root.zip"
            try:
                tmp.write_bytes(data)
                der = cacert.extract_from_zip(tmp)
            except (OtaError, zipfile.BadZipFile) as e:
                problem = str(e)
                continue
            finally:
                tmp.unlink(missing_ok=True)
            return _keep_root(der, fw_dir), {url: data}
    raise OtaError(f"Cannot check the connection to Shelly's servers: no package with the root CA this tool knows ({problem}).\n"
                   "  Someone may be between you and Shelly, or Shelly has changed its CA: try another network, look for a newer "
                   "version of this tool, or pass the CA with --cafile PEM. --insecure downloads without any check.")


_FOLDER_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,63}")


def _folder_name(value, what: str) -> str:
    """`value` from a manifest as the name of one folder; OtaError if it could lead anywhere else (../, a drive, a path)."""
    if not isinstance(value, str) or not _FOLDER_NAME.fullmatch(value):
        raise OtaError(f"The package has an unusable {what} in its manifest: {str(value)[:80]!r}. Nothing was stored.")
    return value


def store_zip(device: str, data: bytes, source: str, api_reply: dict | None = None, fw_dir: Path = FW_DIR) -> Path:
    """Verify `data` as an official OTA ZIP for `device` and store it under its manifest version."""
    _folder_name(device, "name")
    tmp = fw_dir / device / ".incoming.zip"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_bytes(data)
    try:
        with zipfile.ZipFile(tmp) as zf:
            manifest = read_official_manifest(zf, device)
            version = _folder_name(manifest["version"], "version")
    except zipfile.BadZipFile:
        tmp.unlink()
        raise OtaError("Downloaded file is not a valid ZIP.") from None
    except OtaError:
        tmp.unlink()
        raise
    target = fw_dir / device / version / f"{device}.zip"
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp.replace(target)
    meta = {
        "device": device,
        "version": version,
        "build_id": manifest.get("build_id"),
        "source": source,
        "zip_sha256": hashlib.sha256(data).hexdigest(),
        "fetched": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "api_reply": api_reply,
    }
    (target.parent / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return target


def fetch(device: str, update_id: str, *, refresh: bool = False, version: str | None = None,
          insecure: bool = False, cafile: Path | None = None, alt: str | None = None, channel: str = "stable",
          from_version: str | None = None, fw_dir: Path = FW_DIR) -> Path:
    """Return the official ZIP, downloading it if it is not cached.

    - cached and not refresh: use the cache (version pins a specific cached version)
    - otherwise: ask the update API and download what it points to
    - channel: "stable" (default) or "beta"; a non-stable channel always asks the update API unless version is given
    - from_version: ask the update API as a device running this version would (Shelly-Info header); always asks the API
    - alt: the device is a variant listed under "alt" in the reply of its parent device (update_id is the parent's)
    - TLS is checked against Shelly's root CA (shelly_root), with cafile against the certificates in that PEM file only;
      insecure switches the check off
    """
    if (channel != "stable" or from_version) and not version:
        refresh = True  # the cache only knows what is newest, not which channel it came from
    if not refresh:
        cached = cached_zip(device, version, fw_dir)
        if cached:
            return cached
        if version:
            raise OtaError(f"Version {version} of {device} is not cached; the update API only serves the latest "
                           f"release. Put the ZIP under {fw_dir / device / version} manually.")
    if insecure:
        ui.say("WARNING: TLS certificate verification is OFF for this download.")
    unchecked: dict[str, bytes] = {}
    if not insecure and not cafile:
        cafile, unchecked = shelly_root(update_id, from_version, fw_dir)
    reply = (query_update_api(update_id, insecure, from_version, cafile=cafile) if from_version
             else query_update_api(update_id, insecure, cafile=cafile))
    # Observed reply: {"stable": {"version", "build_id", "url"}, "time": <unix>}
    if alt:
        entry = (reply.get("alt") or {}).get(alt)
        if not isinstance(entry, dict):
            raise OtaError(f"Variant {alt!r} is not listed in the update API reply of {update_id} "
                           f"(variants: {', '.join((reply.get('alt') or {}).keys()) or 'none'}).")
        reply = entry
    if channel == "stable":
        release = reply.get("stable") if isinstance(reply.get("stable"), dict) else reply
    else:
        release = reply.get(channel)
        if not isinstance(release, dict):
            offered = ", ".join(k for k, v in reply.items() if isinstance(v, dict)) or "none"
            raise OtaError(f"The update API has no {channel!r} release for {device} (offered: {offered}).")
    url = release.get("url")
    if not isinstance(url, str) or not url.startswith("https://"):
        offered = ", ".join(k for k, v in reply.items() if isinstance(v, dict))
        hint = (f" The API offers: {offered}. Use --channel {offered.split(', ')[0]}"
                + ("" if from_version else " or --from-version <installed version>") + ".") if offered else ""
        raise OtaError(f"No https 'url' in update API reply: {json.dumps(reply)[:300]}{hint}")
    api_version = release.get("version")
    if version and api_version and str(api_version) != version:
        raise OtaError(f"Update API offers {api_version}, not the requested {version}.")
    if not version and api_version and cached_zip(device, str(api_version), fw_dir):
        return cached_zip(device, str(api_version), fw_dir)  # already have the newest
    # The last URL path component is the SHA-256 of the whole ZIP.
    expected = url.rsplit("/", 1)[-1].lower()
    data = unchecked.get(url)
    if data is None or hashlib.sha256(data).hexdigest() != expected:   # the reply was checked, so its hash vouches for the bytes
        ui.say(f"Downloading {url}")
        data = _http_get(url, timeout=300, insecure=insecure, cafile=cafile)
    if re.fullmatch(r"[0-9a-f]{64}", expected) and hashlib.sha256(data).hexdigest() != expected:
        raise OtaError("Downloaded ZIP does not match the SHA-256 in its URL (corrupt or tampered).")
    path = store_zip(device, data, source=url, api_reply=reply, fw_dir=fw_dir)
    build_id = release.get("build_id")
    with zipfile.ZipFile(path) as zf:
        if build_id and json.loads(zf.read("manifest.json")).get("build_id") != build_id:
            ui.say(f"WARNING: build_id in manifest differs from update API ({build_id}).")
    return path
