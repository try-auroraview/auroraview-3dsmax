"""Verify public ownership queries without a DCC or a live SDK."""

import os
import unittest
from unittest.mock import Mock, call, patch

import auroraview_3dsmax as max_host

with patch.dict(os.environ, AURORAVIEW_DISABLE_WARMUP="1"):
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

    def test_lookup_failure_propagates_before_registration(self):
        hosts = Mock(spec_set=["get_entry", "register"])
        hosts.get_entry.side_effect = AttributeError("lookup failed")
        with patch("auroraview.adapter.get_host_registry", return_value=hosts):
            with self.assertRaisesRegex(AttributeError, "lookup failed"):
                max_host.register()
        hosts.register.assert_not_called()

    def test_malformed_entry_cannot_be_used_for_registration(self):
        hosts = Mock(spec_set=["get_entry", "register"])
        hosts.get_entry.return_value = (AdapterPriority.MAX, CoreMax, "other")
        with patch("auroraview.adapter.get_host_registry", return_value=hosts):
            with self.assertRaisesRegex(RuntimeError, "Unexpected Core host entry"):
                max_host.register()
        hosts.register.assert_not_called()

    def test_malformed_alias_entry_cannot_be_used_for_registration(self):
        hosts = Mock(spec_set=["get_entry", "names", "register"])
        hosts.names.return_value = ["studio"]
        hosts.get_entry.return_value = ("unexpected",)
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
