"""3ds Max window and shortcut ownership. Never create a Qt application."""

import threading


def require_ui_thread():
    """Reject workers before any SDK import, then verify the Qt application thread."""
    if threading.current_thread() is not threading.main_thread():
        raise RuntimeError("Call this operation on the 3ds Max UI thread.")

    from auroraview.utils.thread_dispatcher.backends.max import MaxDispatcherBackend

    if not MaxDispatcherBackend().is_main_thread():
        raise RuntimeError("Call this operation on the 3ds Max UI thread.")


def require_widget(widget):
    """Reject foreign bindings and stale Qt wrappers before native operations."""
    require_ui_thread()
    from qtpy import QtCore, QtWidgets

    if not isinstance(widget, QtWidgets.QWidget):
        raise TypeError("Expected a QWidget from the Qt binding used by 3ds Max.")
    if widget.thread() != QtCore.QThread.currentThread():
        raise RuntimeError("The widget belongs to another Qt thread.")


def get_max_main_window():
    """Return the interactive editor's own QMainWindow, never a foreground guess."""
    require_ui_thread()
    try:
        import qtmax
        from qtpy import QtWidgets
    except ImportError as exc:
        raise RuntimeError("An interactive 3ds Max Qt session is required.") from exc

    owner = qtmax.GetQMaxMainWindow()
    if not isinstance(owner, QtWidgets.QMainWindow):
        raise RuntimeError("3ds Max has no interactive Qt main window.")
    require_widget(owner)
    return owner


def get_max_window_handle():
    """Read the native main HWND from the current Max process."""
    require_ui_thread()
    from pymxs import runtime

    hwnd = int(runtime.windows.getMAXHWND() or 0)
    if hwnd <= 0:
        raise RuntimeError("3ds Max has no native main window.")
    return hwnd


def disable_max_accelerators_on_focus(widget, disable=True):
    """Let the focused widget consume shortcuts without changing global settings."""
    require_widget(widget)
    import qtmax

    helper = getattr(qtmax, "DisableMaxAcceleratorsOnFocus", None)
    if callable(helper):
        helper(widget, disable)
    else:
        # Max 2022 supports this native property without exposing the helper.
        widget.setProperty("NoMaxAccelerators", disable)
