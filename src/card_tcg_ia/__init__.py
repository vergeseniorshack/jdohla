# free signals: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("card-tcg-ia")
except PackageNotFoundError:  # pragma: no cover
    __version__ = "0.2.0a1"