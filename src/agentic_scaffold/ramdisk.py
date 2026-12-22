"""Small Linux newc archive writer. Only the job's contents vary at launch."""

import stat


def archive(entries):
    data = bytearray()
    for number, (name, mode, payload) in enumerate([*entries, ("TRAILER!!!", 0, b"")], 1):
        raw = name.encode("utf-8") + b"\0"
        major, minor = (5, 1) if name == "dev/console" else (0, 0)
        fields = (number, mode, 0, 0, 1, 0, len(payload), 0, 0, major, minor, len(raw), 0)
        data.extend(b"070701" + b"".join(f"{field:08x}".encode() for field in fields))
        data.extend(raw)
        data.extend(b"\0" * (-len(data) % 4))
        data.extend(payload)
        data.extend(b"\0" * (-len(data) % 4))
    data.extend(b"\0" * (-len(data) % 512))
    return data


def job_archive(job):
    return archive([("request.json", stat.S_IFREG | 0o400, job)])
