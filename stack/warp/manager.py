#!/usr/bin/env python3
"""Container lifecycle helper for the WARP node.

Automatic self-recycling is disabled deliberately. The previous implementation
ran `docker compose down -v` followed by `up -d --build` from inside the WARP
container, where neither a Docker socket nor the Compose project directory
exists; it ignored both failures and printed success. If invoked on a host with
Docker access, `down -v` would delete the stack's named volumes.

Stack lifecycle management belongs to the operator on the host. This helper
therefore refuses to touch Docker and exits non-zero with a clear explanation.
"""

import sys


def recreate_container() -> int:
    print(
        "manager.py: automatic container recycle is disabled. It previously ran "
        "`docker compose down -v` from inside the WARP container, which cannot "
        "work there and deletes stack volumes if run on a host with Docker access.",
        file=sys.stderr,
    )
    print(
        "Recreate the stack deliberately from the repository root with: "
        "docker compose -f stack/docker-compose.yml up -d --build",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    sys.exit(recreate_container())
