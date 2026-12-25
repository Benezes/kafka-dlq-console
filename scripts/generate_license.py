#!/usr/bin/env python3
from __future__ import annotations

import argparse
import base64
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
    load_pem_private_key,
)

ROOT = Path(__file__).resolve().parent
DEFAULT_PRIVATE = ROOT / "keys" / "private.pem"
DEFAULT_PUBLIC = ROOT.parent / "backend" / "apps" / "licensing" / "keys" / "public_key.pem"


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def cmd_init_keys(private_path: Path, public_path: Path) -> None:
    private_path.parent.mkdir(parents=True, exist_ok=True)
    public_path.parent.mkdir(parents=True, exist_ok=True)
    key = Ed25519PrivateKey.generate()
    private_path.write_bytes(
        key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())
    )
    private_path.chmod(0o600)
    public_path.write_bytes(key.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo))
    print(f"wrote {private_path}")
    print(f"wrote {public_path}")


def cmd_issue(private_path: Path, plan: str, customer: str, days: int) -> None:
    private_key = load_pem_private_key(private_path.read_bytes(), password=None)
    if not isinstance(private_key, Ed25519PrivateKey):
        raise SystemExit("private key must be Ed25519")
    now = datetime.now(timezone.utc)
    payload = {
        "customer": customer,
        "expires_at": (now + timedelta(days=days)).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "issued_at": now.replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "plan": plan,
    }
    payload_bytes = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    signature = private_key.sign(payload_bytes)
    print(f"{b64url(payload_bytes)}.{b64url(signature)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Offline Ed25519 license utility")
    sub = parser.add_subparsers(dest="command", required=True)
    init_parser = sub.add_parser("init-keys")
    init_parser.add_argument("--private", type=Path, default=DEFAULT_PRIVATE)
    init_parser.add_argument("--public", type=Path, default=DEFAULT_PUBLIC)
    issue_parser = sub.add_parser("issue")
    issue_parser.add_argument("--private", type=Path, default=DEFAULT_PRIVATE)
    issue_parser.add_argument("--plan", choices=["team", "growth"], default="team")
    issue_parser.add_argument("--customer", default="qa")
    issue_parser.add_argument("--days", type=int, default=365)
    args = parser.parse_args()
    if args.command == "init-keys":
        cmd_init_keys(args.private, args.public)
        return
    cmd_issue(args.private, args.plan, args.customer, args.days)


if __name__ == "__main__":
    main()
