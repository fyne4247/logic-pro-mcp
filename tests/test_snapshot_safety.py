import json
import struct

import pytest

from logic_mcp.snapshot import read_file, write_json_exclusive


def _chunk(tag: bytes, head: bytes, body: bytes) -> bytes:
    return tag[::-1] + head + struct.pack("<Q", len(body)) + body


def test_snapshot_file_is_private_and_does_not_replace_existing_file(tmp_path):
    output = tmp_path / "snapshot.json"

    assert write_json_exclusive(str(output), {"tracks": []}) == str(output)
    assert json.loads(output.read_text(encoding="utf-8")) == {"tracks": []}
    assert output.stat().st_mode & 0o777 == 0o600

    with pytest.raises(FileExistsError):
        write_json_exclusive(str(output), {"replacement": True})
    assert json.loads(output.read_text(encoding="utf-8")) == {"tracks": []}


def test_snapshot_file_does_not_follow_symlink(tmp_path):
    target = tmp_path / "target.json"
    target.write_text("keep", encoding="utf-8")
    link = tmp_path / "snapshot.json"
    link.symlink_to(target)

    with pytest.raises(FileExistsError):
        write_json_exclusive(str(link), {"tracks": []})
    assert target.read_text(encoding="utf-8") == "keep"


def test_invalid_zero_numerator_time_signature_is_ignored(tmp_path):
    head = bytearray(24)
    head[2] = 1
    body = bytearray(16)
    body[0] = 0x30
    body[12] = 0
    project = tmp_path / "ProjectData"
    project.write_bytes(bytes(24) + _chunk(b"EvSq", bytes(head), bytes(body)))

    assert read_file(str(project)) == {"tracks": [], "mixer_order": []}


def test_malformed_chunk_length_is_rejected(tmp_path):
    head = bytes(24)
    project = tmp_path / "ProjectData"
    project.write_bytes(bytes(24) + b"qSvE" + head + struct.pack("<Q", 100) + b"short")

    with pytest.raises(ValueError, match="bad chunk length"):
        read_file(str(project))


def test_unreadable_live_headers_do_not_produce_empty_success(monkeypatch):
    from logic_mcp import snapshot
    monkeypatch.setattr(snapshot.L, "main_window", lambda _: object())
    monkeypatch.setattr(snapshot.L, "tracks_area", lambda _: object())
    monkeypatch.setattr(snapshot.L, "track_items", lambda _: [])
    monkeypatch.setattr(snapshot.ax, "children", lambda _: [])
    with pytest.raises(RuntimeError, match="track headers"):
        snapshot.take(object(), 123)
