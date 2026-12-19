"""专业版授权码：RSA 签名（仅用标准库），离线校验，不联网。

授权码格式：QDT1.<base64url(payload JSON)>.<base64url(签名)>
查找顺序：环境变量 QIDIAN_DT_LICENSE → QIDIAN_DT_LICENSE_FILE 指向的文件 → 当前目录 license.key。
私钥只保存在签发方本机，绝不随安装包分发。
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

PREFIX = "QDT1"
_DOMAIN = b"qidian-dt-license-v1|"
_SHA256_DIGEST_INFO = bytes.fromhex("3031300d060960864801650304020105000420")


class LicenseError(Exception):
    pass


@dataclass(frozen=True)
class PublicKey:
    n: int
    e: int


@dataclass(frozen=True)
class PrivateKey:
    n: int
    e: int
    d: int


def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64d(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _encode_message(payload_raw: bytes, n: int) -> int:
    k = (n.bit_length() + 7) // 8
    t = _SHA256_DIGEST_INFO + hashlib.sha256(_DOMAIN + payload_raw).digest()
    if k < len(t) + 11:
        raise LicenseError("RSA key too small")
    em = b"\x00\x01" + b"\xff" * (k - len(t) - 3) + b"\x00" + t
    return int.from_bytes(em, "big")


def _is_probable_prime(n: int, rounds: int = 40) -> bool:
    if n < 2:
        return False
    for p in (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37):
        if n % p == 0:
            return n == p
    d, s = n - 1, 0
    while d % 2 == 0:
        d //= 2
        s += 1
    for _ in range(rounds):
        x = pow(secrets.randbelow(n - 3) + 2, d, n)
        if x in (1, n - 1):
            continue
        for _ in range(s - 1):
            x = pow(x, 2, n)
            if x == n - 1:
                break
        else:
            return False
    return True


def _random_prime(bits: int) -> int:
    while True:
        candidate = secrets.randbits(bits) | (1 << (bits - 1)) | 1
        if _is_probable_prime(candidate):
            return candidate


def generate_keypair(bits: int = 2048) -> PrivateKey:
    e = 65537
    while True:
        p, q = _random_prime(bits // 2), _random_prime(bits // 2)
        phi = (p - 1) * (q - 1)
        if p != q and phi % e != 0:
            return PrivateKey(n=p * q, e=e, d=pow(e, -1, phi))


def sign_license(payload: dict[str, Any], key: PrivateKey) -> str:
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    sig = pow(_encode_message(raw, key.n), key.d, key.n)
    k = (key.n.bit_length() + 7) // 8
    return f"{PREFIX}.{_b64e(raw)}.{_b64e(sig.to_bytes(k, 'big'))}"


def default_public_key() -> PublicKey:
    from .license_pubkey import E, N

    return PublicKey(n=N, e=E)


def verify_license(token: str, pub: PublicKey | None = None, today: date | None = None) -> dict[str, Any]:
    pub = pub or default_public_key()
    parts = token.strip().split(".")
    if len(parts) != 3 or parts[0] != PREFIX:
        raise LicenseError("授权码格式不正确")
    try:
        raw, sig = _b64d(parts[1]), int.from_bytes(_b64d(parts[2]), "big")
    except ValueError as exc:
        raise LicenseError("授权码格式不正确") from exc
    if sig >= pub.n or pow(sig, pub.e, pub.n) != _encode_message(raw, pub.n):
        raise LicenseError("授权码签名无效")
    payload = json.loads(raw.decode("utf-8"))
    if payload.get("edition") != "pro":
        raise LicenseError("授权码不是专业版授权")
    expires = payload.get("expires")
    if expires and (today or date.today()) > date.fromisoformat(expires):
        raise LicenseError(f"授权码已于 {expires} 过期")
    return payload


def load_license_token() -> str:
    token = os.environ.get("QIDIAN_DT_LICENSE", "").strip()
    if token:
        return token
    file_env = os.environ.get("QIDIAN_DT_LICENSE_FILE", "").strip()
    path = Path(file_env).expanduser() if file_env else Path.cwd() / "license.key"
    if path.is_file():
        return path.read_text(encoding="utf-8").strip()
    raise LicenseError(
        "未找到专业版授权码（请将 license.key 放到安装目录，或设置 QIDIAN_DT_LICENSE）。"
        "购买授权请加微信 alaskathunder。"
    )
