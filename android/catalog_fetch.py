"""Pinned Alpine ARM64 packages for first-party launch profiles. No host installation."""
import base64
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tarfile
import zlib
from concurrent.futures import ThreadPoolExecutor

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / 'build/catalog'
LOCK = ROOT / 'catalog.lock.json'
ORIGIN = 'https://dl-cdn.alpinelinux.org/alpine/v3.22'
KEY = 'alpine-devel@lists.alpinelinux.org-616ae350.rsa.pub'
KEY_HASH = 'd11f6b21c61b4274e182eb888883a8ba8acdbf820dcc7a6d82a7d9fc2fd2836d'


def fetch(url, path):
    tmp = path.with_suffix('.download')
    subprocess.run(['curl', '--proto', '=https', '-fsSL', '--retry', '2', '--max-time', '180',
                    url, '-o', tmp], check=True)
    tmp.replace(path)


def member(data):
    d = zlib.decompressobj(31)
    result = d.decompress(data)
    if not d.eof:
        raise ValueError('Truncated gzip')
    return result, d.unused_data


def resolve():
    """Explicit maintainer operation. Verify the official APK v2 indexes before updating pins."""
    CACHE.mkdir(exist_ok=True, parents=True)
    key = CACHE/'alpine.pub'
    fetch('https://alpinelinux.org/keys/'+KEY, key)
    if hashlib.sha256(key.read_bytes()).hexdigest() != KEY_HASH:
        raise ValueError('Unexpected Alpine key')
    repo, providers = {}, {}
    for area in ('main', 'community'):
        index = CACHE/(area+'.tgz')
        fetch(f'{ORIGIN}/{area}/aarch64/APKINDEX.tar.gz', index)
        sig, data = member(index.read_bytes())
        with tarfile.open(fileobj=io.BytesIO(sig)) as archive:
            signature = archive.extractfile('.SIGN.RSA.'+KEY).read()
        (CACHE/'checksig').write_bytes(signature)
        subprocess.run(['openssl', 'dgst', '-sha1', '-verify', key, '-signature', CACHE/'checksig'],
                       input=data, check=True)
        with tarfile.open(fileobj=io.BytesIO(data)) as archive:
            packages = archive.extractfile('APKINDEX').read().decode('utf-8')
        for block in packages.strip().split('\n\n'):
            entry = {line[0]: line[2:] for line in block.splitlines() if len(line)>1}
            name = entry['P']
            repo[name] = {**entry, 'area':area}
            for v in entry.get('p','').split():
                if v.startswith('so:'):
                    providers.setdefault(v.split('=')[0], name)
    selected = {}
    def add(name):
        if name in selected:
            return
        p = repo[name]
        selected[name] = dict(version=p['V'], area=p['area'], checksum=p['C'],
                              bytes=int(p['S']), license=p['L'])
        for v in p.get('D','').split():
            if v.startswith('so:'):
                add(providers[v])
    for item in ('python3','openjdk17-jre-headless','aavmf',
                 'musl','libstdc++','libgcc','ca-certificates-bundle'):
        add(item)
    return selected


def get(pair):
    name,p = pair
    path = CACHE / (name+'-'+p['version']+'.apk')
    if not path.is_file():
        fetch(f"{ORIGIN}/{p['area']}/aarch64/{path.name}",path)
    data = path.read_bytes()
    if len(data)!=p['bytes'] or ('sha256' in p and hashlib.sha256(data).hexdigest()!=p['sha256']):
        raise ValueError(f'Unexpected Alpine payload {name}')
    _,rest = member(data)
    meta,content = member(rest)
    if b'Q1'+base64.b64encode(hashlib.sha1(rest[:-len(content)]).digest()) != p['checksum'].encode():
        raise ValueError(f'Bad Alpine control checksum {name}')
    with tarfile.open(fileobj=io.BytesIO(meta)) as archive:
        lines = archive.extractfile('.PKGINFO').read().decode().splitlines()
    if 'datahash = '+hashlib.sha256(content).hexdigest() not in lines:
        raise ValueError(f'Bad Alpine data hash {name}')
    p['sha256']=hashlib.sha256(data).hexdigest()
    return path


def acquire(update=False):
    CACHE.mkdir(exist_ok=True,parents=True)
    selection = resolve() if update else json.loads(LOCK.read_bytes())
    print(len(selection), 'packages',sum(p['bytes'] for p in selection.values())//1048576,'MiB',flush=True)
    with ThreadPoolExecutor(max_workers=5) as pool:
        files = list(pool.map(get,selection.items()))
    if update:
        LOCK.write_text(json.dumps(selection,sort_keys=True,indent=2)+'\n')
    return dict(zip(selection,files))


if __name__=='__main__':
    import sys
    acquire(sys.argv[1:]==['--update'])
