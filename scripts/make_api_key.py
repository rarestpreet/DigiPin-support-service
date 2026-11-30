"""Create an API key. Prints the key once, and the API_KEYS entry to put in the server's .env.

Usage: uv run python scripts/make_api_key.py <name> [requests_per_minute]
The key itself is not stored anywhere. Only its SHA-256 goes in the server configuration.
"""

from __future__ import annotations

import secrets
import sys

from digipin_api.api.security import hash_key


def main() -> None:
    if len(sys.argv) < 2 or ":" in sys.argv[1] or "," in sys.argv[1]:
        sys.exit("usage: make_api_key.py <name without : or ,> [requests_per_minute]")
    name = sys.argv[1]
    key = "dgp_" + secrets.token_urlsafe(32)
    entry = f"{name}:{hash_key(key)}"
    if len(sys.argv) > 2:
        entry += f":{int(sys.argv[2])}"
    print(f"API key (give this to the client, it cannot be recovered): {key}")
    print(f"Add to API_KEYS in the server .env (comma separated for several): {entry}")


if __name__ == "__main__":
    main()
