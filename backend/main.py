"""Start the package as a Hanafubuki Kardia process guest."""

import sys

sys.dont_write_bytecode = True

from hanafubuki_extension import run_guest  # noqa: E402
from protocol.backend import Backend  # noqa: E402

if __name__ == "__main__":
    run_guest(Backend())
