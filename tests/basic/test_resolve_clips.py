"""Finding the image files on disk."""

import pytest

from lwo_strut.lwoExceptions import lwoNoImageFoundException
from tests.basic.test_lwo_everything import block, read_lwo2, sub

CLIP = block(b"CLIP", b"\0\0\0\1" + sub(b"STIL", b"C:\\art\\cc0.png\0"))


def test_whole_file_name(tmp_path):
    (tmp_path / "sub").mkdir()
    (tmp_path / "CC0.PNG").touch()
    for name in ("old_cc0.png", "cc0.png.bak"):
        (tmp_path / "sub" / name).touch()
    x = read_lwo2(tmp_path, CLIP)
    x.resolve_clips()
    assert x.ch.images == {1: str(tmp_path / "CC0.PNG")}
    assert x.images == [str(tmp_path / "CC0.PNG")]


def test_part_of_a_name_is_not_found(tmp_path):
    (tmp_path / "old_cc0.png").touch()
    x = read_lwo2(tmp_path, CLIP)
    with pytest.raises(lwoNoImageFoundException):
        x.resolve_clips()
