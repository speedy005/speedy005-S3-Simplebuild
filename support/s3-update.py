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

external = len(sys.argv) == 3 and sys.argv[1] == '--install-to'
ROOT = Path(sys.argv[2]).resolve(strict=True) if external else Path(__file__).resolve().parents[1]
CACHE = ROOT / 'support/.s3-update'
LOGS = ROOT / 'support/logs'
REMOTE = 'https://github.com/speedy005/speedy005-S3-Simplebuild.git'
REF = 'refs/s3/installed'
VERSION = ROOT / 'VERSION'
PENDING = CACHE / 'pending.json'
PROTECTED = ('support/configs/', 'support/profiles/', 'support/patches/',
             'support/patch_backups/', 'profiles/', 'patch/', 'patches/')
PRIVATE = ('support/.s3-update/', 'support/logs/', 'support/downloads/',
           'support/binaries/', 'support/backups/', 'support/backup_repo/',
           'support/menu_save/', 'support/toolchains/', 'logs/', 'binaries/')


def git_env():
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    env.update(GIT_NO_REPLACE_OBJECTS='1', GIT_TERMINAL_PROMPT='0',
               GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1')
    return env


def git(*args, local=False):
    opts = [] if local else ['--git-dir=' + str(CACHE)]
    return sp.check_output(['git', '-c', 'core.hooksPath=/dev/null', '-c', 'fetch.fsckObjects=true',
                            '-c', 'protocol.ext.allow=never', *opts, *args], cwd=ROOT,
                           env=git_env(), stdin=sp.DEVNULL, stderr=sp.PIPE)


def installed():
    value = git('for-each-ref', '--format=%(objectname) %(refname) %(symref)', REF).decode().strip()
    if not value:
        return ''
    fields = value.split()
    require(len(fields) == 2 and fields[1] == REF and re.fullmatch('[a-f0-9]{40}', fields[0]), REF)
    return fields[0]


def parse_version(text):
    value = text.strip()
    if not re.fullmatch(r'[0-9]{4}\.(?:0[1-9]|1[0-2])\.[1-9][0-9]*', value):
        raise ValueError(T['bad'] + ' · VERSION')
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
        paths = git('ls-files', '-z', local=True).decode().split('\0')
        files = {n: read(n) for n in paths if n and n != INDEX}
        require(all(v is not None and not n.startswith(PRIVATE) for n, v in files.items()), INDEX)
        files['VERSION'] = tmp.read_bytes()
        index = Path(folder) / 'index'
        index.write_bytes(manifest(files))
        old = read(INDEX)
        atomic_copy(index, target(INDEX))
        try:
            atomic_copy(tmp, VERSION)
        except BaseException:
            if old is not None:
                index.write_bytes(old)
                atomic_copy(index, target(INDEX))
            raise
    print(T['done'], version)


def target(name):
    parts = name.split('/')
    path = ROOT
    for part in parts:
        if (part in ('', '.', '..') or part.rstrip(' .').lower() == '.git'
                or '\\' in part or ':' in part or part.endswith((' ', '.'))):
            raise ValueError(T['bad'] + ' · ' + name)
        path /= part
        if path.is_symlink() or (path.exists() and
                getattr(path.lstat(), 'st_file_attributes', 0) & 0x400):
            raise ValueError(T['protect'] + ' · ' + name)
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


# The exact completed snapshots are pinned. Intermediate uploads with the
# same VERSION are not releases. Later releases carry a complete digest index.
ANCHORS = {
    '2026.12.4': '9e6ec728117393751ac86b04cd91f35b032085bf',
    '2026.12.5': 'a1359b9619230a4bf8052f2fe7ee4de55a8c4736',
    '2026.12.6': 'b2872b9a4d83f48268dcbd68b9531081257edad2',
}
# Last complete 12.7 tree after two partial uploads with the same VERSION.
# Keep it outside ANCHORS so validate_release still requires its manifest.
RELEASE_7 = 'ceead58f00df8bd8b744267e8ca76c593b8a6ff7'
EARLY = '83458d9ad2a8a5188edb41cc41d17a8aed7f04d9'
BANNERS = {'speedy_s3_banner_01.png', 'speedy_s3_banner_02.png'}
INDEX = 'support/s3-release.sha256'
PACKAGE = Path(__file__).resolve().parents[1]
PROTECTED += ('support/toolchains.cfg/',)


def messages():
    rows = (PACKAGE / 'support/s3-update.lang').read_text(encoding='utf-8').splitlines()
    langs = rows[0].split('|')
    code = os.environ.get('LANG', 'en')[:2]
    pref = ROOT / 'support/configs/force_lang'
    if pref.is_file() and not pref.is_symlink():
        forced = pref.read_bytes()[:8].decode('ascii', 'ignore').strip()
        if forced in langs[1:]:
            code = forced
    col = langs.index(code) if code in langs[1:] else langs.index('en')
    return {row[0]: row[col] for row in (s.split('|') for s in rows[1:])}


def require(ok, detail='', key='bad'):
    if not ok:
        raise ValueError(T[key] + (' · ' + str(detail) if detail else ''))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read(name):
    path = target(name)
    if not path.exists():
        return None
    require(path.is_file() and path.stat().st_nlink == 1, name)
    return path.read_bytes()


def protected(name):
    return name.startswith(PROTECTED + PRIVATE) or name == 'oscamsource.url'


def program(entries):
    return {n: b for n, b in entries.items() if not protected(n)}


def manifest(files):
    return ''.join(f'{digest(data)}  {name}\n' for name, data in sorted(files.items())
                   if name != INDEX).encode('utf-8')


def snapshot(commit):
    entries = tree(commit)
    require({'s3', 'VERSION', 'support/functions/_update', 'support/s3-update.py'} <= entries.keys(), commit)
    require(len({n.casefold() for n in entries}) == len(entries), commit)
    for name, (mode, oid) in entries.items():
        require(mode in ('100644', '100755') and not name.startswith(PRIVATE)
                and name.isprintable(), name)
        target(name)
    ids = list(dict.fromkeys(oid for mode, oid in entries.values()))
    raw = sp.check_output(['git', '--git-dir=' + str(CACHE), 'cat-file', '--batch'],
                          input=('\n'.join(ids)+'\n').encode(), cwd=ROOT, env=git_env())
    import io
    stream = io.BytesIO(raw)
    blobs = {}
    for oid in ids:
        header = stream.readline().split()
        require(len(header) == 3 and header[:2] == [oid.encode(), b'blob'], oid)
        data = stream.read(int(header[2]))
        require(stream.read(1) == b'\n' and len(data) == int(header[2]), oid)
        blobs[oid] = data
    require(not stream.read(), commit)
    return {n: blobs[oid] for n, (_, oid) in entries.items()}


def version_of(files):
    raw = files['VERSION']
    require(raw is not None, 'VERSION')
    text = raw.decode('ascii').strip()
    parse_version(text)
    require(raw == (text+'\n').encode(), 'VERSION')
    return text


def validate_release(files, commit=None):
    version = version_of(files)
    if version in ANCHORS:
        require(commit == ANCHORS[version] or
                (version == '2026.12.4' and commit == EARLY), version)
    else:
        require(parse_version(version) > (2026, 12, 6), version)
        require(files.get(INDEX) == manifest(files), INDEX)
    return version


def ancestor(older, newer):
    try:
        git('merge-base', '--is-ancestor', older, newer)
    except sp.CalledProcessError:
        require(False, older, 'lineage')


def verify_local(files, optional=()):
    print(T['verify'], version_of(files))
    failed = []
    for name, expected in files.items():
        if protected(name):
            continue
        data = read(name)
        if data != expected and not (data is None and name in optional):
            failed.append(name)
    require(not failed, ', '.join(failed))


def historical(version, previous, tip):
    # Only a final snapshot on the verified first-parent chain can identify
    # a manual install. Never take the first matching VERSION string.
    if version in ANCHORS:
        commit = ANCHORS[version]
        if version == '2026.12.4' and previous == EARLY:
            early = snapshot(EARLY)
            if read('README.md') == early['README.md'] and all(read(n) is None for n in BANNERS):
                commit = EARLY
        ancestor(commit, tip)
    else:
        require(parse_version(version) > (2026, 12, 6), version)
        commits = git('rev-list', '--first-parent', tip, '^'+ANCHORS['2026.12.6']).decode().splitlines()
        matches = []
        last = None
        for revision in commits:
            value = git('show', revision+':VERSION')
            if value != last and value == (version+'\n').encode():
                matches.append(revision)
            last = value
        require(len(matches) == 1, version)
        commit = matches[0]
    if previous:
        ancestor(previous, commit)
    files = snapshot(commit)
    require(validate_release(files, commit) == version, version)
    return commit, files


def validate_code(name, path):
    if name == 's3' or name.startswith('support/functions/') or name.endswith('.sh'):
        sp.run(['bash', '-n', path], check=True)
    if name.endswith('.py'):
        compile(path.read_bytes(), name, 'exec')


def plan(old, new, stage, optional):
    changes = []
    removed = sorted(program(old).keys() - new.keys())
    require(not removed, ', '.join(removed))
    for name in sorted(new, key=lambda n: (n == 'VERSION', n)):
        if protected(name):
            # Report local differences without copying or logging personal content.
            path = target(name)
            if (not path.is_file() or path.stat().st_size != len(new[name])
                    or path.read_bytes() != new[name]):
                print(T['protect'], name)
            continue
        current = read(name)
        if current == new[name]:
            continue
        require(current == old.get(name) or (current is None and name in optional), name)
        dest = stage / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(new[name])
        dest.chmod(target(name).stat().st_mode & 0o777 if current is not None else 0o644)
        if name == 's3':
            dest.chmod(dest.stat().st_mode | 0o111)
        validate_code(name, dest)
        changes.append((name, current))
    return changes


T = messages()


def rollback():
    if not PENDING.exists():
        return
    record = json.loads(PENDING.read_text())
    folder = target(record['backup'])
    require(folder.parent == LOGS and folder.name.startswith('update_backup_'), folder, 'stop')
    require(read(record['backup']+'/manifest.json') == PENDING.read_bytes(), folder, 'stop')
    if installed() == record['commit']:
        for name, _, expected in record['files']:
            data = read(name)
            require(data is not None and digest(data) == expected, name, 'stop')
    else:
        require(installed() == record['previous'], folder, 'stop')
        actions = []
        for name, existed, expected in reversed(record['files']):
            require(not protected(name), name, 'stop')
            original = record['backup'] + '/original/' + name
            before = read(original) if existed else None
            if existed:
                require(before is not None, folder, 'stop')
                if 'originals' in record:
                    require(digest(before) == record['originals'][name], folder, 'stop')
            current = read(name)
            if current == before:
                continue
            require(current is not None and digest(current) == expected, str(folder)+' · '+name, 'stop')
            actions.append((name, original, before, current))
        for name, original, before, current in actions:
            require(read(name) == current, name, 'stop')
            if before is None:
                target(name).unlink()
            else:
                require(read(original) == before, folder, 'stop')
                atomic_copy(target(original), target(name))
            require(read(name) == before, name, 'stop')
        for name in record['directories']:
            path = target(name)
            if path.is_dir() and not any(path.iterdir()):
                path.rmdir()
        print(T['restore'])
    PENDING.unlink()


def install(changes, stage, commit, previous, files, source):
    folder = Path(tempfile.mkdtemp(prefix='update_backup_', dir=LOGS))
    dirs = set()
    for name, current in changes:
        dest = target(name)
        if current is not None:
            copy = folder / 'original' / name
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dest, copy)
            require(copy.read_bytes() == current, name)
        for parent in dest.parents:
            if parent.exists():
                break
            dirs.add(parent.relative_to(ROOT).as_posix())
    record = dict(commit=commit, previous=previous, version=version_of(files),
                  source=source, backup=folder.relative_to(ROOT).as_posix(),
                  originals={n: digest(data) for n, data in changes if data is not None},
                  files=[[n, data is not None, digest(files[n])] for n, data in changes],
                  directories=sorted(dirs, key=len, reverse=True))
    saved = folder / 'manifest.json'
    saved.write_text(json.dumps(record, indent=2))
    atomic_copy(saved, PENDING)
    try:
        require(json.loads(PENDING.read_text()) == record, folder)
        print(T['backup'], folder)
        for name, current in changes:
            require(read(name) == current and (stage / name).read_bytes() == files[name], name)
            atomic_copy(stage / name, target(name))
            require(read(name) == files[name], name)
            print(T['write'], name)
        verify_local(files)
        require(installed() == previous, REF)
        if commit:
            git('update-ref', REF, commit, previous or '0' * len(commit))
        PENDING.unlink()
    except BaseException:
        rollback()
        raise


def package_files():
    # The caller verifies the distributed archive before running its installer.
    # Require every listed file to come from the update or the pinned 12.6 base.
    anchor = ANCHORS['2026.12.6']
    files = snapshot(anchor)
    index = (PACKAGE / INDEX).read_bytes()
    for line in index.decode('utf-8').splitlines():
        checksum, name = line.split('  ', 1)
        target(name)
        require(not name.startswith(PRIVATE) and name != INDEX, name)
        src = PACKAGE / name
        if src.exists():
            require(src.resolve() == src and src.is_file(), name)
            files[name] = src.read_bytes()
        require(name in files and digest(files[name]) == checksum, name)
    files[INDEX] = index
    require(validate_release(files) == (PACKAGE / 'VERSION').read_text().strip(), INDEX)
    require(parse_version(version_of(files)) >= (2026, 12, 7), INDEX)
    return files


def update(package=False):
    rollback()
    print(T['history'])
    previous = installed()
    anchor = ANCHORS['2026.12.6']
    if package:
        # The delta is still based on 12.6. For a 12.7 installation the
        # history check must also reach its completed, verified snapshot.
        local = version_of({'VERSION': read('VERSION')})
        tip = RELEASE_7 if local == '2026.12.7' or previous == RELEASE_7 else anchor
        try:
            git('cat-file', '-e', tip+'^{commit}')
        except sp.CalledProcessError:
            git('fetch', '--no-tags', REMOTE, 'refs/heads/master')
            ancestor(tip, 'FETCH_HEAD')
    else:
        git('fetch', '--no-tags', REMOTE, 'refs/heads/master')
        tip = git('rev-parse', '--verify', 'FETCH_HEAD^{commit}').decode().strip()
    git('fsck', '--strict', '--no-dangling', tip)
    ancestor(anchor, tip)
    require(git('rev-parse', '--is-shallow-repository').strip() == b'false', REF, 'lineage')
    if previous:
        ancestor(previous, tip)
        validate_release(snapshot(previous), previous)
    new = package_files() if package else snapshot(tip)
    incoming = validate_release(new, None if package else tip)
    local = version_of({'VERSION': read('VERSION')})
    require(parse_version(local) <= parse_version(incoming), local, 'wait')
    if package and local == incoming:
        verify_local(new)
        print(T['current'], incoming)
        return
    source, old = historical(local, previous, tip)
    optional = BANNERS if previous == EARLY and local in ('2026.12.5', '2026.12.6') else set()
    verify_local(old, optional)
    if previous != source:
        print(T['manual'], local, source)
    if not package and previous == tip:
        require(source == tip, local)
        print(T['current'], incoming)
        return
    with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
        stage = Path(tmp) / 'files'
        changes = plan(old, new, stage, optional)
        verify_local(old, optional)
        install(changes, stage, None if package else tip, previous, new, source)
    print(T['done'], incoming, 'ZIP' if package else tip)


def interrupted(*_):
    raise InterruptedError(T['abort'])


def run():
    os.chdir(ROOT)
    if sys.argv[1:] == ['--prepare-release']:
        prepare_release()
        return
    require(not sys.argv[1:] or external, 'arguments')
    require((ROOT / 's3').is_file() and target('support').is_dir(), ROOT)
    require(not external or (PACKAGE != ROOT and ROOT not in PACKAGE.parents
                             and PACKAGE not in ROOT.parents), ROOT)
    target('support/.s3-update').mkdir(exist_ok=True)
    target('support/logs').mkdir(exist_ok=True)
    target('support/.s3-update/pending.json')
    require(not (CACHE / 'info/grafts').exists(), CACHE, 'lineage')
    with target('support/.s3-update/update.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if not target('support/.s3-update/HEAD').exists():
            git('init', '--bare', '--quiet', str(CACHE))
        signal.signal(signal.SIGTERM, interrupted)
        signal.signal(signal.SIGHUP, interrupted)
        update(external)


if __name__ == '__main__':
    try:
        run()
    except sp.CalledProcessError as error:
        print(T['error'], T['git'], error.cmd[-1] if error.cmd[0] == 'bash' else error.returncode)
        sys.exit(1)
    except (OSError, ValueError, SyntaxError, KeyError, TypeError, KeyboardInterrupt) as error:
        print(T['error'], error)
        sys.exit(1)
