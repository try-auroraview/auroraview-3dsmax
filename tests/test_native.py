"""Real Core host contract and asset URLs with simulated Qt / Max objects."""

import os
import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

import auroraview_3dsmax as adapter

with patch.dict(os.environ, AURORAVIEW_DISABLE_WARMUP="1"):
    import auroraview
    from auroraview.integration import qt


class Widget:
    def __init__(self):
        self.thread = Mock(return_value=threading.main_thread())
        self.setProperty = Mock()
        self.close = Mock()
        self.layout = Mock()
        self.show = Mock()
        self.bind_api = Mock()
        self.bind_call = Mock()


class MainWindow(Widget):
    def __init__(self):
        super().__init__()
        self.addDockWidget = Mock()
        self.removeDockWidget = Mock()


class DockWidget(Widget):
    def __init__(self, title, owner):
        super().__init__()
        self.destroyed = Mock()
        self.setAttribute = Mock()
        self.setObjectName = Mock()
        self.hide = Mock()
        self.setFloating = Mock()
        self.setWidget = Mock()
        self.deleteLater = Mock()
        self.close.side_effect = lambda: self.closeEvent(SimpleNamespace(isAccepted=lambda: True))

    def closeEvent(self, event):
        pass

    def destroy(self):
        self.destroyed.connect.call_args[0][0](self)


class NativeTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.directory = Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        self.owner = MainWindow()
        self.qtmax = SimpleNamespace(GetQMaxMainWindow=Mock(return_value=self.owner))
        self.hwnd = Mock(return_value=73)
        runtime = SimpleNamespace(windows=SimpleNamespace(getMAXHWND=self.hwnd))
        core = SimpleNamespace(
            Qt=SimpleNamespace(WA_DeleteOnClose=1, RightDockWidgetArea=2),
            QThread=SimpleNamespace(currentThread=threading.current_thread),
            QCoreApplication=SimpleNamespace(instance=lambda: self.owner),
        )
        widgets = SimpleNamespace(QWidget=Widget, QMainWindow=MainWindow, QDockWidget=DockWidget)
        stack.enter_context(
            patch.dict(
                sys.modules,
                {
                    "qtpy": SimpleNamespace(QtCore=core, QtWidgets=widgets),
                    "qtpy.QtCore": core,
                    "qtpy.QtWidgets": widgets,
                    "qtmax": self.qtmax,
                    "pymxs": SimpleNamespace(runtime=runtime),
                },
            )
        )
        self.view = Widget()
        self.create = stack.enter_context(
            patch.object(auroraview, "QtWebView", return_value=self.view)
        )
        stack.callback(adapter.unregister)

    def test_main_window_and_handle_never_follow_another_window(self):
        self.assertIs(adapter.get_max_main_window(), self.owner)
        self.assertEqual(adapter.MaxHostAdapter().info().parent_handle, 73)
        self.hwnd.return_value = 0
        self.assertIsNone(adapter.MaxHostAdapter().parent_handle())
        with self.assertRaisesRegex(RuntimeError, "native main window"):
            adapter.get_max_window_handle()
        self.qtmax.GetQMaxMainWindow.return_value = None
        with self.assertRaisesRegex(RuntimeError, "main window"):
            adapter.get_max_main_window()

    def test_qt_thread_and_parent_affinity_are_checked_before_construction(self):
        parent = Widget()
        parent.thread.return_value = object()
        with self.assertRaisesRegex(RuntimeError, "another Qt thread"):
            adapter.create_frontend(parent=parent, html="test")
        self.owner.thread.return_value = object()
        with self.assertRaisesRegex(RuntimeError, "UI thread"):
            adapter.get_max_main_window()
        self.qtmax.GetQMaxMainWindow.assert_not_called()
        self.create.assert_not_called()

    def test_verified_entry_maps_to_core_constructor_without_factory_only_options(self):
        entry = self.directory / "panel #1.html"
        entry.touch()
        parent = Widget()
        profile = self.directory / "profile"
        view = adapter.create_frontend(
            parent=parent,
            frontend=entry,
            data_directory=profile,
            embed_mode="child",
            debug=False,
            allow_file_protocol=False,
            context_menu=False,
            allow_new_window=False,
            capture_file_drop=False,
        )
        self.assertIs(view, self.view)
        self.create.assert_called_once_with(
            parent=parent,
            url="https://auroraview.localhost/panel%20%231.html",
            asset_root=str(self.directory),
            data_directory=str(profile),
            embed_mode="child",
            dev_tools=False,
            allow_file_protocol=False,
            context_menu=False,
            allow_new_window=False,
            capture_file_drop=False,
        )
        view.show.assert_not_called()
        view.bind_api.assert_not_called()
        view.bind_call.assert_not_called()

    def test_source_validation_and_bind_failure(self):
        parent = Widget()
        for options in (
            {},
            {"frontend": self.directory},
            {"url": "a", "html": "b"},
            {"html": "x", "mode": "child"},
            {"html": "x", "window_api": False},
            {"html": "x", "embed_mode": "owner"},
            {"html": "x", "bindings": {"": 1}},
        ):
            with self.subTest(options=options), self.assertRaises((TypeError, ValueError)):
                adapter.create_frontend(parent=parent, **options)
        self.create.assert_not_called()
        (self.directory / "index.html").touch()
        api, ping = object(), Mock()
        self.view.bind_call.side_effect = RuntimeError("bind failed")
        with self.assertRaisesRegex(RuntimeError, "bind failed"):
            adapter.create_frontend(
                parent=parent, frontend=self.directory, api=api, bindings={"ping": ping}
            )
        self.view.bind_api.assert_called_once_with(api)
        self.view.close.assert_called_once_with()

    def test_embed_uses_core_helper_and_releases_view_on_mount_failure(self):
        parent = Widget()
        with patch.object(
            qt, "embed_in_widget", create=True, side_effect=RuntimeError("mount")
        ) as mount:
            with self.assertRaisesRegex(RuntimeError, "mount"):
                adapter.embed_frontend(parent, html="test")
        mount.assert_called_once_with(parent, webview=self.view)
        self.view.close.assert_called_once_with()
        parent.close.assert_not_called()

    def test_embed_in_existing_layout_on_older_core(self):
        parent = Widget()
        with patch("auroraview.integration.qt", SimpleNamespace()):
            view = adapter.embed_frontend(parent, url="https://example.invalid")
        parent.layout.return_value.addWidget.assert_called_once_with(view)
        view.show.assert_called_once_with()
        view.setProperty.assert_called_once_with("NoMaxAccelerators", True)

    def test_max_2022_shortcut_property_native_close_and_deferred_destroy(self):
        released = Mock()
        dock = adapter.MaxDock("Tool", "testTool", floating=True, on_close=released)
        self.owner.addDockWidget.assert_called_once_with(2, dock.widget)
        dock.widget.setFloating.assert_called_once_with(True)
        dock.set_content(self.view)
        dock.widget.setWidget.assert_called_once_with(self.view)
        self.view.setProperty.assert_called_once_with("NoMaxAccelerators", True)
        dock.widget.closeEvent(SimpleNamespace(isAccepted=lambda: False))
        released.assert_not_called()
        dock.close()
        dock.close()
        dock.widget.destroy()
        self.assertTrue(dock.closed)
        self.assertEqual(
            self.view.setProperty.call_args_list,
            [call("NoMaxAccelerators", True), call("NoMaxAccelerators", False)],
        )
        released.assert_called_once_with(dock)
        self.owner.close.assert_not_called()

    def test_native_helper_and_abort_cleanup(self):
        helper = self.qtmax.DisableMaxAcceleratorsOnFocus = Mock()
        dock = adapter.MaxDock("Tool", "tool")
        dock.set_content(self.view)
        with ThreadPoolExecutor(max_workers=1) as pool:
            with self.assertRaisesRegex(RuntimeError, "UI thread"):
                pool.submit(dock.close).result()
        self.assertFalse(dock.closed)
        dock.abort()
        dock.widget.destroy()
        self.assertEqual(helper.call_args_list, [call(self.view, True), call(self.view, False)])
        self.view.setProperty.assert_not_called()
        self.view.close.assert_called_once_with()
        self.owner.removeDockWidget.assert_called_once_with(dock.widget)
        dock.widget.deleteLater.assert_called_once_with()

    def test_parent_teardown_disposes_content_once(self):
        dock = adapter.MaxDock("Tool", "tool")
        dock.set_content(self.view)
        dock.widget.destroy()
        dock.close()
        self.view.close.assert_called_once_with()
        self.owner.close.assert_not_called()

    def test_shutdown_without_qtmax_still_releases_the_content(self):
        dock = adapter.MaxDock("Tool", "tool")
        dock.set_content(self.view)
        with patch.dict(sys.modules, {"qtmax": None}):
            dock.widget.destroy()
        self.view.close.assert_called_once_with()

    def test_closing_during_attachment_never_applies_shortcuts_after_disposal(self):
        dock = adapter.MaxDock("Tool", "tool")
        dock.widget.setWidget.side_effect = lambda widget: dock.close()
        dock.set_content(self.view)
        self.assertTrue(dock.closed)
        self.view.close.assert_called_once_with()
        self.view.setProperty.assert_not_called()
