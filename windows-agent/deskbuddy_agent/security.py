"""TLS-certificaat, pairing-codes en device-tokens."""
from __future__ import annotations

import datetime
import hashlib
import hmac
import os
import secrets
import ssl
import threading
import time
from typing import Optional, Tuple

from .config import data_dir


def ensure_certificate() -> Tuple[str, str, str]:
    """Maakt (eenmalig) een self-signed certificaat. Geeft (cert, key, sha256-fingerprint)."""
    cert_path = os.path.join(data_dir(), "agent_cert.pem")
    key_path = os.path.join(data_dir(), "agent_key.pem")
    if not (os.path.isfile(cert_path) and os.path.isfile(key_path)):
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.x509.oid import NameOID

        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "DeskBuddy Agent")])
        now = datetime.datetime.now(datetime.timezone.utc)
        cert = (x509.CertificateBuilder()
                .subject_name(name).issuer_name(name)
                .public_key(key.public_key())
                .serial_number(x509.random_serial_number())
                .not_valid_before(now - datetime.timedelta(days=1))
                .not_valid_after(now + datetime.timedelta(days=3650))
                .add_extension(x509.SubjectAlternativeName([x509.DNSName("deskbuddy.local")]), critical=False)
                .sign(key, hashes.SHA256()))
        with open(key_path, "wb") as f:
            f.write(key.private_bytes(serialization.Encoding.PEM,
                                      serialization.PrivateFormat.TraditionalOpenSSL,
                                      serialization.NoEncryption()))
        with open(cert_path, "wb") as f:
            f.write(cert.public_bytes(serialization.Encoding.PEM))
    return cert_path, key_path, cert_fingerprint(cert_path)


def cert_fingerprint(cert_path: str) -> str:
    with open(cert_path, "r", encoding="ascii") as f:
        der = ssl.PEM_cert_to_DER_cert(f.read())
    return hashlib.sha256(der).hexdigest().upper()


def ssl_context(cert_path: str, key_path: str) -> ssl.SSLContext:
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(cert_path, key_path)
    return ctx


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_token() -> str:
    return secrets.token_urlsafe(32)


class PairingCode:
    """6-cijferige koppelcode die elke 10 minuten (en na gebruik) ververst.
    Na 5 foute pogingen wordt koppelen 60 seconden geblokkeerd."""

    LIFETIME = 600

    def __init__(self):
        self._lock = threading.Lock()
        self._code = ""
        self._created = 0.0
        self._fails = 0
        self._locked_until = 0.0
        self.rotate()

    def rotate(self) -> None:
        with self._lock:
            self._code = "%06d" % secrets.randbelow(1000000)
            self._created = time.time()

    @property
    def code(self) -> str:
        with self._lock:
            expired = time.time() - self._created > self.LIFETIME
        if expired:
            self.rotate()
        with self._lock:
            return self._code

    def seconds_left(self) -> int:
        return max(0, int(self.LIFETIME - (time.time() - self._created)))

    def verify(self, attempt: str) -> Tuple[bool, Optional[str]]:
        current = self.code
        with self._lock:
            if time.time() < self._locked_until:
                return False, "Te veel foute pogingen. Wacht een minuut."
            if hmac.compare_digest(str(attempt).strip(), current):
                self._fails = 0
                ok = True
            else:
                self._fails += 1
                if self._fails >= 5:
                    self._locked_until = time.time() + 60
                    self._fails = 0
                ok = False
        if ok:
            self.rotate()
            return True, None
        return False, "Onjuiste koppelcode."
