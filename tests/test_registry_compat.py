"""Exercise both Core lookup contracts without loading a DCC or building any spec."""

import os
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

import auroraview_3dsmax as max_host
from auroraview_3dsmax._compat import get_host_entry

with patch.dict(os.environ, AURORAVIEW_DISABLE_WARMUP="1"):
    import auroraview
    from auroraview.adapter import AdapterPriority
    from auroraview.adapter.hosts import MaxHostAdapter as CoreMax


class PublicLookupTests(unittest.TestCase):
    def test_public_only_registration_reuse_and_restore(self):
        # This double has no private storage or host discovery methods.
        hosts = Mock(spec_set=["get_entry", "names", "register", "unregister"])
        hosts.names.return_value = ["max"]
        original = (AdapterPriority.MAX, CoreMax, "max")
        owned = (AdapterPriority.MAX, max_host.MaxHostAdapter, "max")
        hosts.get_entry.side_effect = [original, owned, owned]
        with patch("auroraview.adapter.get_host_registry", return_value=hosts):
            try:
                max_host.register()
                max_host.register()
            finally:
                max_host.unregister()
        self.assertEqual(hosts.get_entry.call_args_list, [call("max")] * 3)
        self.assertEqual(
            hosts.register.call_args_list,
            [
                call(max_host.MaxHostAdapter, priority=AdapterPriority.MAX, name="max"),
                call(CoreMax, priority=AdapterPriority.MAX, name="max"),
            ],
        )
        hosts.unregister.assert_not_called()

    def test_empty_or_failed_public_lookup_never_falls_back(self):
        class Hosts:
            get_entry = Mock(return_value=None)

            @property
            def _registry(self):
                raise AssertionError("must not read the legacy snapshot")

        hosts = Hosts()
        self.assertIsNone(get_host_entry(hosts, "max"))
        hosts.get_entry.side_effect = AttributeError("lookup failed")
        with self.assertRaisesRegex(AttributeError, "lookup failed"):
            get_host_entry(hosts, "max")

    def test_broken_public_descriptor_is_not_a_legacy_registry(self):
        class Hosts:
            @property
            def get_entry(self):
                raise AttributeError("descriptor failed")

        with self.assertRaisesRegex(AttributeError, "descriptor failed"):
            get_host_entry(Hosts(), "max")

    def test_malformed_entry_cannot_be_used_for_registration(self):
        hosts = Mock(spec_set=["get_entry", "register"])
        hosts.get_entry.return_value = (AdapterPriority.MAX, CoreMax, "other")
        with patch("auroraview.adapter.get_host_registry", return_value=hosts):
            with self.assertRaisesRegex(RuntimeError, "Unexpected Core host entry"):
                max_host.register()
        hosts.register.assert_not_called()

    def test_unconfirmed_vacancy_cannot_replace_a_listed_slot(self):
        hosts = Mock(spec_set=["get_entry", "names", "register"])
        hosts.names.return_value = ["max"]
        hosts.get_entry.return_value = None
        with patch("auroraview.adapter.get_host_registry", return_value=hosts):
            with self.assertRaisesRegex(RuntimeError, "owner could not be verified"):
                max_host.register()
        hosts.register.assert_not_called()


class LegacyLookupTests(unittest.TestCase):
    def test_legacy_snapshot_is_read_only_and_never_probes(self):
        factory = Mock(side_effect=AssertionError("must not instantiate the spec"))
        original = (AdapterPriority.MAX, factory, "max")
        entries = [(201, "studio.plugin:Host", "studio"), original]
        before = entries.copy()
        hosts = SimpleNamespace(_registry=SimpleNamespace(entries=entries))
        with patch.object(auroraview, "__version__", "0.5.11"):
            self.assertIs(get_host_entry(hosts, "max"), original)
            self.assertIsNone(get_host_entry(hosts, "missing"))
        self.assertEqual(entries, before)
        factory.assert_not_called()

    def test_legacy_snapshot_missing_or_ambiguous_prevents_writes(self):
        entry = (AdapterPriority.MAX, CoreMax, "max")
        for registry in (
            None,
            SimpleNamespace(entries=None),
            SimpleNamespace(entries=[("unexpected",)]),
            SimpleNamespace(entries=[entry, entry]),
        ):
            with self.subTest(registry=registry):
                hosts = SimpleNamespace(_registry=registry, register=Mock())
                with patch.object(auroraview, "__version__", "0.5.11"), patch(
                    "auroraview.adapter.get_host_registry", return_value=hosts
                ):
                    with self.assertRaises(RuntimeError):
                        max_host.register()
                hosts.register.assert_not_called()

    def test_unknown_core_without_public_lookup_fails_closed(self):
        hosts = SimpleNamespace(_registry=SimpleNamespace(entries=[]))
        for version in ("0.1.0.dev", "0.6.0"):
            with self.subTest(version=version), patch.object(auroraview, "__version__", version):
                with self.assertRaisesRegex(RuntimeError, "get_entry"):
                    get_host_entry(hosts, "max")
