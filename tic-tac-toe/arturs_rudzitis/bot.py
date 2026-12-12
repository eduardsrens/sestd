"""Tournament entry point for Arturs Rudzitis's bot."""

import importlib.util
from pathlib import Path

_implementation_path = Path(__file__).with_name("ar_test1.py")
_spec = importlib.util.spec_from_file_location("_ar_test1", _implementation_path)
if _spec is None or _spec.loader is None:
    raise ImportError(f"Cannot load bot implementation from {_implementation_path}")

_implementation = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_implementation)

BOT_NAME = _implementation.BOT_NAME
get_move = _implementation.get_move
