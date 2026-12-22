"""
The same models saved by LightWave as LWO2 and as LWO3.

LWO2 is the reference: both files have to give the same geometry, surfaces
and textures.
"""

import pytest

from lwo_strut.lwoObject import lwoObject
from scripts.lwo_helper import LwoFile

TWINS = [
    "tests/basic/src/{}/box/box0.lwo",
    "tests/basic/src/{}/box/box1.lwo",
    "tests/basic/src/{}/box/box1-uv.lwo",
    "tests/basic/src/{}/box/box2-uv.lwo",
    "tests/basic/src/{}/box/box3-uv-layers.lwo",
    "tests/lwo_interceptor/src/{}/Federation - Interceptor/objects/interceptor_hull.lwo",
]

SURFACE_VALUES = (
    "colr",
    "diff",
    "lumi",
    "spec",
    "refl",
    "rblr",
    "tran",
    "rind",
    "tblr",
    "trnl",
    "glos",
    "shrp",
    "bump",
)


def load(infile):
    LwoFile(infile).check_file()
    x = lwoObject(infile)
    x.ch.search_paths = [".", "../images"]
    x.read()
    x.resolve_clips()
    x.validate_lwo()
    return x


@pytest.fixture(scope="module", params=TWINS)
def twins(request):
    return load(request.param.format("LWO2")), load(request.param.format("LWO3"))


def flatten(texture):
    """The texture as a dict, with its image reduced to the file name."""
    d = dict(texture.dict)
    d["position"] = dict(d["position"].dict)
    if d["image"]:
        d["image"] = d["image"].replace("\\", "/").split("/")[-1]
    return d


def test_geometry(twins):
    lwo2, lwo3 = twins
    assert lwo2.tags == lwo3.tags
    # The two formats don't store the layers in the same order.
    layers2 = {x.index: x for x in lwo2.layers}
    layers3 = {x.index: x for x in lwo3.layers}
    assert layers2.keys() == layers3.keys()
    for i in layers2:
        for k in layers2[i].__slots__:
            # Don't let pytest diff these, some hold 160,000 points.
            same = getattr(layers2[i], k) == getattr(layers3[i], k)
            assert same, f"layer {i}: {k}"


def test_surfaces(twins):
    lwo2, lwo3 = twins
    assert lwo2.surfs.keys() == lwo3.surfs.keys()
    for name in lwo2.surfs:
        a = lwo2.surfs[name]
        b = lwo3.surfs[name]
        assert a.smooth == b.smooth, name
        for k in SURFACE_VALUES:
            # LWO2 stores these as floats, LWO3 as doubles.
            assert getattr(b, k) == pytest.approx(getattr(a, k), abs=1e-6), (name, k)


def test_textures(twins):
    lwo2, lwo3 = twins
    for name in lwo2.surfs:
        a = lwo2.surfs[name].textures
        b = lwo3.surfs[name].textures
        assert a.keys() == b.keys(), name
        for channel in a:
            assert [flatten(t) for t in a[channel]] == [flatten(t) for t in b[channel]]


def test_surface_differs():
    """The surfaces above are only a test if they aren't all defaults."""
    x = load(TWINS[1].format("LWO3"))
    assert x.surfs["Front"].colr == pytest.approx((1.0, 1.0, 0.0))
    assert x.surfs["Left"].colr == pytest.approx((1.0, 0.0, 0.0))
