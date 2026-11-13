"""Windowless launcher used by autostart when running from source.

``pythonw.exe run_keypulse.pyw`` starts KeyPulse without a console window.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.main import main  # noqa: E402

raise SystemExit(main())
