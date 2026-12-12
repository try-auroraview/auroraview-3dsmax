"""Augment Core's existing Max contract with the native main-window handle."""

from auroraview.adapter.hosts import MaxHostAdapter as CoreMaxHostAdapter

from .native import get_max_window_handle, require_ui_thread


class MaxHostAdapter(CoreMaxHostAdapter):
    """Keep Core's metadata, detection and MaxDispatcherBackend."""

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
        # Core can fall back to a direct call without Qt. Never run user code
        # on a worker in that case. Core alone chooses how to schedule it.
        def invoke():
            require_ui_thread()
            return func(*args, **kwargs)

        super().run_deferred(invoke)
