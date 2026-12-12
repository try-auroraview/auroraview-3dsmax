"""Non-probing host lookups for current Core and the supported Core 0.5.x line."""


def get_host_entry(hosts, name):
    """Read an uninstantiated spec. An empty result or a lookup failure is final."""
    try:
        lookup = hosts.get_entry
    except AttributeError:
        # A failing descriptor is not evidence that the public API is absent.
        from inspect import getattr_static

        missing = object()
        if getattr_static(hosts, "get_entry", missing) is not missing:
            raise
        entry = _core_05_entry(hosts, name)
    else:
        entry = lookup(name)

    if entry is not None and (not isinstance(entry, tuple) or len(entry) != 3 or entry[2] != name):
        raise RuntimeError("Unexpected Core host entry for {!r}.".format(name))
    return entry


def _core_05_entry(hosts, name):
    """Read the 0.5.x snapshot only. Never probe, build or mutate a candidate."""
    from auroraview import __version__

    if not __version__.startswith("0.5."):
        raise RuntimeError("Cannot inspect this Core version without HostRegistry.get_entry().")
    try:
        snapshot = hosts._registry.entries
    except AttributeError as exc:
        raise RuntimeError("Cannot inspect the Core 0.5.x host registry safely.") from exc
    if not isinstance(snapshot, (list, tuple)) or any(
        not isinstance(row, tuple) or len(row) != 3 for row in snapshot
    ):
        raise RuntimeError("Unexpected Core 0.5.x registry snapshot.")
    matches = [row for row in snapshot if row[2] == name]
    if len(matches) > 1:
        raise RuntimeError("Ambiguous Core host slot {!r}.".format(name))
    return matches[0] if matches else None
