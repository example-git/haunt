#!/usr/bin/env python3
"""Supply an issuer to the bundle under test. The container has only loopback."""
import secrets
import signal
import sys

if sys.argv[1:] != ["tunnel", "--no-autoupdate", "--metrics", "127.0.0.1:20241",
                    "--url", "http://127.0.0.1:8090"]:
    sys.exit("Unexpected Quick Tunnel invocation")
print(f"https://fixture-{secrets.token_hex(12)}.trycloudflare.com", flush=True)
signal.pause()
