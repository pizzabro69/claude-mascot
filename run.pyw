"""Start the mascot from source (double-click, or `pythonw run.pyw`).

Flags: --show (open the input bubble of the running instance), --ask "text",
--quit. A second start just forwards to the first instance.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mascot.app import main  # noqa: E402

sys.exit(main())
