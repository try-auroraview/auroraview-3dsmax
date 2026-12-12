"""One caller-owned 3ds Max dock. Max retains its event loop and main window."""

import logging
from contextlib import suppress
from functools import partial
from weakref import ref

from .native import (
    disable_max_accelerators_on_focus,
    get_max_main_window,
    require_ui_thread,
    require_widget,
)


def _release(reference, *_):
    handle = reference()
    if handle is not None:
        handle._release()


class MaxDock:
    """Prepare a hidden dock before creating its native child.

    Keep the handle while the dock is open. An optional on_close(handle) owns
    content disposal. Without it, the dock closes its content itself.
    """

    def __init__(self, title, object_name, *, floating=False, on_close=None):
        self.owner = get_max_main_window()
        from qtpy import QtCore, QtWidgets

        self.qt_core = QtCore
        self.content = None
        self.closed = False
        self._on_close = on_close
        self._shortcuts = False
        reference = ref(self)

        class DockWidget(QtWidgets.QDockWidget):
            def closeEvent(self, event):
                super().closeEvent(event)
                if event.isAccepted():
                    self.setObjectName("")
                    _release(reference)

        self.widget = DockWidget(title, self.owner)
        try:
            self.widget.destroyed.connect(partial(_release, reference))
            self.widget.setObjectName(object_name)
            self.widget.setAttribute(QtCore.Qt.WA_DeleteOnClose)
            self.widget.hide()
            self.owner.addDockWidget(QtCore.Qt.RightDockWidgetArea, self.widget)
            if floating:
                self.widget.setFloating(True)
        except Exception:
            self.abort()
            raise

    def set_content(self, widget):
        """Mount one child before the first show and hand it keyboard focus."""
        require_widget(widget)
        if self.closed or self.content is not None:
            raise RuntimeError("The dock is closed or already has content.")
        self.content = widget
        self.widget.setWidget(widget)
        if not self.closed:
            self._shortcuts = True
            disable_max_accelerators_on_focus(widget)

    def close(self):
        """Request a native close. Respect a rejected close event."""
        require_ui_thread()
        if not self.closed:
            self.widget.close()

    def abort(self):
        """Roll back an incomplete mount, including failures during initial sizing."""
        require_ui_thread()
        if self.closed:
            return
        self._release()
        with suppress(RuntimeError):
            self.widget.setObjectName("")
            self.owner.removeDockWidget(self.widget)
        with suppress(RuntimeError):
            self.widget.deleteLater()

    def _release(self):
        if self.closed:
            return
        self.closed = True
        callback, self._on_close = self._on_close, None
        if self._shortcuts:
            try:
                disable_max_accelerators_on_focus(self.content, False)
            except (ImportError, RuntimeError):
                # Max or Qt may already be shutting down.
                pass
            except Exception:
                logging.getLogger(__name__).exception("3ds Max shortcut cleanup failed")
        try:
            if callback is not None:
                callback(self)
            elif self.content is not None:
                self.content.close()
        except Exception:
            logging.getLogger(__name__).exception("3ds Max dock cleanup failed")
        finally:
            self.content = None
