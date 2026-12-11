"""Redact credentials before notebook output reaches either Actions or an artifact."""
import os
import re
import sys
from urllib.parse import quote, quote_plus


def redact(line: str, secrets: tuple[str, ...]) -> str:
    for value in secrets:
        line = line.replace(value, "[redacted]")
    line = re.sub(r"(?i)(\bBearer\s+)[^\s\"',]+", r"\1[redacted]", line)
    line = re.sub(
        r"""(?i)(\b(?:access_token|refresh_token|client_secret|api_?key)["']?\s*[:=]\s*["']?)[^\s"',&}]+""",
        r"\1[redacted]", line,
    )
    # Prevent notebook output from being interpreted as an Actions workflow command.
    return " " + line if line.lstrip().startswith("::") else line


def main() -> None:
    values = {
        variant
        for name, value in os.environ.items()
        if value and any(part in name for part in ("TOKEN", "SECRET", "API_KEY", "OAUTH_CLIENT_ID"))
        for variant in (value, quote(value, safe=""), quote_plus(value))
        if variant
    }
    secrets = tuple(sorted(values, key=len, reverse=True))
    for line in sys.stdin:
        print(redact(line, secrets), end="", flush=True)


if __name__ == "__main__":
    main()
