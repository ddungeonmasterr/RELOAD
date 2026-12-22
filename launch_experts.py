"""Open the native PySide6 expert assessment module."""
import sys
from main import main

if __name__ == '__main__':
    if '--experts' not in sys.argv:
        sys.argv.append('--experts')
    raise SystemExit(main())
