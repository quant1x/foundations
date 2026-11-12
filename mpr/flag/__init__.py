"""命令行解析: 与 Go `flag` 包同形。"""

from .flag import ErrorHandling, Flag, FlagError, FlagSet, HelpRequested, Value, unquote_usage

__all__ = [
    "ErrorHandling",
    "Flag",
    "FlagError",
    "FlagSet",
    "HelpRequested",
    "Value",
    "unquote_usage",
]
