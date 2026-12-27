"""Commercial-break components loaded only when requested."""

from API.utils.LazyExports import make_lazy_getattr

_EXPORTS = {
    "CommercialBreakerGUI": (".CommercialBreakerGUI", "CommercialBreakerGUI"),
    "CommercialBreakerLogic": (".CommercialBreakerLogic", "CommercialBreakerLogic"),
}

__all__ = list(_EXPORTS)

__getattr__ = make_lazy_getattr(_EXPORTS, __name__, globals())
