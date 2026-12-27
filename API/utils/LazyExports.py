"""Build lazy package exports without eager interface imports.

Utility modules must stay importable before user configuration exists, and
importing one interface must not eagerly pull in the others.
"""

from importlib import import_module


def make_lazy_getattr(export_table, module_name, module_globals):
    """Return a module ``__getattr__`` backed by *export_table*."""

    def __getattr__(name):
        target = export_table.get(name)
        if target is None:
            raise AttributeError(f"module {module_name!r} has no attribute {name!r}")
        relative_module_name, attribute_name = target
        value = getattr(
            import_module(relative_module_name, module_name), attribute_name
        )
        module_globals[name] = value
        return value

    return __getattr__
