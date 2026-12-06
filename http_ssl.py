"""SSL context resolution with certifi/truststore fallback for macOS Python."""

from functools import lru_cache
import os
from pathlib import Path
import ssl


@lru_cache(maxsize=1)
def get_ssl_context() -> ssl.SSLContext:
    """Return an SSLContext that works even when system OpenSSL lacks root certs."""
    if os.getenv("SSL_CERT_FILE") or os.getenv("SSL_CERT_DIR"):
        return ssl.create_default_context()

    paths = ssl.get_default_verify_paths()
    if (paths.cafile and Path(paths.cafile).is_file()) or (paths.capath and Path(paths.capath).is_dir()):
        return ssl.create_default_context()

    try:
        import certifi
    except ImportError:
        certifi = None
    if certifi is not None:
        ca_path = certifi.where()
        if ca_path and Path(ca_path).is_file():
            return ssl.create_default_context(cafile=ca_path)

    try:
        import truststore
    except ImportError:
        truststore = None
    if truststore is not None:
        return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)

    return ssl.create_default_context()


def is_ssl_cert_error(error: BaseException | None) -> bool:
    """Return True if an exception or its wrapped reason/cause is an SSL cert failure."""
    seen: set[int] = set()
    current: BaseException | None = error
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        if isinstance(current, ssl.SSLCertVerificationError):
            return True
        reason = getattr(current, "reason", None)
        if isinstance(reason, BaseException) and id(reason) not in seen:
            current = reason
            continue
        current = current.__cause__ or current.__context__
    return False
