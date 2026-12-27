"""Wrap only the displayed copy. Keep dialog's native scrolling and exit status."""
import os
import signal
import sys
import unicodedata

width = int(sys.argv[1])


def wrap(raw):
    if len(raw) <= width and b'\t' not in raw and raw.isascii():
        return raw
    text = raw.decode('utf-8', 'surrogateescape').expandtabs(8)
    # Break prose at spaces. Split uninterrupted paths and hashes by cell width.
    pieces = []
    start = used = boundary = prior = 0
    for i, char in enumerate(text):
        cells = 0 if unicodedata.combining(char) else 1 + (unicodedata.east_asian_width(char) in 'WF')
        if used + cells > width:
            if boundary > start:
                pieces.append(text[start:boundary])
                start = boundary
                used -= prior
            if used + cells > width:
                pieces.append(text[start:i])
                start = i
                used = 0
        used += cells
        if char == ' ':
            boundary, prior = i + 1, used
    pieces.append(text[start:])
    return '\n'.join(pieces).encode('utf-8', 'surrogateescape')


def display(source, dest):
    for line in source:
        dest.write(wrap(line.rstrip(b'\r\n')) + b'\n')


if len(sys.argv) == 3:
    margin = int(sys.argv[2])

    def resize(*_):
        global width
        try:
            columns = os.get_terminal_size(2).columns
            if columns > margin + 6:
                width = columns - margin - 6
        except OSError:
            pass

    signal.signal(signal.SIGWINCH, resize)
    signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    display(sys.stdin.buffer, sys.stdout.buffer)
else:
    # A textbox requires a seekable file. Never rewrite the original log.
    args = sys.argv[2:]
    index = args.index('--textbox') + 1
    try:
        with open(args[index], 'rb') as source:
            fd = os.memfd_create('s3-view', 0)
            path = '/proc/self/fd/%d' % fd
            if os.path.exists(path):
                with os.fdopen(fd, 'wb', closefd=False) as dest:
                    display(source, dest)
                os.lseek(fd, 0, os.SEEK_SET)
                args[index] = path
    except (AttributeError, OSError):
        pass
    os.execv(args[0], args)
