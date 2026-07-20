"""Entry script (used both to run from source and as the PyInstaller target)."""
import sys

from odoo_companion_win.app_main import main

if __name__ == "__main__":
    sys.exit(main())
