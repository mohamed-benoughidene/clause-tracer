"""Run the shell: `python -m clause_tracer_shell`."""

import os
import sys

from clause_tracer_shell.app import main

if __name__ == "__main__":
    code = main()
    # pywebview can leave a helper thread that waits on a window that is gone, and a normal
    # exit would wait for it. The engine is closed by now, so leave at once.
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)
