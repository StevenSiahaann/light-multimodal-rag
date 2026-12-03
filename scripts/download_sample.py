"""
SSRF-guarded downloader for Indonesian legal PDFs (default: Perpres 76 Tahun 2013).
Validates allowlisted hostnames, rejects private/loopback IPs, verifies %PDF- magic bytes,
and records SHA-256 integrity metadata.
"""

from __future__ import annotations

import argparse
import hashlib
import ipaddress
import json
import socket
import sys
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

DEFAULT_SAMPLE_URL = "https://peraturan.bpk.go.id/Download/262265/Perpres%2076%202013.pdf"
DEFAULT_OUTPUT_PATH = (
    Path(__file__).resolve().parent.parent / "data" / "samples" / "Perpres_76_2013.pdf"
)
ALLOWED_HOSTS = {
    "peraturan.bpk.go.id",
    "jdih.setneg.go.id",
    "peraturan.go.id",
}
MAX_BYTES = 35 * 1024 * 1024  # 35 MB safety ceiling


def validate_safe_url(url: str, allowed_hosts: set[str] = ALLOWED_HOSTS) -> None:
    parsed = urlparse(url)
    if parsed.scheme != "https":
        raise ValueError(f"Only HTTPS URLs are permitted (got {parsed.scheme!r}).")
    hostname = (parsed.hostname or "").lower()
    if hostname not in allowed_hosts:
        raise ValueError(
            f"Host {hostname!r} is not in allowlist: {sorted(allowed_hosts)}"
        )
    # Resolve DNS and block loopback / RFC1918 / link-local / metadata CIDRs (OWASP A10)
    addr_infos = socket.getaddrinfo(hostname, 443, proto=socket.IPPROTO_TCP)
    for info in addr_infos:
        ip_obj = ipaddress.ip_address(info[4][0])
        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_multicast
            or ip_obj.is_reserved
        ):
            raise ValueError(f"Resolved private/disallowed IP address: {ip_obj}")


REPO_ROOT = Path(__file__).resolve().parent.parent


def _display_rel_path(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(REPO_ROOT))
    except ValueError:
        return path.name


def download_sample_pdf(url: str, output_path: Path, force: bool = False) -> dict[str, object]:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if output_path.exists() and not force:
        raw = output_path.read_bytes()
        if raw.startswith(b"%PDF-"):
            sha256 = hashlib.sha256(raw).hexdigest()
            meta = {
                "file": _display_rel_path(output_path),
                "size_bytes": len(raw),
                "sha256": sha256,
                "source_url": url,
                "cached": True,
            }
            print(json.dumps(meta, indent=2))
            return meta

    validate_safe_url(url)
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "LightMultimodalRAG/0.1 (Indonesian Legal Research; +https://peraturan.bpk.go.id)"
        },
    )
    chunks: list[bytes] = []
    total = 0
    with urllib.request.urlopen(req, timeout=45) as resp:
        while True:
            block = resp.read(64 * 1024)
            if not block:
                break
            total += len(block)
            if total > MAX_BYTES:
                raise ValueError(f"Download exceeded {MAX_BYTES} bytes limit.")
            chunks.append(block)

    data = b"".join(chunks)
    if not data.startswith(b"%PDF-"):
        raise ValueError("Downloaded payload is not a valid PDF (%PDF- header missing).")

    output_path.write_bytes(data)
    sha256 = hashlib.sha256(data).hexdigest()
    meta = {
        "file": _display_rel_path(output_path),
        "size_bytes": len(data),
        "sha256": sha256,
        "source_url": url,
        "cached": False,
    }
    meta_path = output_path.with_suffix(".pdf.meta.json")
    meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(meta, indent=2))
    return meta


def main() -> int:
    parser = argparse.ArgumentParser(description="Download sample scanned Indonesian legal PDF")
    parser.add_argument("--url", default=DEFAULT_SAMPLE_URL, help="HTTPS PDF URL from allowlisted JDIH host")
    parser.add_argument("--out", default=str(DEFAULT_OUTPUT_PATH), help="Destination file path")
    parser.add_argument("--force", action="store_true", help="Re-download even if cached")
    args = parser.parse_args()
    try:
        download_sample_pdf(args.url, Path(args.out), force=args.force)
        return 0
    except (ValueError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
