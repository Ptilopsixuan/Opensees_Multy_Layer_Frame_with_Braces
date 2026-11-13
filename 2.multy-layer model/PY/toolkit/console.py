"""Keep Chinese output readable when a Python entry runs without a shell launcher."""
import sys


def configure_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='backslashreplace')
