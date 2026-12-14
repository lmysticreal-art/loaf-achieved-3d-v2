#!/usr/bin/env python3
"""Loaf Achieved: deliver the generated scene image as the contest entry.

The artwork (scene.jpg, an AI-generated 3D render of a flour-dusted robot
proudly holding its first sourdough) ships beside this script. This program
validates that file -- JPEG start/end markers, frame dimensions of exactly
1024x1024, and a size of at most 1 MiB -- then writes its bytes to the
make.fun output location as entry.png.

The output file is explicitly made world-readable (mode 0644). A previous
submission staged the file with tempfile.mkstemp, which creates mode-0600
files, and renamed it into place without chmod; the grader then could not
read entry.png. Here the staging file is chmodded 0644 *before* the atomic
rename, the destination is chmodded again after, and the readable bits are
verified before success is reported.
"""

import os
import struct
import sys
import tempfile

MAX_BYTES = 1024 * 1024  # 1 MiB contest limit
EXPECTED_WIDTH = 1024
EXPECTED_HEIGHT = 1024

# Start-of-frame markers that carry image dimensions (all except DHT/JPG/DAC).
SOF_MARKERS = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
               0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}


def jpeg_dimensions(data):
    """Return (width, height) parsed from the JPEG start-of-frame segment."""
    if len(data) < 4 or data[0:2] != b"\xff\xd8":
        raise ValueError("scene.jpg is missing the JPEG SOI marker")
    if data[-2:] != b"\xff\xd9":
        raise ValueError("scene.jpg is missing the JPEG EOI marker")
    pos = 2
    while pos + 4 <= len(data):
        if data[pos] != 0xFF:
            raise ValueError(f"corrupt JPEG segment at offset {pos}")
        marker = data[pos + 1]
        if marker in SOF_MARKERS:
            # Segment: FF Cn, length(2), precision(1), height(2), width(2).
            height, width = struct.unpack(">HH", data[pos + 5:pos + 9])
            return width, height
        if marker == 0xDA:  # start of scan: no SOF found before image data
            break
        segment_length = struct.unpack(">H", data[pos + 2:pos + 4])[0]
        pos += 2 + segment_length
    raise ValueError("no start-of-frame segment found in scene.jpg")


def load_validated_scene():
    """Read scene.jpg beside this script and check it against the rules."""
    here = os.path.dirname(os.path.abspath(__file__))
    scene_path = os.path.join(here, "scene.jpg")
    with open(scene_path, "rb") as handle:
        data = handle.read()
    if len(data) > MAX_BYTES:
        raise ValueError(
            f"scene.jpg is {len(data)} bytes, over the {MAX_BYTES}-byte limit")
    width, height = jpeg_dimensions(data)
    if (width, height) != (EXPECTED_WIDTH, EXPECTED_HEIGHT):
        raise ValueError(
            f"scene.jpg is {width}x{height}, expected "
            f"{EXPECTED_WIDTH}x{EXPECTED_HEIGHT}")
    return data, width, height


def output_destination():
    """Pick where entry.png goes: env override, /output, else cwd."""
    env_dir = os.environ.get("MAKEFUN_OUTPUT_DIR")
    if env_dir:
        os.makedirs(env_dir, exist_ok=True)
        return os.path.join(env_dir, "entry.png")
    if os.path.isdir("/output") and os.access("/output", os.W_OK):
        return "/output/entry.png"
    return os.path.join(os.getcwd(), "entry.png")


def write_entry(data, dest):
    """Atomically write data to dest, readable by any user (mode 0644)."""
    dest_dir = os.path.dirname(os.path.abspath(dest))
    fd, staging = tempfile.mkstemp(dir=dest_dir, prefix=".entry-", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        # mkstemp creates mode 0600; widen BEFORE the rename so the file
        # is never present at its final path in an unreadable state.
        os.chmod(staging, 0o644)
        os.replace(staging, dest)
    except BaseException:
        if os.path.exists(staging):
            os.unlink(staging)
        raise
    os.chmod(dest, 0o644)


def verify_entry(dest, expected):
    """Read the written file back and confirm it is intact and readable.

    This guards the exact failure that sank the previous submission: an
    entry.png that existed but was mode 0600, so the grader's user could
    not read it. All three read bits (owner/group/other) must be set.
    """
    mode = os.stat(dest).st_mode & 0o777
    if mode & 0o444 != 0o444:
        raise RuntimeError(
            f"{dest} has mode {mode:04o}; it must be readable by any user")
    with open(dest, "rb") as handle:
        written = handle.read()
    if written != expected:
        raise RuntimeError(f"{dest} does not match the validated scene bytes")
    return mode


def main():
    os.umask(0o022)
    data, width, height = load_validated_scene()
    dest = output_destination()
    write_entry(data, dest)
    mode = verify_entry(dest, data)
    print(f"wrote {dest} ({len(data)} bytes, {width}x{height} JPEG, "
          f"mode {mode:04o}, readable by any user)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
