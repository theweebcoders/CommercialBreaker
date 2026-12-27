"""Shared utilities exposed lazily so independent helpers stay independent."""

from .LazyExports import make_lazy_getattr

_EXPORTS = {
    "FlagManager": (".FlagManager", "FlagManager"),
    "MessageBroker": (".MessageBroker", "MessageBroker"),
    "get_message_broker": (".MessageBroker", "get_message_broker"),
    "DatabaseManager": (".DatabaseManager", "DatabaseManager"),
    "get_db_manager": (".DatabaseManager", "get_db_manager"),
}

__all__ = list(_EXPORTS)

__getattr__ = make_lazy_getattr(_EXPORTS, __name__, globals())
