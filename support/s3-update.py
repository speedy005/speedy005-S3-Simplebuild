"""Install the master snapshot without changing the project's branch or index."""
from pathlib import Path
import fcntl
import hashlib
import json
import re
import os
import shutil
import signal
import subprocess as sp
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / 'support/.s3-update'
LOGS = ROOT / 'support/logs'
REMOTE = 'https://github.com/speedy005/speedy005-S3-Simplebuild.git'
REF = 'refs/s3/installed'
VERSION = ROOT / 'VERSION'
# The distributed repair is based on these two files from the original release.
BOOTSTRAP = 'eef296a627935ace4027f1700ab02e8f34f2fd51'
PENDING = CACHE / 'pending.json'
PROTECTED = ('support/configs/', 'support/profiles/', 'support/patches/',
             'support/patch_backups/', 'profiles/', 'patch/', 'patches/')
PRIVATE = ('support/.s3-update/', 'support/logs/', 'support/downloads/',
           'support/binaries/', 'support/backups/', 'support/backup_repo/',
           'support/menu_save/', 'support/toolchains/', 'logs/', 'binaries/')


def git(*args, local=False):
    opts = [] if local else ['--git-dir=' + str(CACHE)]
    return sp.check_output(['git', *opts, *args], cwd=ROOT, stdin=sp.DEVNULL)


def installed():
    return git('for-each-ref', '--format=%(objectname)', REF).decode().strip()


def parse_version(text):
    value = text.strip()
    if not re.fullmatch(r'[0-9]{4}\.(?:0[1-9]|1[0-2])\.[1-9][0-9]*', value):
        raise ValueError('Ungültige VERSION: ' + value[:40])
    return tuple(map(int, value.split('.')))


def next_version(current, today):
    year, month, revision = parse_version(current)
    if (today.year, today.month) < (year, month):
        raise ValueError('Veröffentlichungsdatum liegt vor dem Versionsmonat.')
    number = revision + 1 if (today.year, today.month) == (year, month) else 1
    return f'{today.year:04d}.{today.month:02d}.{number}'


def prepare_release():
    # Publisher only. Never run from update_me, never commit or push.
    from datetime import date
    target('VERSION')
    current = git('show', 'HEAD:VERSION', local=True)
    if VERSION.read_bytes() != current:
        raise ValueError('VERSION wurde bereits geändert.')
    version = next_version(current.decode(), date.today())
    with tempfile.TemporaryDirectory(dir=ROOT) as folder:
        tmp = Path(folder) / 'VERSION'
        tmp.write_text(version + '\n')
        atomic_copy(tmp, VERSION)
    print('Vorbereitete Veröffentlichung:', version)


def release(entries):
    mode, oid = entries['VERSION']
    if mode not in ('100644', '100755'):
        raise ValueError('VERSION muss eine reguläre Datei sein.')
    text = git('cat-file', 'blob', oid).decode('ascii')
    parse_version(text)
    if text.rstrip('\r\n') != text.strip() or len(text.splitlines()) != 1:
        raise ValueError('VERSION muss genau eine Zeile enthalten.')
    return text.strip()


def target(name):
    parts = name.split('/')
    path = ROOT
    for part in parts:
        if (part in ('', '.', '..') or part.rstrip(' .').lower() == '.git'
                or '\\' in part or ':' in part or part.endswith((' ', '.'))):
            raise ValueError('Ungültiger Pfad: ' + name)
        path /= part
        if path.is_symlink():
            raise ValueError('Symlink geschützt: ' + name)
    return path


def tree(commit, local=False):
    entries = {}
    if commit:
        for record in git('ls-tree', '-rz', commit, local=local).split(b'\0'):
            if record:
                meta, name = record.split(b'\t', 1)
                mode, kind, oid = meta.decode().split()
                entries[os.fsdecode(name)] = (mode, oid)
    return entries


def atomic_copy(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=dst.parent, prefix='.s3-stage-', delete=False) as f:
        temp = Path(f.name)
    try:
        shutil.copy2(src, temp)
        os.replace(temp, dst)
    finally:
        if temp.exists():
            temp.unlink()


def rollback():
    if not PENDING.exists():
        return
    record = json.loads(PENDING.read_text())
    if installed() != record['commit']:
        folder = target(record['backup'])
        for name, existed, expected in reversed(record['files']):
            dest = target(name)
            original = folder / 'original' / name
            current = dest.read_bytes() if dest.exists() else None
            if current == (original.read_bytes() if existed else None):
                continue
            if current is None or hashlib.sha256(current).hexdigest() != expected:
                raise ValueError(f'Wiederherstellung angehalten: {name} wurde extern geändert. Sicherung: {folder}')
            if existed:
                atomic_copy(original, dest)
            else:
                dest.unlink()
        for name in record['directories']:
            path = target(name)
            if path.exists() and not any(path.iterdir()):
                path.rmdir()
        print('Vorheriger Stand wiederhergestellt.')
    PENDING.unlink()


def plan(old, new, first, stage):
    changes = []
    conflicts = []
    seen = set()
    # A shallow local HEAD may predate the updater. Use the actual release
    # base only for the repaired files and release notes and only on this lineage.
    shipped = {}
    if first and BOOTSTRAP in git('rev-list', 'FETCH_HEAD').decode().splitlines():
        shipped = tree(BOOTSTRAP)
    for name, entry in sorted(new.items()):
        if name == 'VERSION':
            continue
        if name == 'support/toolchains.cfg/native':
            print('GESCHÜTZT: native Toolchain wird lokal erzeugt.')
            continue
        bootstrap = first and name in ('s3', 'support/s3-update.py', 'AENDERUNGEN.txt') and name in shipped
        before = shipped.get(name) if bootstrap else old.get(name)
        if name.startswith(PRIVATE) or before == entry:
            continue
        if name.casefold() in seen:
            raise ValueError('Doppelter Zielpfad: ' + name)
        seen.add(name.casefold())
        if (name.startswith(PROTECTED) or name == 'oscamsource.url') and os.path.lexists(ROOT / name):
            print('GESCHÜTZT:', name)
            continue
        # Older publications must not undo the locally installed updater.
        if (name == 'support/functions/_update' or (name == 's3' and first)) and 'support/s3-update.py' not in new:
            print('Lokale Update-Reparatur beibehalten:', name)
            continue
        dest = target(name)
        mode, oid = entry
        if mode not in ('100644', '100755') or (dest.exists() and not dest.is_file()):
            raise ValueError('Dateityp geschützt: ' + name)
        incoming = git('cat-file', 'blob', oid)
        current = dest.read_bytes() if dest.exists() else None
        if current == incoming:
            continue
        if current is None and before:
            print('LOKAL GELÖSCHT – geschützt:', name)
            continue
        prepared = stage / name
        prepared.parent.mkdir(parents=True, exist_ok=True)
        prepared.write_bytes(incoming)
        if current is not None:
            base = git('cat-file', 'blob', before[1], local=first and not bootstrap) if before else None
            if name == 'README.md' and current != base:
                print('GESCHÜTZT: README.md – lokale Fassung beibehalten.')
                continue
            if current != base:
                if base is None or any(b'\0' in b for b in (base, current, incoming)):
                    conflicts.append(name)
                    continue
                basis = stage.parent / 'base'
                basis.write_bytes(base)
                merged = sp.run(['git', 'merge-file', '-p', '--', dest, basis, prepared],
                                stdout=sp.PIPE)
                if merged.returncode:
                    conflicts.append(name)
                    continue
                if merged.stdout == current:
                    continue
                prepared.write_bytes(merged.stdout)
            shutil.copymode(dest, prepared)
        else:
            prepared.chmod(int(mode, 8) & 0o777)
        if name == 's3':
            prepared.chmod(prepared.stat().st_mode | 0o111)
        if name == 's3' or name.startswith('support/functions/'):
            sp.run(['bash', '-n', prepared], check=True)
        if name == 'support/s3-update.py':
            compile(prepared.read_bytes(), name, 'exec')
        changes.append((name, current))
    if conflicts:
        raise ValueError('Konflikt – keine Installation: ' + ', '.join(conflicts))
    return changes


def install(changes, stage, commit, previous, version):
    folder = Path(tempfile.mkdtemp(prefix='update_backup_', dir=LOGS))
    print('Sicherung:', folder)
    dirs = set()
    for name, current in changes:
        dest = target(name)
        if current is not None:
            copy = folder / 'original' / name
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dest, copy)
            if copy.read_bytes() != current:
                raise ValueError('Datei zwischenzeitlich geändert: ' + name)
        for parent in dest.parents:
            if parent.exists():
                break
            dirs.add(parent.relative_to(ROOT).as_posix())
    record = dict(commit=commit, previous=previous, version=version, backup=folder.relative_to(ROOT).as_posix(),
                  files=[(name, data is not None, hashlib.sha256((stage / name).read_bytes()).hexdigest())
                         for name, data in changes],
                  directories=sorted(dirs, key=len, reverse=True))
    manifest = folder / 'manifest.json'
    manifest.write_text(json.dumps(record, indent=2))
    atomic_copy(manifest, PENDING)
    try:
        for name, current in changes:
            dest = target(name)
            if (dest.read_bytes() if dest.exists() else None) != current:
                raise ValueError('Datei zwischenzeitlich geändert: ' + name)
            atomic_copy(stage / name, dest)
            print('AKTUALISIERT:' if current is not None else 'NEU:', name)
        git('update-ref', REF, commit, previous or '0' * len(commit))
        PENDING.unlink()
    except BaseException:
        rollback()
        raise


def update():
    rollback()
    previous = installed()
    git('fetch', '--no-tags', REMOTE, 'refs/heads/master')
    commit = git('rev-parse', '--verify', 'FETCH_HEAD^{commit}').decode().strip()
    if previous == commit:
        print('S3 ist bereits aktuell')
        return
    if previous:
        try:
            git('merge-base', '--is-ancestor', previous, commit)
        except sp.CalledProcessError:
            raise ValueError('master enthält den installierten Commit nicht. Kein automatischer Rücksprung.')
        old = tree(previous)
    elif (ROOT / '.git').exists():
        old = tree('HEAD', local=True)
    else:
        old = {}
    new = tree(commit)
    if not {'s3', 'support/functions/_update'} <= new.keys():
        raise ValueError('Unvollständiger Programmstand.')
    if 'support/s3-update.py' in old and 'support/s3-update.py' not in new:
        raise ValueError('Update-Hilfsdatei fehlt im neuen Stand.')
    if 'VERSION' not in new and (commit != BOOTSTRAP or 'VERSION' in old):
        raise ValueError('Die Veröffentlichung enthält keine VERSION.')
    # The final legacy snapshot predates VERSION. Only this known snapshot
    # can be imported without replacing the repair's initial release label.
    version = release(new) if 'VERSION' in new else None
    prior = release(old) if previous and 'VERSION' in old else None
    target('VERSION')
    local = VERSION.read_bytes() if VERSION.exists() else None
    local_text = local.decode('ascii').strip() if local is not None else None
    if prior and local_text != prior:
        raise ValueError('Lokale Änderung an VERSION – keine Installation.')
    if version:
        baseline = prior or local_text
        if baseline:
            current, incoming = parse_version(baseline), parse_version(version)
            if incoming < current:
                raise ValueError('Ältere Veröffentlichung – kein Downgrade.')
            if prior and incoming == current:
                print('S3 ist bereits aktuell')
                return
        if not prior and local_text not in (None, '2026.12.1', version):
            if 'VERSION' not in old or local != git('cat-file', 'blob', old['VERSION'][1], local=not previous):
                raise ValueError('Lokale Änderung an VERSION – keine Installation.')
    with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
        stage = Path(tmp) / 'files'
        changes = plan(old, new, not previous, stage)
        if version and local_text != version:
            stage.mkdir(exist_ok=True)
            (stage / 'VERSION').write_text(version + '\n')
            changes.append(('VERSION', local))
        install(changes, stage, commit, previous, version)
    print('Installierte Version:', version or local_text)
    print('Update abgeschlossen. Installierter Commit:', commit[:12])


def interrupted(*_):
    raise InterruptedError('Update unterbrochen')


if __name__ == '__main__':
    try:
        os.chdir(ROOT)
        if sys.argv[1:] == ['--prepare-release']:
            prepare_release()
            sys.exit(0)
        target('support/.s3-update').mkdir(exist_ok=True)
        target('support/logs').mkdir(exist_ok=True)
        with (CACHE / 'update.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if not (CACHE / 'HEAD').exists():
                git('init', '--bare', '--quiet', str(CACHE))
            signal.signal(signal.SIGTERM, interrupted)
            signal.signal(signal.SIGHUP, interrupted)
            update()
    except (OSError, ValueError, SyntaxError, sp.CalledProcessError, KeyboardInterrupt) as error:
        print('FEHLER:', error)
        sys.exit(1)
