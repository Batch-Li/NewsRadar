"""Native entry point for Windows and macOS."""

import sys

from desktop.app import main

if __name__ == "__main__":
    main(smoke="--smoke-test" in sys.argv)
