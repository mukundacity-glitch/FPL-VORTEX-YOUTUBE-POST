"""Stage private design files and verified manager/media resolver locally.

Resolver from MY-FPL-DATA 99bbd5471c3224e43cb50a55d90f6d82e8aa65b6,
premium_4k design from 6d3d595d82acf27bc6a67ea3f5155efebc3155b7.
"""
import base64
import gzip
import hashlib
import json
import os
from pathlib import Path

RESOLVER_SHA = "09bb1ca11aa1fcf55990f3833dbbd4ff56344cf10765383dfc9e653d2860d1f0"


def stage(directory):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    bundle = Path(__file__).with_name("inputs.enc").read_bytes()
    key = base64.b64decode(os.environ["DAY3_PROFILE_KEY"], validate=True)
    data = AESGCM(key).decrypt(bundle[:12], bundle[12:], b"day3-v1")
    files = json.loads(gzip.decompress(data))
    root = Path(directory).resolve()
    for name, encoded in files.items():
        path = (root/name).resolve()
        if not path.is_relative_to(root):
            raise ValueError("Invalid design file path")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(base64.b64decode(encoded, validate=True))
    if hashlib.sha256((root/"topic3_inputs.py").read_bytes()).hexdigest() != RESOLVER_SHA:
        raise ValueError("Manager and media resolver mismatch")


if __name__ == "__main__":
    stage(os.environ["DAY3_DESIGN"])
