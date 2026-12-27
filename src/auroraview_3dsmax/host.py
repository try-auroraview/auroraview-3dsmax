"""Standalone 3ds Max host adapter built on public AuroraView base classes."""

from auroraview.adapter import DispatcherBackedHostAdapter
from auroraview.adapter.hosts import QtHostAdapterMixin

from .native import get_max_window_handle, require_ui_thread


class MaxHostAdapter(QtHostAdapterMixin, DispatcherBackedHostAdapter):
    """Autodesk 3ds Max adapter keeping the ``max`` slot and UI-thread guards."""

    dispatcher_spec = "auroraview.utils.thread_dispatcher.backends.max:MaxDispatcherBackend"
    id = "max"
    display_name = "Autodesk 3ds Max"

    def detect(self):
        try:
            require_ui_thread()
        except RuntimeError:
            return False
        return super().detect()

    def parent_handle(self):
        try:
            return get_max_window_handle()
        except (ImportError, AttributeError, RuntimeError, TypeError, ValueError):
            return None

    def run_deferred(self, func, *args, **kwargs):
        # Core schedules the callback. Check the actual receiver before touching Max.
        def invoke():
            require_ui_thread()
            return func(*args, **kwargs)

        super().run_deferred(invoke)
