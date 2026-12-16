"""Build an offline app catalog and isolated ARM64 UEFI boot test for Android."""
import hashlib
import json
from pathlib import Path
import posixpath
import shutil
import struct
import subprocess
import tarfile
import zipfile
from catalog_fetch import acquire, ROOT, LOCK

NATIVE=ROOT/'native'
OUT=ROOT/'build/catalog-runtime.zip'
TOOLS={'python': '/usr/bin/python3.12','node':'/termux/bin/node',
       'java':'/usr/lib/jvm/java-17-openjdk/bin/java', 'probe':'/qemu/bin/qemu-system-aarch64'}
NAMES={'python3':'python','openjdk17-jre-headless':'java','aavmf':'probe'}
STORE='lib/arm64-v8a/'
def link(name):
    result=shutil.which(name) or next((str(x) for x in (Path.home()/'.rustup/toolchains').glob(
        'stable-*/lib/rustlib/*/bin/gcc-ld/'+name)),None)
    if not result:
        raise RuntimeError('Missing '+name)
    return result


def compile_arm(out,src,*defines):
    src=NATIVE/src
    obj=out.with_suffix('.o')
    subprocess.run(['clang','--target=aarch64-linux-musl','-ffreestanding','-nostdlib',
                    '-fno-stack-protector','-Os','-c','-fPIE',*defines,src,'-o',obj],check=True)
    subprocess.run([link('ld.lld'),'-static','-pie','--no-dynamic-linker','-z','noexecstack',
                    '-e','_start',obj,'-o',out],check=True)


def efi_disk(tmp):
    """Create a read-only FAT12 volume with the standard ARM64 removable media filename."""
    obj=tmp/'probe.obj'
    exe=tmp/'BOOTAA64.EFI'
    subprocess.run(['clang','--target=aarch64-windows-msvc','-ffreestanding','-fshort-wchar',
                    '-fno-stack-protector','-Os','-c',NATIVE/'probe.c','-o',obj],check=True)
    subprocess.run([link('lld-link'),'/entry:efi_main','/nodefaultlib','/subsystem:efi_application',
                    '/machine:arm64','/out:'+str(exe),obj],check=True)
    image=exe.read_bytes()
    if not 512<=len(image)<65536:
        raise ValueError('unexpected boot probe')
    disk=bytearray(2880*512)
    struct.pack_into('<3s8sHBHBHHBHHHII3BI11s8s',disk,0,b'\xeb\x3c\x90',b'JOGAK   ',512,1,1,
                     2,224,2880,0xf0,9,18,2,0,0,0,0,0x29,42,b'JOGAK PROBE',b'FAT12   ')
    disk[510:512]=b'\x55\xaa'
    fat=bytearray(9*512)
    fat[:3]=b'\xf0\xff\xff'
    last=3+(len(image)+511)//512
    for i in range(2,last+1):
        value=0xfff if i in (2,3,last) else i+1
        off=(i*3)//2
        word=struct.unpack_from('<H',fat,off)[0]
        struct.pack_into('<H',fat,off,word|(value<<(4 if i&1 else 0)))
    disk[512:512*19]=fat+fat
    def entry(sector,index,name,cluster,size=0):
        struct.pack_into('<11sB14xHI',disk,sector*512+index*32,name,32 if size else 16,cluster,size)
    entry(19,0,b'EFI        ',2)
    for sector,cluster in ((33,2),(34,3)):
        entry(sector,0,b'.          ',cluster)
        entry(sector,1,b'..         ',0 if cluster==2 else 2)
    entry(33,2,b'BOOT       ',3)
    entry(34,2,b'BOOTAA64EFI',4,len(image))
    disk[35*512:35*512+len(image)]=image
    return disk


def wanted(p):
    if p.startswith(('usr/lib/jvm/java-17-openjdk/','usr/lib/python3.12/','usr/share/icu/')):
        return not p.endswith(('.pyc','/classes.jsa','/classes_nocoops.jsa'))
    if p.startswith(('lib/','usr/lib/')) and '.so' in p and '/' not in p.split('lib/',1)[1]:
        return True
    return p in ('usr/share/AAVMF/QEMU_EFI.fd','etc/ssl/certs/ca-certificates.crt') or '/'+p in TOOLS.values()


def prepare(tmp):
    import node_runtime, qemu_runtime, windows_runtime
    extra=b''.join((ROOT/p).read_bytes() for p in ('node.lock.json','qemu.lock.json','windows.lock.json','windows_runtime.py','node_runtime.py','qemu_runtime.py'))
    key=hashlib.sha256(LOCK.read_bytes()+Path(__file__).read_bytes()+
        (NATIVE/'probe.c').read_bytes()+(NATIVE/'profile.c').read_bytes()+
        (NATIVE/'javahome.c').read_bytes()+extra).hexdigest()
    if OUT.exists():
        with zipfile.ZipFile(OUT) as z:
            if z.comment==key.encode():
                return
    packages=acquire()
    with zipfile.ZipFile(OUT.with_suffix('.tmp'),'w',zipfile.ZIP_DEFLATED,compresslevel=2) as z:
        z.comment=key.encode()
        index={k:{} for k in [*TOOLS,'common','windows']}
        aliases={}
        saved=set()
        def add(group,path,b):
            h=hashlib.sha256(b).hexdigest()
            dest=STORE+'libextra'+h[:32]+'.so' if b.startswith(b'\x7fELF') else 'assets/extras/'+h
            if dest not in saved:
                z.writestr(dest,b)
                saved.add(dest)
            index[group][path]=dest
        for package,src in packages.items():
            group=NAMES.get(package,'common')
            with tarfile.open(src,'r:gz') as archive:
                for m in archive:
                    name=m.name.removeprefix('./')
                    if not wanted(name) or '..' in name.split('/') or name.startswith('/'):
                        continue
                    if m.issym():
                        aliases[name]=(group,posixpath.normpath(posixpath.join(posixpath.dirname(name),m.linkname)).lstrip('/'))
                    elif m.isfile() or m.islnk():
                        add(group,name,archive.extractfile(m).read())
        allfiles={k:v for d in index.values() for k,v in d.items()}
        for name,(group,target) in aliases.items():
            for _ in range(6):
                if target not in aliases: break
                target=aliases[target][1]
            if target in allfiles:
                index[group][name]=allfiles[target]
        node_runtime.add(add)
        qemu_runtime.add(add)
        windows_runtime.add(add)
        for app,tool in TOOLS.items():
            if tool[1:] not in index[app]:
                raise ValueError(tool)
            if app=='probe':
                continue
            path=tmp/(app+'.bin')
            opts=['-DJVM'] if app=='java' else []
            if app=='node':
                opts=['-DNODE']
            compile_arm(path,'profile.c','-DTOOL="'+tool+'"',*opts)
            dest=STORE+'liblaunch'+app+'.so'
            z.write(path,dest)
            index[app]['bin/'+('python3' if app=='python' else app)]=dest
            if app=='python':index[app]['bin/python']=dest
        subprocess.run(['clang','--target=aarch64-linux-musl','-ffreestanding','-nostdlib',
                        '-fno-stack-protector','-Os','-c','-fPIC',NATIVE/'javahome.c','-o',tmp/'j.o'],check=True)
        subprocess.run([link('ld.lld'),'-shared','-z','noexecstack',tmp/'j.o','-o',tmp/'j.so'],check=True)
        add('java','lib/javahome.so',(tmp/'j.so').read_bytes())
        add('probe','probe.img',efi_disk(tmp))
        z.writestr('assets/extras.json',json.dumps(index,separators=(',',':')))
        print('Catalog:',{k:len(v) for k,v in index.items()},flush=True)
    OUT.with_suffix('.tmp').replace(OUT)


def package(app,tmp):
    prepare(tmp)
    with zipfile.ZipFile(OUT) as source:
        for name in source.namelist():
            app.writestr(name,source.read(name))


if __name__=='__main__':
    import tempfile
    with tempfile.TemporaryDirectory(dir=ROOT/'build') as temp:
        prepare(Path(temp))
