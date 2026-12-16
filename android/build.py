"""Build a self-contained Android ARM64 package without Android Studio or Gradle."""
import argparse
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
from jogak import elf, layers, mysql, nginx, postgres, service, registry

LOCAL = HERE / '.local'
BUILD = HERE / 'build'
SDK = Path(os.getenv('ANDROID_HOME', Path.home() / 'Library/Android/sdk'))
TOOLS = SDK / 'build-tools/35.0.0'
JAR = SDK / 'platforms/android-35/android.jar'
java = Path(os.getenv('JAVA_HOME','/opt/homebrew/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home'))
if (java / "bin/javac").is_file():
    os.environ.update(JAVA_HOME=str(java),PATH=str(java/"bin")+":"+os.environ["PATH"])


def run(*args, **kw):
    subprocess.run([str(a) for a in args], check=True, **kw)


def native_pg(tmp, files):
    linker = shutil.which("ld.lld") or next((str(p) for p in
        (Path.home()/".rustup/toolchains").glob("stable-*/lib/rustlib/*/bin/gcc-ld/ld.lld")), None)
    if not linker:
        raise RuntimeError('Install LLD')
    flags = ['clang','--target=aarch64-linux-musl','-ffreestanding','-nostdlib','-fno-stack-protector','-Os','-c']
    run(*flags,'-fPIE',HERE/'native/pgwrap.c','-o',tmp/'wrap.o')
    run(linker,'-static','-pie','--no-dynamic-linker','-z','noexecstack','-e','_start',tmp/'wrap.o','-o',tmp/'wrap')
    src = '#define shmctl jogak_base_shmctl\n'+postgres._ADAPTER+'\n'+(HERE/'native/pgadapter.c').read_text()
    run(*flags,'-fPIC','-x','c','-','-o',tmp/'adapter.o',input=src.encode())
    run(linker,'-shared','-z','noexecstack',tmp/'adapter.o','-o',tmp/'android.so')
    files['lib/android.so']=tmp/'android.so'
    files['bin/postgres.real']=files.pop('bin/postgres')
    files['bin/postgres']=tmp/'wrap'


def runtime():
    # Native ELF files must come from the signed APK's read-only library directory.
    # Native library names are flat. An index maps original names to APK names.
    dst=BUILD/'runtime.zip'
    index={}
    emitted=set()
    with zipfile.ZipFile(dst.with_suffix('.tmp'),'w',zipfile.ZIP_DEFLATED,compresslevel=2) as out:
        for name, mod in [('nginx', nginx), ('redis',service), ('postgres',postgres), ('mysql',mysql)]:
            with tempfile.TemporaryDirectory(dir=BUILD) as folder:
                tmp=Path(folder)
                img=registry.pull(mod.IMAGE,Path.home()/'.cache/jogak',
                    only_layers=mysql._LAYERS if name=='mysql' else None)
                root=tmp/'root'
                (mysql.unpack if mod is mysql else layers.unpack)(img['layers'],root)
                plan=elf.plan(root,[service.SERVER]) if mod is service else mod.plan(root)
                if mod is mysql:
                    import mysql_runtime
                    mysql_runtime.prepare(plan.files,tmp)
                if mod is postgres:
                    native_pg(tmp,plan.files)
                table=index[name]={}
                for key, src in sorted(plan.files.items()):
                    if not re.fullmatch('[a-zA-Z0-9+_./-]+', key) or '..' in key or key.startswith('/'):
                        raise ValueError(key)
                    data=src.read_bytes()
                    digest=hashlib.sha256(data).hexdigest()
                    if data.startswith(b'\x7fELF'):
                        dest='lib/arm64-v8a/libjc'+digest[:32]+'.so'
                    else:
                        dest='assets/files/'+digest
                    table[key]=dest
                    if dest not in emitted:
                        out.writestr(dest,data)
                        emitted.add(dest)
                print(name,len(table),'files',flush=True)
        out.writestr('assets/runtime.json',json.dumps(index))
    dst.with_suffix('.tmp').replace(dst)
    return dst


def sign(src, output):
    LOCAL.mkdir(mode=0o700,exist_ok=True)
    key=LOCAL/'device.jks'
    password=LOCAL/'sign.pass'
    if not key.exists() and not password.exists():
        with os.fdopen(os.open(password,os.O_CREAT | os.O_EXCL | os.O_WRONLY,0o600),'w') as f:
            f.write(secrets.token_urlsafe(32)+'\n')
    if not key.exists():
        run('keytool','-genkeypair','-keystore',key,'-storepass:file',password,'-alias','local',
            '-keyalg','RSA','-keysize','3072','-validity','9500','-dname','CN=JogakCloud Local Build')
        key.chmod(0o600)
    run(TOOLS/'apksigner','sign','--ks',key,'--ks-pass','file:'+str(password),'--v4-signing-enabled','false','--out',output,src)
    run(TOOLS/'apksigner','verify','--verbose',output)


def build(test, reuse):
    BUILD.mkdir(exist_ok=True)
    bundle=BUILD/'runtime.zip'
    if not reuse or not bundle.exists(): bundle=runtime()
    with tempfile.TemporaryDirectory(dir=BUILD) as td:
        tmp=Path(td)
        manifest=(HERE/'AndroidManifest.xml').read_text()
        if test: manifest=manifest.replace('android:debuggable="false"','android:debuggable="true"')
        (tmp/'AndroidManifest.xml').write_text(manifest)
        run(TOOLS/'aapt2','compile','--dir',HERE/'res','-o',tmp/'res.zip')
        run(TOOLS/'aapt2','link','-I',JAR,'--manifest',tmp/'AndroidManifest.xml','--min-sdk-version','29',
            '--target-sdk-version','35','--java',tmp/'gen','-o',tmp/'app.apk',tmp/'res.zip')
        (tmp/'classes').mkdir()
        run('javac','-encoding','UTF-8','-source','8','-target','8','-Xlint:-options','-bootclasspath',str(JAR)+os.pathsep+str(TOOLS/'core-lambda-stubs.jar'),
            '-d',tmp/'classes',*sorted((HERE/'src').rglob('*.java')),*sorted((tmp/'gen').rglob('*.java')))
        run(TOOLS/'d8','--min-api','29','--lib',JAR,'--output',tmp,*sorted((tmp/'classes').rglob('*.class')))
        with zipfile.ZipFile(tmp/'app.apk','a',zipfile.ZIP_DEFLATED,compresslevel=2) as app:
            app.write(tmp/'classes.dex','classes.dex')
            app.write(ROOT/'jogak/dashboard.html','assets/dashboard.html')
            import distro_runtime, ssh_runtime, catalog_runtime
            ssh_runtime.package(app)
            distro_runtime.bundle(app)
            catalog_runtime.package(app,tmp)
            with zipfile.ZipFile(bundle) as rt:
                for entry in rt.namelist(): app.writestr(entry,rt.read(entry))
        run(TOOLS/'zipalign','-f','4',tmp/'app.apk',tmp/'aligned.apk')
        output=BUILD/('JogakCloud-test.apk' if test else 'JogakCloud.apk')
        sign(tmp/'aligned.apk',output)
        print(output,output.stat().st_size)


if __name__=='__main__':
    args=argparse.ArgumentParser()
    args.add_argument('--test',action='store_true')
    args.add_argument('--reuse-runtime',action='store_true')
    args.add_argument('--runtime-only',action='store_true')
    opts=args.parse_args()
    os.umask(0o077)
    if opts.runtime_only:
        BUILD.mkdir(exist_ok=True)
        runtime()
    else:
        build(opts.test,opts.reuse_runtime)
