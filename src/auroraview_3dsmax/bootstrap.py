"""Opt in to Core's Max slot without probing or replacing other hosts."""

from .native import require_ui_thread

_previous = None


def _host_entry(hosts, name):
    entry = hosts.get_entry(name)
    if entry is not None and (not isinstance(entry, tuple) or len(entry) != 3 or entry[2] != name):
        raise RuntimeError("Unexpected Core host entry for {!r}.".format(name))
    return entry


def _matches(entry, spec):
    from auroraview.adapter import AdapterPriority

    return entry is not None and entry[0] == AdapterPriority.MAX and entry[1] is spec


def _register_max(hosts, spec, priority, *, vacant=False):
    # Core also deduplicates by spec. Reusing an aliased class would rename
    # that other slot even though register() was passed name="max".
    names = hosts.names()
    if vacant and "max" in names:
        raise RuntimeError("Core lists 'max' but its owner could not be verified.")
    for name in names:
        if name != "max":
            entry = _host_entry(hosts, name)
            if entry is not None and entry[1] is spec:
                raise RuntimeError("Max adapter is already registered under {!r}.".format(name))
    hosts.register(spec, priority=priority, name="max")


def _core_max_host_adapter():
    """Return Core's legacy built-in MaxHostAdapter when present.

    Remove this compatibility lookup once Core stops registering a default
    ``max`` slot or provides a dedicated slot-ownership API.
    """
    try:
        from auroraview.adapter.hosts import MaxHostAdapter as CoreMaxHostAdapter
    except ImportError:
        return None
    return CoreMaxHostAdapter


def register():
    """Use only a vacant slot, Core's default Max entry or our own previous class."""
    global _previous
    require_ui_thread()
    from auroraview.adapter import AdapterPriority, get_host_registry

    from .host import MaxHostAdapter

    hosts = get_host_registry()
    current = _host_entry(hosts, "max")
    if _matches(current, MaxHostAdapter):
        return
    original = current
    core_max = _core_max_host_adapter()
    if _previous is not None and _previous[0] is hosts and _matches(current, _previous[2]):
        # After a module reload preserve the owner from the initial registration.
        original = _previous[1]
    elif current is not None and (core_max is None or not _matches(current, core_max)):
        raise RuntimeError("Cannot register the Max adapter: another owner controls 'max'.")

    _register_max(hosts, MaxHostAdapter, AdapterPriority.MAX, vacant=current is None)
    _previous = (hosts, original, MaxHostAdapter)


def unregister():
    """Restore only the slot we still own. Never close another caller's views."""
    global _previous
    if _previous is None:
        return False
    require_ui_thread()
    hosts, old, installed = _previous
    if not _matches(_host_entry(hosts, "max"), installed):
        _previous = None
        return False
    if old is None:
        hosts.unregister("max")
    else:
        _register_max(hosts, old[1], old[0])
    _previous = None
    return True
