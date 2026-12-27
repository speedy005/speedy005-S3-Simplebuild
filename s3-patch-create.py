"""S3 adapter for OSCam Patch Manager New 3.2.5 classic and scoped Git exports.

The comparison, independent validation and patch header follow git_patch.py,
workflow_comparison.py and patch_format.py. No PyQt or separate manager required.
"""
from contextlib import contextmanager
from datetime import datetime
import fcntl
import hashlib
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile

def messages(language):
    rows = Path(__file__).with_suffix(".lang").read_text(encoding="utf-8").splitlines()
    languages = rows[0].split("|")
    column = languages.index(language) if language in languages[1:] else languages.index("en")
    return {row[0]: row[column] for row in (line.split("|") for line in rows[1:])}


T = messages(os.environ.get("S3_PATCH_LANG", "en"))


def describe(error):
    if isinstance(error, OSError) and error.errno is not None:
        return f"{T['io']} ({error.errno}) · {error.filename or ''}"
    if isinstance(error, UnicodeError):
        return T["format"]
    return str(error)


UPSTREAM = "https://github.com/speedy005/oscam-git"
TARGET = "https://github.com/speedy005/oscam-emu-new"
BRANCH = "master"
SCOPE = (".", ":!.github", ":!.gitlab", ":!emu")
_EXCLUDED = {b".github", b".gitlab", b"emu"}
_OID = re.compile(r"[0-9a-f]{40}")


def _environment():
    # Ignore ambient Git overrides, credentials and presentation settings.
    env = {k: v for k, v in os.environ.items()
           if not k.upper().startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_TERMINAL_PROMPT="0", GIT_NO_REPLACE_OBJECTS="1",
               LC_ALL="C", LANG="C", LANGUAGE="C")
    return env


def _run(git, repo, *args, data=None, timeout=180, local_fetch=False):
    result = subprocess.run(
        [git, "-c", "credential.helper=", "-c", "core.hooksPath=" + os.devnull,
         "-c", "protocol.ext.allow=never", "-c",
         "protocol.file.allow=" + ("always" if local_fetch else "never"),
         *args], cwd=repo, env=_environment(), input=data,
        stdin=subprocess.DEVNULL if data is None else None, capture_output=True,
        timeout=timeout, check=False,
    )
    if result.returncode:
        # Do not expose environment data or remote response contents.
        raise RuntimeError(f"{T['git']} · git {args[0]} ({result.returncode})")
    return result.stdout


def _oid(raw):
    value = raw.decode("ascii").strip()
    if not _OID.fullmatch(value):
        raise ValueError(T["oid"])
    return value


def _scope_tree(git, repo, ref, classic):
    raw = _run(git, repo, "ls-tree", "-r", "-z", ref)
    rows = {}
    for entry in raw.split(b"\0"):
        if not entry:
            continue
        meta, path = entry.split(b"\t", 1)
        if classic or path.split(b"/", 1)[0] not in _EXCLUDED:
            rows[path] = meta
    return rows


def compare(git, repo, base, target, scratch, classic=False):
    """Compare two already-inspected commits. No remote or working-tree writes."""
    if not all(_OID.fullmatch(x) for x in (base, target)):
        raise ValueError(T["oid"])
    if any(_oid(_run(git, repo, "rev-parse", "--verify", x+"^{commit}")) != x
           for x in (base, target)):
        raise ValueError(T["oid"])
    body = _run(git, repo, "diff", "--binary", "--full-index", "--no-color",
                "--no-ext-diff", "--no-textconv", "--no-renames" if classic else "--find-renames=50%",
                "--src-prefix=a/", "--dst-prefix=b/", "--unified=3",
                "--diff-algorithm=myers", "--submodule=short",
                "--ignore-submodules=none", base, target, "--", *(() if classic else SCOPE))
    expected = _scope_tree(git, repo, target, classic)
    if not body:
        if _scope_tree(git, repo, base, classic) != expected:
            raise RuntimeError(T["tree"])
        return None
    if not body.startswith(b"diff --git "):
        raise RuntimeError(T["format"])
    verify = scratch / "verify"
    verify.mkdir()
    _run(git, verify, "init", "--quiet", "--template=")
    _run(git, verify, "fetch", "--quiet", "--no-tags",
         "--no-recurse-submodules", "--depth=1", str(repo.resolve()), base, local_fetch=True)
    _run(git, verify, "read-tree", base)
    _run(git, verify, "apply", "--cached", "--check", "--binary",
         "--whitespace=nowarn", "-", data=body)
    _run(git, verify, "apply", "--cached", "--binary",
         "--whitespace=nowarn", "-", data=body)
    tree = _oid(_run(git, verify, "write-tree"))
    if _scope_tree(git, verify, tree, classic) != expected:
        raise RuntimeError(T["tree"])
    # Excluded entries must remain those of the source tree.
    def all_entries(where, ref):
        return {row.split(b"\t", 1)[1]: row.split(b"\t", 1)[0]
                for row in _run(git, where, "ls-tree", "-r", "-z", ref).split(b"\0")
                if row}
    base_excluded = {p: m for p,m in all_entries(repo,base).items()
                     if p.split(b"/",1)[0] in _EXCLUDED}
    actual_excluded = {p: m for p,m in all_entries(verify,tree).items()
                       if p.split(b"/",1)[0] in _EXCLUDED}
    if not classic and base_excluded != actual_excluded:
        raise RuntimeError(T["excluded"])
    _run(git, verify, "apply", "--cached", "--reverse", "--check", "--binary",
         "--whitespace=nowarn", "-", data=body)
    return body, tree


def application_header(git, repo, base, target, author, classic, *, now=None):
    """Use the existing wire-format serializer with exact, isolated Git reads."""
    if not all(_OID.fullmatch(x) for x in (base, target)):
        raise ValueError(T["oid"])
    if not author or not author.isprintable() or len(author) > 255:
        raise ValueError(T["name"])

    def definition(commit, filename, name, pattern):
        raw = _run(git, repo, "show", f"{commit}:{filename}")
        matches = re.findall(rb"(?m)^[ \t]*#[ \t]*define[ \t]+"+name+
                             rb"\b([^\r\n]*)", raw)
        if len(matches) != 1 or not re.fullmatch(pattern, matches[0].strip()):
            raise ValueError(T["metadata"] + " · " + str(name.decode("ascii")))
        return matches[0].strip().decode("ascii")

    version = definition(base, "globals.h", b"CS_VERSION",
                         rb'"[0-9]+\.[0-9]+\.[0-9]+-[0-9]+"')[1:-1]
    revision = "802" if classic else definition(target, "module-emulator-osemu.h", b"EMU_VERSION", rb"[0-9]+")
    commit_date = datetime.fromisoformat(
        _run(git, repo, "show", "-s", "--format=%cI", base).decode("ascii").strip())
    now = now or datetime.now()
    header = machine_header(f"{version}-{revision}", base[:8],
                       (now if classic else commit_date).strftime("%Y-%m-%d"), author, now.strftime("%d/%m/%Y"))
    return header + f"patch base commit: {base}\n"


def format_export(header, base, target, tree, body, project, branch, classic):
    """Preserve the application's real header, and add verified metadata only."""
    if not all(_OID.fullmatch(x) for x in (base,target,tree)):
        raise ValueError(T["oid"])
    if not isinstance(header, str) or "\0" in header or "\r" in header:
        raise ValueError(T["format"])
    lines = header.strip().splitlines()
    if (len(lines) != 4 or
        not re.fullmatch(r"patch version: \d+\.\d+\.\d+-\d+-\d+ \("+base[:8]+r"\)", lines[0]) or
        not re.fullmatch(r"patch date: \d{4}-\d{2}-\d{2}", lines[1]) or
        not re.fullmatch(r"patch modified by .+ \(\d{2}/\d{2}/\d{4}\)", lines[2]) or
        lines[3] != "patch base commit: " + base):
        raise ValueError(T["format"])
    lines.extend((f"patch target commit: {target}",
                  f"patch streamboard url: {UPSTREAM}",
                  f"patch emu repository url: {project}",
                  f"patch emu branch: {branch}"))
    if not classic:
        lines.append(f"patch validated tree: {tree}")
    return ("\n".join(lines)+"\n\n").encode("utf-8") + body


def machine_header(version, commit, date, modifier, modified):
    """The first line is a protocol field used by both upload validators."""
    if any(c in str(field) for field in (version, commit, date, modifier, modified)
           for c in "\n\r\0"):
        raise ValueError(T["format"])
    return (f"patch version: {version} ({commit})\n"
            f"patch date: {date}\n"
            f"patch modified by {modifier} ({modified})\n")


LIMIT = 64 * 1024 * 1024
AUTO = re.compile(r"oscam-emu\.patch\.auto\.([0-9a-f]{64})\.bak")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def unchanged(path, info):
    current = path.lstat()
    return (os.path.samestat(current, info) and current.st_nlink == 1
            and current.st_size == info.st_size and current.st_mtime_ns == info.st_mtime_ns
            and current.st_ctime_ns == info.st_ctime_ns)


def read(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > LIMIT
            or info.st_uid != os.getuid()):
        raise OSError(T["unsafe"] + " · " + str(path))
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb") as f:
        if not os.path.samestat(info, os.fstat(f.fileno())):
            raise OSError(T["changed"] + " · " + str(path))
        data = f.read(LIMIT + 1)
    if len(data) != info.st_size or not unchanged(path, info):
        raise OSError(T["changed"] + " · " + str(path))
    return data


@contextmanager
def stage(folder, data):
    with tempfile.NamedTemporaryFile(dir=folder, prefix=".s3-", delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
            f.close()
            check = read(tmp)
            if check != data or digest(check) != digest(data):
                raise OSError(T["check"] + " · " + str(tmp))
            yield tmp
        finally:
            if tmp.exists():
                tmp.unlink()


def publish(target, payload, expected):
    folder = target.parent
    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if not os.path.samestat(os.fstat(fd), folder.lstat()) or read(target) != expected:
            raise OSError(T["changed"] + " · " + str(target))
        if expected == payload:
            print("100 %", T["same"])
            return
        if not payload or len(payload) > LIMIT:
            raise ValueError(T["size"])
        with stage(folder, payload) as candidate:
            if expected:
                checksum = digest(expected)
                backup = folder / f"{target.name}.auto.{checksum}.bak"
                print("85 %", T["backup"], backup)
                if read(backup) is None:
                    with stage(folder, expected) as saved:
                        os.link(saved, backup)
                saved = read(backup)
                if saved != expected or digest(saved) != checksum:
                    raise OSError(T["check"] + " · " + str(backup) + " · SHA-256")
                print("90 %", T["verified"], "· SHA-256", checksum)
            if read(target) != expected or read(candidate) != payload:
                raise OSError(T["changed"] + " · " + str(target))
            if expected is None:
                os.link(candidate, target)
            else:
                os.replace(candidate, target)
        if read(target) != payload:
            raise OSError(T["check"] + " · " + str(target))
        print("95 %", T["saved"], target, "· SHA-256", digest(payload))
        if expected:
            for old in folder.iterdir():
                match = AUTO.fullmatch(old.name)
                if not match or old == backup:
                    continue
                try:
                    info = old.lstat()
                    data = read(old)
                    if not data or digest(data) != match[1]:
                        print(T["kept"], old)
                        continue
                    if read(backup) != expected or read(target) != payload:
                        raise RuntimeError(T["cleanup"])
                    if not unchanged(old, info):
                        raise OSError(T["changed"])
                    old.unlink()
                    print(T["removed"], old)
                except OSError as exc:
                    print(T["kept"], old, describe(exc))
        print("100 %", T["done"])
    finally:
        os.close(fd)


def main(mode, local, output, author, source="speedy005/oscam-emu-new", branch="master", pin=""):
    classic = mode == "CLASSIC"
    root = Path(__file__).resolve().parent
    folder = Path(output)
    local = Path(local)
    if (mode not in ("CLASSIC", "COMPARE") or folder != root / "patches"
            or folder.resolve(strict=True) != folder or local != root.parent / "oscam-git"
            or local.resolve(strict=True) != local or not (local / ".git").is_dir()):
        raise ValueError(T["folder"])
    author = author.strip()
    if not author or not author.isprintable() or len(author) > 255:
        raise ValueError(T["name"])
    if not classic:
        source, branch, pin = "speedy005/oscam-emu-new", BRANCH, ""
    pin = pin.strip().lower()
    if pin and not _OID.fullmatch(pin):
        raise ValueError(T["pin"])
    if (not re.fullmatch(r"[a-zA-Z0-9-]+/[a-zA-Z0-9_-][a-zA-Z0-9_.-]*", source)
            or not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9._/-]*", branch)):
        raise ValueError(T["ref"])
    project = "https://github.com/" + source if classic else TARGET
    target = folder / "oscam-emu.patch"
    git = "git"
    head = _oid(_run(git, local, "rev-parse", "--verify", "HEAD^{commit}"))
    print("5 %", T["source"], local, head)
    print(T["dest"], target)
    print(T["author"], author)
    origin = _run(git, local, "config", "--get", "remote.origin.url").decode().strip()
    if origin not in (UPSTREAM, UPSTREAM + ".git"):
        raise ValueError(T["origin"])
    old = read(target)
    if old is not None:
        if not old:
            raise ValueError(T["badold"])
        try:
            _run(git, local, "apply", "--stat", "--binary", "-", data=old)
        except RuntimeError as exc:
            raise ValueError(T["badold"]) from exc
    with tempfile.TemporaryDirectory(prefix="s3-patch-") as tmp:
        scratch = Path(tmp)
        repo = scratch / "comparison"
        repo.mkdir()
        _run(git, repo, "init", "--quiet", "--template=")
        _run(git, repo, "check-ref-format", "refs/heads/" + branch)

        def fetch(url, ref):
            _run(git, repo, "fetch", "--quiet", "--no-tags", "--no-recurse-submodules",
                 "--depth=1", url, ref)
            return _oid(_run(git, repo, "rev-parse", "FETCH_HEAD^{commit}"))

        print("15 %", T["base"], UPSTREAM, head if classic else "master")
        base = fetch(UPSTREAM, head if classic else "refs/heads/master")
        if base != head:
            raise ValueError(T["stale"])
        print("35 %  EMU", project, branch, pin)
        if pin:
            _run(git, repo, "fetch", "--no-tags", "--no-recurse-submodules",
                 project, "refs/heads/" + branch)
            tip = _oid(_run(git, repo, "rev-parse", "FETCH_HEAD^{commit}"))
        else:
            tip = fetch(project, "refs/heads/" + branch)
        end = tip
        if pin and pin != tip:
            print(T["ancestry"])
            try:
                _run(git, repo, "merge-base", "--is-ancestor", pin, tip)
            except RuntimeError as exc:
                raise ValueError(T["notfound"]) from exc
            end = _oid(_run(git, repo, "rev-parse", pin + "^{commit}"))
        if pin and end != pin:
            raise ValueError(T["oid"])
        print("45 %", T["selected" if pin else "latest"], end)
        print("55 %", T["verify"], base, end)
        result = compare(git, repo, base, end, scratch, classic)
        if not result:
            print("100 %", T["empty"])
            return
        body, tree = result
        header = application_header(git, repo, base, end, author, classic)
        data = format_export(header, base, end, tree, body, project, branch, classic)
        path = scratch / target.name
        path.write_bytes(data)
        print("75 %", T["patch"], path)
        if read(path) != data:
            raise OSError(T["changed"] + " · " + str(path))
        try:
            _run(git, local, "apply", "--check", "-p1", "--binary", "--whitespace=nowarn", "-", data=data)
        except RuntimeError as exc:
            raise ValueError(T["conflict"]) from exc

        for url, ref, oid in [(project, branch, tip)] + ([] if classic else [(UPSTREAM, BRANCH, base)]):
            remote = _run(git, repo, "ls-remote", "--refs", "--exit-code", url, "refs/heads/" + ref)
            if remote.decode().split() != [oid, "refs/heads/" + ref]:
                raise ValueError(T["retry"])
        if _oid(_run(git, local, "rev-parse", "HEAD")) != head:
            raise ValueError(T["retry"])
        publish(target, data, old)


if __name__ == "__main__":
    try:
        main(*sys.argv[1:])
    except subprocess.TimeoutExpired:
        sys.exit(T["error"] + " · " + T["timeout"])
    except (OSError, ValueError, RuntimeError) as error:
        sys.exit(T["error"] + " · " + describe(error))
