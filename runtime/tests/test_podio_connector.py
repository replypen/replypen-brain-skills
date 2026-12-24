"""Podio connector: broker-only, one app, reads only. No network: HTTP is mocked with ``responses``."""

import io
import json
import os
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import responses
import yaml

from lib import api
from lib.connectors import podio

BROKER = "http://rc-broker.internal/podio/"
APP = 300


def item(i, **values):
    return {"item_id": i, "title": f"Item {i}", "fields": [
        {"external_id": k, "type": t, "values": v} for k, (t, v) in values.items()]}


class Podio(unittest.TestCase):
    def setUp(self):
        api.MANIFESTS.clear()
        api._YAML_LOADED_KEYS.clear()
        patcher = mock.patch.dict(os.environ, {"RC_API_BROKERED_KEYS": "podio"})
        patcher.start()
        self.addCleanup(patcher.stop)

    def add(self, method, fragment, body, **kw):
        import re
        # lib.api sends the vendor URL percent-encoded behind the broker's __url/ prefix.
        responses.add(method, re.compile(re.escape(BROKER) + ".*" + fragment), json=body, **kw)

    def test_manifest_never_exposes_the_token(self):
        raw = yaml.safe_load((Path(podio.__file__).parent / "manifest.yaml").read_text())
        self.assertEqual(raw["credential_exposure"], "broker")
        m = podio._client().manifest
        self.assertTrue(m.brokered)
        self.assertEqual(m.allowed_post_paths, ("/item/app/*/filter",))

    def test_no_connection_is_an_error_not_an_anonymous_call(self):
        with mock.patch.object(podio.api, "client", return_value=api.Client(manifest=api.Manifest(
                key="podio", base_url="https://api.podio.com", auth=api.Auth(strategy="none")))):
            with self.assertRaisesRegex(RuntimeError, "not connected"):
                podio.items(APP)

    @responses.activate
    def test_items_page_until_podios_own_count(self):
        self.add("POST", "filter", {"filtered": 101, "items": [item(i) for i in range(100)]})
        self.add("POST", "filter", {"filtered": 101, "items": [item(100)]})
        got = podio.items(APP, {"state": [1]})
        self.assertEqual((len(got["items"]), got["total"], got["incomplete"]), (101, 101, False))
        self.assertEqual([json.loads(c.request.body)["offset"] for c in responses.calls], [0, 100])
        self.assertNotIn("Authorization", responses.calls[0].request.headers)

    @responses.activate
    def test_a_limit_below_the_count_reads_incomplete(self):
        self.add("POST", "filter", {"filtered": 5, "items": [item(1), item(2)]})
        got = podio.items(APP, limit=2)
        self.assertTrue(got["incomplete"])

    @responses.activate
    def test_search_resolves_file_and_comment_hits_to_their_item(self):
        self.add("GET", "search", {"results": [
            {"type": "file", "id": 9, "item": {"item_id": 1}}, {"type": "item", "id": 2}, {"type": "item", "id": 1}]})
        self.assertEqual(podio.search(APP, "jane@example.com"), [1, 2])

    def test_writes_and_other_posts_are_refused_before_the_wire(self):
        client = podio._client()
        for method, path in (("POST", "/item/app/300/"), ("PUT", "/item/1"), ("DELETE", "/item/1"), ("POST", "/oauth/token")):
            with self.assertRaises(api.MethodPolicyError):
                client.request(method, path, json={})

    def test_value(self):
        for field, want in (
            ({"type": "date", "values": [{"start": "2027-05-01 00:00:00", "end": "2027-05-03 00:00:00"}]},
             {"start": "2027-05-01", "end": "2027-05-03"}),
            ({"type": "category", "values": [{"value": {"text": "A"}}, {"value": {"text": "B"}}]}, ["A", "B"]),
            ({"type": "app", "values": [{"value": {"title": "Jane"}}]}, "Jane"),
            ({"type": "text", "values": []}, None),
        ):
            self.assertEqual(podio.value(field), want)

    @responses.activate
    def test_cli_search_in_a_linked_app_prints_ids(self):
        self.add("GET", "search", {"results": [{"type": "item", "id": 5}]})
        self.add("POST", "filter", {"error": "outside the allowlist"}, status=403)
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(podio.main(["--app-id", "77", "search", "jane"]), 0)
        self.assertIn("5", out.getvalue())

    @responses.activate
    def test_cli_items(self):
        self.add("POST", "filter", {"filtered": 1, "items": [item(7, state=("category", [{"value": {"text": "Open"}}]))]})
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(podio.main(["--app-id", "300", "items"]), 0)
        self.assertIn('"state": "Open"', out.getvalue())


if __name__ == "__main__":
    unittest.main()
