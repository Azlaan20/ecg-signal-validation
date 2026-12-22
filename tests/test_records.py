import struct
import zipfile

import numpy as np
import pytest

from ecgval.records import Archive, decode_212, parse_annotations, parse_header


def encode_212(v):
    v = np.asarray(v) & 0xFFF
    return b"".join(bytes([a & 0xFF, (a >> 8) | (b >> 8) << 4, b & 0xFF]) for a, b in v.tolist())


def ann(code, step):
    return struct.pack("<H", code << 10 | step)


@pytest.fixture
def folder(tmp_path):
    raw = np.column_stack([np.arange(-50, 50) * 20, np.full(100, 1024)])
    raw[7, 0] = -2048
    sums = [((int(c.sum()) + 32768) % 65536) - 32768 for c in raw.T]
    (tmp_path / "1.dat").write_bytes(encode_212(raw))
    (tmp_path / "1.hea").write_text(
        f"1 2 360 100\n1.dat 212 200 11 1024 {raw[0, 0]} {sums[0]} 0 MLII\n"
        f"1.dat 212 200 11 1024 1024 {sums[1]} 0 V1\n# x\n"
    )
    skip = struct.pack("<HHH", 59 << 10, 0, 40)
    aux = struct.pack("<H", 63 << 10 | 3) + b"(N\0\0"
    data = ann(28, 5) + aux + ann(1, 5) + skip + ann(5, 0) + ann(32, 10) + ann(33, 20) + ann(14, 1) + b"\0\0"
    (tmp_path / "1.atr").write_bytes(data)
    return tmp_path, raw


def test_record_from_folder_and_zip(folder, tmp_path):
    path, raw = folder
    with zipfile.ZipFile(tmp_path / "a.zip", "w") as z:
        for n in ("1.dat", "1.hea", "1.atr"):
            z.write(path / n, f"db/{n}")
    for source in (path, tmp_path / "a.zip"):
        r = Archive(source).record("1")
        assert r.fs == 360 and r.leads == ["MLII", "V1"]
        assert np.isnan(r.signals[7, 0]) and r.signals[8, 0] == pytest.approx((raw[8, 0] - 1024) / 200)
        assert r.beats.tolist() == [10, 50] and r.symbols == ["N", "V"]
        assert r.flutter == [(60, 80)]


def test_damaged_files_are_named(folder):
    path, _ = folder
    good = (path / "1.dat").read_bytes()
    (path / "1.dat").write_bytes(good[:30] + b"\x55" + good[31:])
    with pytest.raises(ValueError, match="checksum"):
        Archive(path).record("1")
    (path / "1.dat").write_bytes(good[:100])
    with pytest.raises(ValueError, match="too short"):
        Archive(path).record("1")
    with pytest.raises(FileNotFoundError, match=r"2\.hea"):
        Archive(path).record("2")
    with pytest.raises(FileNotFoundError, match="download_data"):
        Archive(path / "none")


def test_unsupported_headers():
    with pytest.raises(ValueError, match="format 16"):
        parse_header("1 2 360 9\n1.dat 16 200 11 0 0 0 0 I\n1.dat 16 200 11 0 0 0 0 II")
    with pytest.raises(ValueError, match="two leads"):
        parse_header("1 1 360 9\n1.dat 212 200 11 0 0 0 0 I")
    with pytest.raises(ValueError, match="incomplete"):
        parse_header("1 2 360 9\n1.dat 212 200")


def test_format_212_limits():
    v = np.array([[-2048, 2047], [0, -1]])
    assert decode_212(encode_212(v), 2).tolist() == v.tolist()
    with pytest.raises(ValueError, match="inside an interval"):
        parse_annotations(struct.pack("<HH", 59 << 10, 0))
