"""Start the mascot from source (double-click, or `pythonw run.pyw`).

Flags: --show (open the input bubble of the running instance), --ask "text",
--quit, --install-hooks / --remove-hooks (link with the Claude desktop app).
A second start just forwards to the first instance. --hook is what Claude Code
runs on its events once linked; it must stay light, so it is dispatched first.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

if "--hook" in sys.argv:
    from mascot.hook import main as hook_main  # noqa: E402
    sys.exit(hook_main())

from mascot.app import main  # noqa: E402

sys.exit(main())
