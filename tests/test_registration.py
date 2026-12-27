"""Run against Core's real registry and Max dispatcher, with no Autodesk SDK."""

import os
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from importlib import reload
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import auroraview_3dsmax as max_host

with patch.dict(os.environ, AURORAVIEW_DISABLE_WARMUP="1"):
    from auroraview.adapter import (
        AdapterPriority,
        DispatcherBackedHostAdapter,
        get_host_registry,
    )
    from auroraview.adapter.hosts import MaxHostAdapter as CoreMax
    from auroraview.utils.thread_dispatcher.backends.max import MaxDispatcherBackend


class RegistrationTests(unittest.TestCase):
    def setUp(self):
        self.hosts = get_host_registry()
        self.addCleanup(max_host.unregister)

    def entries(self):
        return [self.hosts.get_entry(name) for name in self.hosts.names()]

    def test_import_alone_is_inert_even_without_dependencies(self):
        script = """
import sys
sys.path.insert(0, sys.argv[1])
import auroraview_3dsmax as adapter
assert not adapter.unregister()
assert not set(sys.modules).intersection({
    'auroraview', 'qtpy', 'qtmax', 'pymxs', 'maya', 'hou', 'bpy', 'unreal'
})
"""
        with tempfile.TemporaryDirectory() as directory:
            subprocess.run(
                [
                    sys.executable,
                    "-I",
                    "-S",
                    "-B",
                    "-c",
                    script,
                    str(Path(max_host.__file__).resolve().parent.parent),
                ],
                check=True,
                cwd=directory,
            )

    def test_only_max_slot_changes_and_unload_restores_core(self):
        before = self.entries()
        with patch.dict(sys.modules, {"pymxs": SimpleNamespace()}):
            self.assertIs(type(self.hosts.detect(env_override="max").value), CoreMax)
            max_host.register()
            max_host.register()
            self.assertEqual(self.hosts.names().count("max"), 1)
            after = self.entries()
            self.assertEqual(
                [row for row in before if row[2] != "max"],
                [row for row in after if row[2] != "max"],
            )
            self.assertIn((AdapterPriority.MAX, max_host.MaxHostAdapter, "max"), after)
            selected = self.hosts.detect(env_override="max").value
            self.assertIs(type(selected), max_host.MaxHostAdapter)
            self.assertIsInstance(selected, DispatcherBackedHostAdapter)
            self.assertNotIsInstance(selected, CoreMax)
            self.assertEqual(selected.id, "max")
            self.assertEqual(selected.display_name, "Autodesk 3ds Max")
            self.assertEqual(selected.capabilities(), CoreMax().capabilities())
            self.assertIs(max_host.MaxDispatcherBackend, MaxDispatcherBackend)
            self.assertEqual(selected.dispatcher_backend(), "MaxDispatcherBackend")
            from qtpy.QtCore import QCoreApplication

            app = QCoreApplication.instance() or QCoreApplication([])
            callback = Mock()
            selected.run_deferred(callback, 42)
            callback.assert_not_called()
            app.processEvents()
            callback.assert_called_once_with(42)
        self.assertTrue(max_host.unregister())
        self.assertFalse(max_host.unregister())
        self.assertEqual(self.entries(), before)

    def test_reloaded_host_class_restores_the_original_slot(self):
        original = self.entries()
        max_host.register()
        first = max_host.MaxHostAdapter
        host = reload(sys.modules[first.__module__])
        self.assertIsNot(host.MaxHostAdapter, first)
        max_host.register()
        self.assertIn((AdapterPriority.MAX, host.MaxHostAdapter, "max"), self.entries())
        self.assertTrue(max_host.unregister())
        self.assertEqual(self.entries(), original)

    def test_unload_preserves_a_later_owner(self):
        class OtherMax(CoreMax):
            pass

        self.addCleanup(self.hosts.register, CoreMax, AdapterPriority.MAX, "max")
        max_host.register()
        self.hosts.register(OtherMax, priority=197, name="max")
        with self.assertRaisesRegex(RuntimeError, "another owner"):
            max_host.register()
        self.assertFalse(max_host.unregister())
        self.assertIn((197, OtherMax, "max"), self.entries())

    def test_refuse_foreign_max_and_custom_priority_without_probing(self):
        self.addCleanup(self.hosts.register, CoreMax, AdapterPriority.MAX, "max")
        factory = Mock(side_effect=AssertionError("unexpected host probe"))
        for spec, priority in (
            (factory, AdapterPriority.MAX),
            ("studio.plugin:StudioMax", AdapterPriority.MAX),
            (CoreMax, 197),
        ):
            with self.subTest(spec=spec):
                self.hosts.register(spec, priority=priority, name="max")
                before = self.entries()
                with self.assertRaisesRegex(RuntimeError, "another owner"):
                    max_host.register()
                self.assertFalse(max_host.unregister())
                self.assertEqual(self.entries(), before)
        factory.assert_not_called()

    def test_unload_respects_changed_priority_even_for_our_class(self):
        self.addCleanup(self.hosts.register, CoreMax, AdapterPriority.MAX, "max")
        max_host.register()
        self.hosts.register(max_host.MaxHostAdapter, priority=197, name="max")
        self.assertFalse(max_host.unregister())
        self.assertEqual(self.hosts.get_entry("max"), (197, max_host.MaxHostAdapter, "max"))

    def test_does_not_rename_an_existing_alias(self):
        self.addCleanup(self.hosts.unregister, "studio")
        self.hosts.register(max_host.MaxHostAdapter, priority=197, name="studio")
        before = self.entries()
        with self.assertRaisesRegex(RuntimeError, "already registered"):
            max_host.register()
        self.assertEqual(self.entries(), before)

    def test_initially_empty_slot_is_removed_after_reload_and_unload(self):
        self.addCleanup(self.hosts.register, CoreMax, AdapterPriority.MAX, "max")
        self.hosts.unregister("max")
        max_host.register()
        reload(sys.modules[max_host.MaxHostAdapter.__module__])
        max_host.register()
        self.assertIs(self.hosts.get_entry("max")[1], max_host.MaxHostAdapter)
        self.assertTrue(max_host.unregister())
        self.assertIsNone(self.hosts.get_entry("max"))

    def test_unload_cannot_rename_a_new_alias_for_the_original_spec(self):
        max_host.register()
        self.hosts.register(CoreMax, priority=197, name="studio")
        try:
            before = self.entries()
            with self.assertRaisesRegex(RuntimeError, "already registered"):
                max_host.unregister()
            self.assertEqual(self.entries(), before)
        finally:
            self.hosts.unregister("studio")
        self.assertTrue(max_host.unregister())

    def test_no_sdk_is_not_a_detected_host(self):
        with patch.dict(sys.modules, {"pymxs": None, "qtmax": None}):
            max_host.register()
            host = max_host.MaxHostAdapter()
            self.assertFalse(host.detect())
            self.assertIsNone(host.parent_handle())

    def test_worker_rejected_before_sdk_use_or_registry_mutation(self):
        before = self.entries()
        getter = Mock()
        with patch.dict(sys.modules, {"qtmax": SimpleNamespace(GetQMaxMainWindow=getter)}):
            with ThreadPoolExecutor(max_workers=1) as pool:
                host = max_host.MaxHostAdapter()
                for fn in (
                    max_host.register,
                    max_host.get_max_main_window,
                    max_host.get_max_window_handle,
                    lambda: max_host.create_frontend(parent=None, html="test"),
                ):
                    with self.assertRaisesRegex(RuntimeError, "UI thread"):
                        pool.submit(fn).result()
                self.assertIsNone(pool.submit(host.parent_handle).result())
                self.assertFalse(pool.submit(host.detect).result())
                callback = Mock()
                with patch.object(MaxDispatcherBackend, "run_deferred", lambda _, f: f()):
                    with self.assertRaisesRegex(RuntimeError, "UI thread"):
                        pool.submit(host.run_deferred, callback).result()
                callback.assert_not_called()
        getter.assert_not_called()
        self.assertEqual(self.entries(), before)
