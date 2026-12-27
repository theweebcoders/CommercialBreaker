"""Public API surface with lazy orchestrator loading.

Utility modules must remain importable before user configuration exists. The
LogicController is loaded only when an interface explicitly asks for it,
rather than as a side effect of importing ``API.utils``.
"""

from .utils.LazyExports import make_lazy_getattr

_EXPORTS = {
    "LogicController": (".FrontEndLogic", "LogicController"),
}

__all__ = ["LogicController"]

__getattr__ = make_lazy_getattr(_EXPORTS, __name__, globals())
