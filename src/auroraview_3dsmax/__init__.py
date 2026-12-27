"""Explicit 3ds Max integration. No host, Qt or Core import on package import."""

from .bootstrap import register, unregister
from .docking import MaxDock
from .frontend import create_frontend, embed_frontend
from .native import (
    disable_max_accelerators_on_focus,
    get_max_main_window,
    get_max_window_handle,
    require_ui_thread,
)

__version__ = "0.1.3"
__all__ = [
    "MaxDispatcherBackend",
    "MaxDock",
    "MaxHostAdapter",
    "create_frontend",
    "embed_frontend",
    "get_max_main_window",
    "get_max_window_handle",
    "register",
    "require_ui_thread",
    "disable_max_accelerators_on_focus",
    "unregister",
]


def __getattr__(name):
    if name == "MaxHostAdapter":
        from .host import MaxHostAdapter

        return MaxHostAdapter
    if name == "MaxDispatcherBackend":
        from auroraview.utils.thread_dispatcher.backends.max import MaxDispatcherBackend

        return MaxDispatcherBackend
    raise AttributeError(name)
