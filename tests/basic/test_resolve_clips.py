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


def still(path):
    return block(b"CLIP", b"\0\0\0\1" + sub(b"STIL", str(path).encode() + b"\0"))


def make_images(tmp_path, *names):
    """Make files with the same name in more than one folder."""
    for name in names:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).touch()


def test_absolute_path_in_the_file(tmp_path):
    make_images(tmp_path, "art/cc0.png", "objects/cc0.png")
    x = read_lwo2(tmp_path / "objects", still(tmp_path / "art/cc0.png"))
    x.resolve_clips()
    assert x.ch.images == {1: str(tmp_path / "art/cc0.png")}


@pytest.mark.parametrize("path", ["b/cc0.png", "b\\cc0.png"])
def test_relative_path_in_the_file(tmp_path, path):
    make_images(tmp_path, "a/cc0.png", "b/cc0.png", "c/cc0.png")
    x = read_lwo2(tmp_path, still(path))
    x.resolve_clips()
    assert x.ch.images == {1: str(tmp_path / "b/cc0.png")}
    assert x.images == [str(tmp_path / "b/cc0.png")]


def test_relative_path_from_a_search_path(tmp_path):
    make_images(tmp_path, "Images/a/cc0.png", "Images/b/cc0.png", "Objects/x")
    x = read_lwo2(tmp_path / "Objects", still("Images/a/cc0.png"))
    x.ch.search_paths = [".."]
    x.resolve_clips()
    assert x.ch.images == {1: str(tmp_path / "Images/a/cc0.png")}


def test_folder_with_brackets(tmp_path):
    make_images(tmp_path, "ship [v2]/sub/cc0.png")
    x = read_lwo2(tmp_path / "ship [v2]", CLIP)
    x.resolve_clips()
    assert x.ch.images == {1: str(tmp_path / "ship [v2]/sub/cc0.png")}
