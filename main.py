#!/usr/bin/env python3
"""The One-Sentence Dev Horror Story -- make.fun entry.

A small Python program that writes one developer horror story to
$MAKEFUN_OUTPUT_DIR/entry.txt (default /output): a single sentence
of 135 characters about an rm -rf in the wrong folder on a Friday
night, and the backup that was supposed to save us -- which had
been failing silently for six months.

Before anything is written, the story is measured against the
competition gate: UTF-8 text, 1 to 200 characters, exactly one
sentence on one line, more than whitespace. The file itself lands
through a temporary file in the same directory followed by
os.replace, so the output is either the complete entry or nothing
new at all. Runs are deterministic: the same bytes, mode 0644,
every time.

Standard library only; Python 3.13.
"""

import os
import sys
import tempfile
from pathlib import Path

ENTRY = (
    "I ran rm -rf in the wrong folder on Friday night, and the backup "
    "that was supposed to save us had been failing silently for six months."
)

OUTPUT_ENV = "MAKEFUN_OUTPUT_DIR"
DEFAULT_OUTPUT_DIR = "/output"
MAX_CHARS = 200


def find_problems(text):
    """Check *text* against the gate; return a list of complaints.

    An empty list means the story passes. Each complaint names the
    rule that broke, so a bad story fails loudly instead of writing
    a file the gate would reject.
    """
    complaints = []
    if not isinstance(text, str):
        return ["story must be text, got %s" % type(text).__name__]
    if not text:
        complaints.append("story is blank")
    elif not text.strip():
        complaints.append("story is only whitespace")
    if len(text) > MAX_CHARS:
        complaints.append(
            "story runs %d characters; the cap is %d" % (len(text), MAX_CHARS)
        )
    if text.count(".") != 1 or not text.endswith("."):
        complaints.append("story is not one sentence (needs a single trailing full stop)")
    if "\n" in text or "\r" in text:
        complaints.append("story spans more than one line")
    for position, ch in enumerate(text):
        if ord(ch) < 0x20 or ord(ch) == 0x7F:
            complaints.append(
                "story holds a control character at position %d" % position
            )
            break
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        complaints.append("story cannot be encoded as UTF-8")
    return complaints


def pick_output_dir():
    """Work out where entry.txt goes.

    $MAKEFUN_OUTPUT_DIR wins when it names something; an unset or
    blank value falls back to /output. A value that points at an
    existing file is refused at once, with a clear error, rather
    than failing halfway through the write.
    """
    raw = os.environ.get(OUTPUT_ENV)
    if raw is None or not raw.strip():
        return Path(DEFAULT_OUTPUT_DIR)
    chosen = Path(raw.strip())
    if chosen.exists() and not chosen.is_dir():
        raise NotADirectoryError(
            "%s points at a file, not a directory: %r" % (OUTPUT_ENV, raw)
        )
    return chosen


def drop_stale_temps(directory):
    """Delete leftover temp files from our own earlier runs.

    Only files with our own prefix and suffix are touched, so
    anything else in the output directory is left alone. A file
    that cannot be removed is ignored: a stray temp file is
    harmless, and stopping the run over it would be worse.
    """
    for path in directory.iterdir():
        if path.name.startswith(".entry-") and path.name.endswith(".tmp"):
            try:
                path.unlink()
            except OSError:
                pass


def store_atomically(directory, text):
    """Put *text* into entry.txt, atomically and verifiably.

    The bytes go to a fresh temp file in the same directory, are
    flushed to disk, and are read back and compared before the
    temp file replaces entry.txt. The directory itself is then
    flushed so the rename is durable. Any failure removes the
    temp file and raises, leaving the previous entry.txt intact.
    """
    directory.mkdir(parents=True, exist_ok=True)
    drop_stale_temps(directory)
    data = text.encode("utf-8")
    fd, tmp_name = tempfile.mkstemp(prefix=".entry-", suffix=".tmp", dir=directory)
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if tmp_path.read_bytes() != data:
            raise ValueError("written bytes do not match the story")
        os.chmod(tmp_path, 0o644)
        os.replace(tmp_path, directory / "entry.txt")
        os.chmod(directory / "entry.txt", 0o644)
        dir_fd = os.open(directory, os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    except BaseException:
        try:
            tmp_path.unlink()
        except OSError:
            pass
        raise


def run():
    """Validate the story, then publish it; return a process exit code."""
    complaints = find_problems(ENTRY)
    if complaints:
        for complaint in complaints:
            print("story rejected: %s" % complaint, file=sys.stderr)
        return 1
    store_atomically(pick_output_dir(), ENTRY)
    print("wrote %d characters to entry.txt" % len(ENTRY))
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
