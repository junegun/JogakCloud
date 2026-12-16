"""Anonymous, digest-checked Linux/ARM64 image pulls from Docker Hub Official Images."""

import hashlib
import json
import re
import tempfile
import time
from functools import lru_cache
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


_MIB = 1024**2
_DIGEST = r"sha256:[0-9a-f]{64}"
_REF = re.compile(
    r"(?:(?:docker\.io|registry-1\.docker\.io)/)?(?:library/)?"
    r"([a-z0-9]+(?:[._-][a-z0-9]+)*)(?::([a-zA-Z0-9_][a-zA-Z0-9_.-]{0,127}))?"
    rf"(?:@({_DIGEST}))?"
)
_INDEXES = {"application/vnd.oci.image.index.v1+json", "application/vnd.docker.distribution.manifest.list.v2+json"}
_MANIFESTS = {"application/vnd.oci.image.manifest.v1+json", "application/vnd.docker.distribution.manifest.v2+json"}
_LAYERS = {
    "application/vnd.oci.image.layer.v1.tar",
    "application/vnd.oci.image.layer.v1.tar+gzip",
    "application/vnd.docker.image.rootfs.diff.tar.gzip",
    "application/vnd.docker.image.rootfs.diff.tar",
}


class _HTTPSRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlsplit(newurl)
        if target.scheme != "https" or not target.hostname or target.username is not None:
            raise ValueError("Unsafe registry redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = build_opener(_HTTPSRedirect())


def _download(url, limit, write, *, token=None, size=None, digest=None, manifest=False):
    """Stream the response into a private staging file or a bounded memory buffer."""
    req = Request(url)
    if token:
        # Blob downloads commonly redirect to object storage.
        req.add_unredirected_header("Authorization", "Bearer " + token)
    if manifest:
        req.add_header("Accept", ", ".join(sorted(_INDEXES | _MANIFESTS)))
    count = 0
    sha = hashlib.sha256()
    deadline = time.monotonic() + 180
    try:
        with _OPENER.open(req, timeout=25) as response:
            reported = response.headers.get("Docker-Content-Digest")
            length = response.headers.get("Content-Length")
            if manifest and not (digest or reported):
                raise ValueError("Registry did not return a manifest digest")
            if length is not None and (int(length) > limit or size is not None and int(length) != size):
                raise ValueError("Invalid registry content length")
            while block := response.read(_MIB):
                count += len(block)
                if count > limit or time.monotonic() > deadline:
                    raise ValueError("Registry download exceeded size or time limit")
                sha.update(block)
                write(block)
    except HTTPError as exc:
        exc.close()
        raise RuntimeError(f"Docker Hub returned HTTP {exc.code}") from None
    except (OSError, HTTPException) as exc:
        raise RuntimeError(f"Docker Hub transfer failed ({type(exc).__name__})") from None
    if (size is not None and count != size) or (length is not None and count != int(length)):
        raise ValueError("Truncated registry download")
    actual = "sha256:" + sha.hexdigest()
    if any(expected is not None and expected != actual for expected in (digest, reported)):
        raise ValueError("Registry SHA-256 digest mismatch")
    return actual


def _cached(path, digest, limit, size=None, *, collect=None):
    """Re-hash a cache hit, collecting only bounded JSON objects in memory."""
    if path.is_symlink() or not path.is_file():
        return False
    count = 0
    sha = hashlib.sha256()
    with path.open("rb") as cached:
        while block := cached.read(_MIB):
            count += len(block)
            if count > limit:
                return False
            sha.update(block)
            if collect is not None:
                collect(block)
    return (size is None or count == size) and digest == "sha256:" + sha.hexdigest()


def _object(url, limit=4 * _MIB, *, get_token=None, cache=None, digest=None, size=None, manifest=False):
    """Keep the original bytes, including whitespace, for digest verification."""
    path = cache / (digest.split(":")[1] + ".json") if cache is not None and digest else None
    data = bytearray()
    hit = path is not None and _cached(path, digest, limit, size, collect=data.extend)
    if not hit:
        data.clear()
        digest = _download(url, limit, data.extend, token=get_token() if get_token else None,
                           digest=digest, size=size, manifest=manifest)
    obj = json.loads(data)
    if not isinstance(obj, dict):
        raise ValueError("Expected a registry JSON object")
    if path is not None and not hit:
        with tempfile.TemporaryDirectory(dir=cache) as staging:
            temp = Path(staging) / "metadata"
            temp.write_bytes(data)
            temp.replace(path)
    return obj, digest


def _descriptor(item, limit):
    if not isinstance(item, dict) or not re.fullmatch(_DIGEST, str(item.get("digest"))):
        raise ValueError("Expected a SHA-256 descriptor")
    n = item.get("size")
    if type(n) is not int or not 0 < n <= limit:
        raise ValueError("Invalid or oversized descriptor")
    return item["digest"], n


def _platform(obj):
    return (isinstance(obj, dict) and obj.get("os") == "linux"
            and obj.get("architecture") == "arm64" and obj.get("variant") in (None, "", "v8"))


def _layer(cache, base, get_token, digest, size):
    path = cache / digest.split(":")[1]
    if _cached(path, digest, size, size):
        return path
    with tempfile.TemporaryDirectory(dir=cache) as staging:
        temp = Path(staging) / "layer"
        with temp.open("xb") as f:
            _download(base + "blobs/" + digest, size, f.write, token=get_token(), digest=digest, size=size)
        temp.replace(path)
    return path


def pull(reference: str, cache: Path, *, only_layers=None) -> dict:
    """Resolve a tag online or verify a pinned image from the local cache.

    A pinned service with its own extractor can select exact SHA-256 hex
    layer names. General image unpacking requires the complete layer chain.
    """
    match = _REF.fullmatch(reference)
    if not match:
        raise ValueError("Expected an official Docker Hub image, e.g. alpine:3.22")
    name, tag, pin = match.groups()
    if only_layers is not None:
        if not pin:
            raise ValueError("Selecting individual layers requires a pinned image")
        selected = set(only_layers)
        if not selected or any(not isinstance(h, str) or not re.fullmatch("[0-9a-f]{64}", h) for h in selected):
            raise ValueError("Expected SHA-256 hex layer names")
    repo = "library/" + name
    base = "https://registry-1.docker.io/v2/" + repo + "/"

    @lru_cache(maxsize=1)
    def get_token():
        query = urlencode({"service": "registry.docker.io", "scope": f"repository:{repo}:pull"})
        auth, _ = _object("https://auth.docker.io/token?" + query, 64 * 1024)
        token = auth.get("token") or auth.get("access_token")
        if not isinstance(token, str) or not token or not token.isprintable():
            raise ValueError("Missing Docker Hub pull token")
        return token

    cache.mkdir(mode=0o700, parents=True, exist_ok=True)
    metadata = cache if pin else None

    manifests = base + "manifests/"
    obj, digest = _object(manifests + (pin or tag or "latest"), get_token=get_token,
                          cache=metadata, manifest=True, digest=pin)
    if obj.get("mediaType") in _INDEXES:
        if obj.get("schemaVersion") != 2 or not isinstance(obj.get("manifests"), list):
            raise ValueError("Unsupported image index")
        match = next((item for item in obj.get("manifests", [])
                      if isinstance(item, dict) and _platform(item.get("platform"))), None)
        if match is None:
            raise ValueError("No linux/arm64 image found")
        child, size = _descriptor(match, 4 * _MIB)
        obj, digest = _object(manifests + child, get_token=get_token, cache=metadata,
                              manifest=True, digest=child, size=size)
    if obj.get("schemaVersion") != 2 or obj.get("mediaType") not in _MANIFESTS:
        raise ValueError("Unsupported image manifest")
    config_hash, size = _descriptor(obj.get("config"), 4 * _MIB)
    config, _ = _object(base + "blobs/" + config_hash, get_token=get_token, cache=metadata,
                        digest=config_hash, size=size)
    if not _platform(config):
        raise ValueError("Image config is not linux/arm64")
    layers = obj.get("layers")
    if not isinstance(layers, list) or not 1 <= len(layers) <= 128:
        raise ValueError("Invalid image layer count")
    if any(not isinstance(i, dict) or i.get("mediaType") not in _LAYERS for i in layers):
        raise ValueError("Only plain and gzip-compressed tar layers are supported")
    descriptors = [_descriptor(i, 256 * _MIB) for i in layers]
    if sum(n for _, n in descriptors) > 512 * _MIB:
        raise ValueError("Compressed image exceeds 512 MiB")
    if only_layers is not None:
        if not selected.issubset(h.split(":")[1] for h, _ in descriptors):
            raise ValueError("A requested layer is missing from the pinned image")
        descriptors = [(h, n) for h, n in descriptors if h.split(":")[1] in selected]
    paths = [_layer(cache, base, get_token, h, n) for h, n in descriptors]
    return {"reference": reference, "digest": digest, "config": config, "layers": paths}
