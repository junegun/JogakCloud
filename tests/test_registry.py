"""Registry tests use byte-for-byte in-memory HTTP responses, never Docker Hub."""

import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.request import Request

from jogak import registry as reg


def encode(obj):
    return json.dumps(obj).encode("utf-8")


def describe(data):
    return {"digest": "sha256:" + hashlib.sha256(data).hexdigest(), "size": len(data)}


def response(data, **headers):
    src = io.BytesIO(data)
    src.headers = headers
    return src


class RegistryTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cache = Path(tmp.name) / "cache"
        patch = mock.patch.object(reg._OPENER, "open")
        self.addCleanup(patch.stop)
        self.open = patch.start()
        self.platform = {"os": "linux", "architecture": "arm64", "variant": "v8"}
        self.config = encode({**self.platform, "config": {"Cmd": ["sh"]}})
        self.layers = [b"first", b"second"]
        self.manifest = {
            "schemaVersion": 2,
            "mediaType": "application/vnd.oci.image.manifest.v1+json",
            "config": describe(self.config),
            "layers": [dict(describe(layer), mediaType="application/vnd.oci.image.layer.v1.tar+gzip")
                       for layer in self.layers],
        }

    def queue(self, *, index=False, blobs=None):
        replies = [response(b'{"token":"fake"}')]
        manifest = encode(self.manifest)
        if index:
            raw = encode({
                "schemaVersion": 2,
                "mediaType": "application/vnd.oci.image.index.v1+json",
                "manifests": [
                    {"platform": {"os": "linux", "architecture": "amd64"}},
                    dict(describe(manifest), platform=self.platform),
                ],
            })
            replies.append(response(raw, **{"Docker-Content-Digest": describe(raw)["digest"]}))
        replies.append(response(manifest, **{"Docker-Content-Digest": describe(manifest)["digest"]}))
        replies.append(response(self.config))
        replies.extend(response(data) for data in (self.layers if blobs is None else blobs))
        self.open.side_effect = replies
        return describe(raw if index else manifest)["digest"]

    def test_pinned_index_and_its_manifest_replay_without_network(self):
        index = self.queue(index=True)
        original = reg.pull("redis@" + index, self.cache)
        self.open.reset_mock()
        self.open.side_effect = AssertionError("cached image accessed Docker Hub")
        self.assertEqual(reg.pull("redis@" + index, self.cache), original)
        direct = reg.pull("redis@" + original["digest"], self.cache)
        self.assertEqual(direct["layers"], original["layers"])
        self.open.assert_not_called()
        self.assertFalse(any(b'"token"' in p.read_bytes() for p in self.cache.iterdir()))

    def test_tag_is_resolved_even_with_pinned_cache(self):
        digest = self.queue()
        reg.pull("redis@" + digest, self.cache)
        self.config = encode({**self.platform, "config": {"Cmd": ["new"]}})
        self.manifest["config"] = describe(self.config)
        current = self.queue(blobs=[])
        result = reg.pull("redis:latest", self.cache)
        self.assertNotEqual(current, digest)
        self.assertEqual(result["digest"], current)

    def test_cache_checks_each_digest_and_repairs_only_corruption(self):
        ref = "redis@" + self.queue()
        original = reg.pull(ref, self.cache)
        for raw in (encode(self.manifest), self.config, self.layers[0]):
            digest = describe(raw)["digest"]
            path = self.cache / (digest.split(":")[1] + (".json" if raw != self.layers[0] else ""))
            self.assertEqual(path.read_bytes(), raw)
            path.write_bytes(b"x" * len(raw))
            self.open.reset_mock()
            self.open.side_effect = [response(b'{"token":"fake"}'), response(raw)]
            self.assertEqual(reg.pull(ref, self.cache), original)
            self.assertEqual(self.open.call_count, 2)
            self.assertTrue(self.open.call_args.args[0].full_url.endswith(digest))
            self.assertEqual(path.read_bytes(), raw)

    def test_cached_config_must_match_descriptor_size(self):
        ref = "postgres@" + self.queue()
        reg.pull(ref, self.cache)
        self.manifest["config"]["size"] += 1
        with self.assertRaisesRegex(ValueError, "Truncated"):
            reg.pull("postgres@" + self.queue(), self.cache)

    def test_only_requested_layers_are_downloaded_and_cached(self):
        ref = "mysql@" + self.queue(blobs=[self.layers[1]])
        only = (describe(self.layers[1])["digest"].split(":")[1],)
        partial = reg.pull(ref, self.cache, only_layers=only)
        self.assertEqual([p.read_bytes() for p in partial["layers"]], self.layers[1:])
        self.assertEqual(self.open.call_count, 4)
        self.open.reset_mock()
        self.open.side_effect = AssertionError("unused layers requested")
        self.assertEqual(reg.pull(ref, self.cache, only_layers=only), partial)
        with self.assertRaisesRegex(ValueError, "missing"):
            reg.pull(ref, self.cache, only_layers=["0" * 64])
        self.open.assert_not_called()
        self.open.side_effect = [response(b'{"token":"fake"}'), response(self.layers[0])]
        result = reg.pull(ref, self.cache)
        self.assertEqual([p.read_bytes() for p in result["layers"]], self.layers)
        self.assertEqual(self.open.call_count, 2)

    def test_layer_selection_checks_whole_manifest_and_requires_pin(self):
        only = (describe(self.layers[1])["digest"].split(":")[1],)
        with self.assertRaisesRegex(ValueError, "pinned"):
            reg.pull("mysql:8.4", self.cache, only_layers=only)
        for invalid in ([], ["../escape"], ["unverified"]):
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                reg.pull("mysql@sha256:" + "0" * 64, self.cache, only_layers=invalid)
        self.open.assert_not_called()
        self.manifest["layers"][0]["size"] = 300 * reg._MIB
        with self.assertRaisesRegex(ValueError, "oversized"):
            reg.pull("mysql@" + self.queue(), self.cache, only_layers=only)

    def test_arm64_index_and_cache(self):
        self.queue(index=True)
        ref = "docker.io/library/redis:8.0.4-alpine"
        result = reg.pull(ref, self.cache)
        self.assertEqual([p.read_bytes() for p in result["layers"]], self.layers)
        self.assertEqual(result["config"], json.loads(self.config))
        self.assertEqual(result["digest"], describe(encode(self.manifest))["digest"])
        self.assertEqual(result["reference"], ref)
        calls = [c.args[0] for c in self.open.call_args_list]
        self.assertFalse(calls[0].has_header("Authorization"))
        self.assertTrue(calls[1].full_url.endswith("/library/redis/manifests/8.0.4-alpine"))
        self.assertTrue(calls[2].full_url.endswith(result["digest"]))
        self.assertTrue(all(req.get_header("Authorization") == "Bearer fake" for req in calls[1:]))
        self.assertTrue(all(c.kwargs["timeout"] > 0 for c in self.open.call_args_list))
        self.queue(blobs=[])
        reg.pull("redis@" + result["digest"], self.cache)
        result["layers"][1].write_bytes(b"broken")
        self.queue(blobs=[self.layers[1]])
        refreshed = reg.pull(ref, self.cache)
        self.assertEqual([p.read_bytes() for p in refreshed["layers"]], self.layers)

    def test_mismatched_pin_or_descriptor(self):
        self.queue()
        with self.assertRaisesRegex(ValueError, "digest"):
            reg.pull("alpine@sha256:" + "0" * 64, self.cache)
        self.manifest["config"]["size"] += 1
        self.queue()
        with self.assertRaisesRegex(ValueError, "Truncated"):
            reg.pull("alpine", self.cache)
        self.manifest["config"]["size"] -= 1
        self.manifest["config"]["digest"] = "sha256:" + "a" * 64
        self.queue()
        with self.assertRaisesRegex(ValueError, "digest"):
            reg.pull("alpine", self.cache)

    def test_corrupted_download_does_not_commit(self):
        for corrupt in (b"firs", b"fIrSt", b"first-extra"):
            self.queue(blobs=[corrupt])
            with self.assertRaises(ValueError):
                reg.pull("alpine", self.cache)
            self.assertEqual(list(self.cache.iterdir()), [])

    def test_wrong_platform_or_oversized_layers(self):
        self.platform["architecture"] = "amd64"
        self.queue(index=True)
        with self.assertRaisesRegex(ValueError, "arm64"):
            reg.pull("redis", self.cache)
        self.manifest["layers"][0]["size"] = 300 * reg._MIB
        self.queue()
        with self.assertRaisesRegex(ValueError, "oversized"):
            reg.pull("redis", self.cache)

    def test_reject_nonofficial_names_before_network(self):
        for ref in ("someorg/redis", "ghcr.io/library/alpine", "../redis", "redis@xyz", "a:tag/p", ""):
            with self.assertRaises(ValueError):
                reg.pull(ref, self.cache)
        self.open.assert_not_called()

    def test_redirect_hides_token_and_requires_https(self):
        self.queue()
        reg.pull("redis", self.cache)
        request = self.open.call_args_list[-1].args[0]
        self.assertIsInstance(request, Request)
        redirect = reg._HTTPSRedirect()
        redirected = redirect.redirect_request(request, None, 307, "", {}, "https://cdn.example/layer")
        self.assertFalse(redirected.has_header("Authorization"))
        with self.assertRaises(ValueError):
            redirect.redirect_request(request, None, 307, "", {}, "http://cdn.example/layer")
