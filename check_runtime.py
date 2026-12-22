import sys,tkinter,sqlite3
if sys.version_info >= (3,11) and hasattr(sqlite3.Connection,'serialize'):
    print(sys.executable)
else:
    sys.exit(1)
