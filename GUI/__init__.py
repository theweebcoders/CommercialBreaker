"""Interface entry points loaded independently for desktop and headless use."""

from API.utils.LazyExports import make_lazy_getattr

_EXPORTS = {
    "CommercialBreaker": (".CommercialBreaker", "main"),
    "TOM": (".TOM", "main"),
    "Absolution": (".absolution", "WebServer"),
}

__all__ = list(_EXPORTS)

__getattr__ = make_lazy_getattr(_EXPORTS, __name__, globals())
