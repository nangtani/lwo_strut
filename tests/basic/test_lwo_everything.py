"""Everything in a file has to be read, or kept as raw data."""

import glob
import struct

import pytest

from lwo_strut.lwoBase import _obj_surf
from lwo_strut.lwoChunk import ANON, LWO3Block, LWOBlock, read_file_chunks, read_string
from tests.basic.test_lwo_chunks import block, form, layer, read, write_lwo

FILES = sorted(glob.glob("tests/basic/src/**/*.lwo", recursive=True))


def sub(name, fmt="", *values):
    """A block with a 2 byte length."""
    data = fmt if isinstance(fmt, bytes) else struct.pack(">" + fmt, *values)
    return name + struct.pack(">H", len(data)) + data + b"\0" * (len(data) % 2)


def surface(*blocks):
    return block(b"SURF", b"a\0b\0" + b"".join(blocks))


def texture(kind, channel, *blocks):
    header = b"\x80\0" + sub(b"CHAN", channel) + sub(b"OPAC", "HfH", 7, 0.5, 4)
    return sub(b"BLOK", sub(kind, header) + b"".join(blocks))


def read_lwo2(tmp_path, *chunks):
    return read(write_lwo(tmp_path / "x.lwo", b"LWO2", *chunks))


def chunks_of(infile):
    with open(infile, "rb") as f:
        version = f.read(12)[8:]
        return version, list(read_file_chunks(f))


@pytest.mark.parametrize("infile", FILES)
def test_nothing_dropped(infile):
    version, chunks = chunks_of(infile)
    x = read(infile)

    surfs = iter(x.surfs.values())
    clips = iter(x.clip_info.values())
    counts: dict = {}
    for name, data in chunks:
        is_form = b"FORM" == name
        if is_form:
            name = data[:4]
        counts[name] = counts.get(name, 0) + 1
        if b"SURF" == name:
            offset = 4 if is_form else read_string(data)[1]
            if b"LWO2" == version:
                offset = read_string(data, offset)[1]
            blocks = (LWO3Block if is_form else LWOBlock)(name, data[offset:])
            surf = next(surfs)
            assert surf.raw == list(blocks)
            if not is_form:
                # Nothing is left between the blocks, or after the last one.
                joined = b"".join(sub(b.name, b.data) for b in surf.raw)
                assert joined == data[offset:]
            bloks = [b for b in blocks if b"BLOK" == b.name]
            if b"LWO2" == version:
                assert [t.raw for t in surf.texture_blocks] == [list(b) for b in bloks]
        elif b"CLIP" == name and b"LWO2" == version:
            assert next(clips).raw == list(LWOBlock(name, data[4:]))

    layers = x.layers
    for name, count in {
        b"SURF": len(x.surfs),
        b"ENVL": len(x.envelopes),
        b"OTAG": len(x.object_tags),
        b"VMPA": sum(len(y.vmap_params) for y in layers),
    }.items():
        assert counts.get(name, 0) == count
    assert x.raw == []
    assert all(y.raw == [] for y in layers)


def test_image_texture(tmp_path):
    x = read_lwo2(
        tmp_path,
        surface(
            texture(
                b"IMAP",
                b"BUMP",
                sub(
                    b"TMAP",
                    sub(b"CNTR", "fffH", 1, 2, 3, 0)
                    + sub(b"FALL", "HfffH", 1, 4, 5, 6, 9)
                    + sub(b"OREF", b"Null\0\0"),
                ),
                sub(b"PROJ", "H", 1),
                sub(b"AXIS", "H", 2),
                sub(b"IMAG", "H", 3),
                sub(b"WRAP", "HH", 2, 3),
                sub(b"WRPW", "fH", 2.0, 0),
                sub(b"WRPH", "fH", 3.0, 5),
                sub(b"AAST", "Hf", 1, 1.5),
                sub(b"PIXB", "H", 1),
                sub(b"STCK", "Hf", 1, 2.5),
                sub(b"TAMP", "fI", 0.25, 0xFF000006),
                sub(b"ZZZZ", b"new"),
            )
        ),
    )
    surf = x.surfs["a"]
    assert surf.source_name == "b"
    (t,) = surf.textures["BUMP"]
    assert (t.opactype, t.opac, t.ordinal) == (7, 0.5, b"\x80")
    assert (t.projection, t.axis, t.clipid) == (1, 2, 3)
    assert (t.wrap, t.wrpw, t.wrph) == ((2, 3), 2.0, 3.0)
    assert (t.aast, t.pixb, t.stck, t.tamp) == ((1, 1.5), 1, (1, 2.5), 0.25)
    assert t.envelopes == {"OPAC": 4, "WRPH": 5, "TAMP": 6}
    assert t.position.cntr == (1, 2, 3, 0)
    assert t.position.fall == (1, 4, 5, 6, 9)
    assert t.position.oref == "Null"
    assert t.raw[-1] == LWOBlock(b"ZZZZ", b"new")
    assert t.details["tamp"] == 0.25 and "tamp" not in t.dict
    assert t.fkey is None  # Not in the file


def test_gradient_procedural_and_shader(tmp_path):
    x = read_lwo2(
        tmp_path,
        surface(
            texture(
                b"GRAD",
                b"COLR",
                sub(b"PNAM", b"Incidence Angle\0"),
                sub(b"INAM", b"(none)\0\0"),
                sub(b"GRST", "f", 0),
                sub(b"GREN", "f", 90),
                sub(b"GRPT", "H", 0),
                sub(b"FKEY", "10f", 0, 1, 0, 0, 1, 90, 0, 0, 1, 0.5),
                sub(b"IKEY", "HH", 0, 2),
            ),
            texture(
                b"PROC",
                b"DIFF",
                sub(b"VALU", "fff", 1, 2, 3),
                sub(b"FUNC", b"Turbulence\0\0" + struct.pack(">If", 3, 0.5)),
            ),
            sub(
                b"BLOK",
                sub(b"SHDR", b"\x90\0" + sub(b"ENAB", "H", 0))
                + sub(b"FUNC", b"Fur\0data"),
            ),
        ),
    )
    gradient, procedural, shader = x.surfs["a"].texture_blocks
    assert (gradient.pnam, gradient.inam) == ("Incidence Angle", "(none)")
    assert (gradient.grst, gradient.gren, gradient.grpt) == (0, 90, 0)
    assert gradient.fkey == [(0, (1, 0, 0, 1)), (90, (0, 0, 1, 0.5))]
    assert gradient.ikey == (0, 2)
    assert procedural.valu == (1, 2, 3)
    assert procedural.func == "Turbulence"
    assert procedural.func_data == struct.pack(">If", 3, 0.5)
    assert (shader.type, shader.func, shader.func_data) == ("SHDR", "Fur", b"data")
    assert shader.enab == 0


def test_surface_values(tmp_path):
    x = read_lwo2(
        tmp_path,
        surface(
            sub(b"COLR", "fffH", 1, 0.5, 0, 7),
            sub(b"SMAN", "f", 1.5),
            sub(b"SIDE", "H", 3),
            sub(b"RIMG", "H", 2),
            sub(b"GLOW", "HfHfH", 1, 0.5, 0, 2.0, 8),
            sub(b"LINE", "HfH", 1, 2.0, 0),
            sub(b"VCOL", struct.pack(">fH", 1, 0) + b"RGB Paint\0"),
        ),
    )
    surf = x.surfs["a"]
    assert surf.colr == (1, 0.5, 0)
    assert (surf.smooth, surf.angle, surf.side, surf.rimg) == (True, 1.5, 3, 2)
    assert surf.glow == (1, 0.5, 2.0)
    assert surf.line == (1, 2.0, None, None, None)  # Without a color
    assert surf.vcol == (1, "RGB ", "Paint")
    assert surf.envelopes == {"COLR": 7, "GLOW": (0, 8)}


def test_missing_values_keep_the_default(tmp_path):
    default = _obj_surf()
    x = read_lwo2(
        tmp_path,
        surface(
            sub(b"COLR", "f", 0.25),
            sub(b"DIFF"),
            sub(b"SMAN"),
        ),
    )
    surf = x.surfs["a"]
    assert surf.colr == (0.25, *default.colr[1:])
    assert (surf.diff, surf.angle) == (default.diff, default.angle)

    blocks = [block(b"COLR", struct.pack(">f", 0.25)), block(b"DIFF", b"")]
    data = form(b"SURF", block(ANON, b"a\0\0\0"), *blocks)
    x = read(write_lwo(tmp_path / "y.lwo", b"LWO3", data))
    surf = x.surfs["a"]
    assert surf.colr == (0.25, *default.colr[1:])
    assert surf.diff == default.diff


def test_node_parameters(tmp_path):
    envelope = sub(b"ENVL", struct.pack(">H", 1) + sub(b"NAME", b"Alpha\0"))
    value = sub(b"VPVL", struct.pack(">fH", 0.5, 1) + envelope)
    key = (
        sub(b"CINP", "I", 0)
        + sub(b"CKNM", b"Key\0")
        + sub(b"CKAL", sub(b"VPRM", struct.pack(">II", 3, 0) + value))
    )
    data = sub(b"CKEY", key + sub(b"CINP", "I", 1)) + sub(b"CGEN", "f", 1.0)
    nodes = sub(
        b"NNDS",
        sub(b"NSRV", b"Gradient\0\0")
        + sub(b"NTAG", sub(b"NNME", b"G (1)\0") + sub(b"NDTA", data)),
    )
    x = read_lwo2(tmp_path, surface(sub(b"NODS", nodes)))
    node = x.surfs["a"].nodes.find("G (1)")
    first, second = node.gradient
    assert first.pop("envelopes")["CKAL"].name == "Alpha"
    assert first == {"CINP": 0, "CKNM": "Key", "CKAL": (0.5,)}
    assert second == {"CINP": 1}
    assert node.settings == {"CGEN": struct.pack(">f", 1.0)}


def parameter(name, *values):
    value = sub(b"VPVL", f"{len(values)}fH", *values, 0)
    return sub(name, sub(b"VPRM", struct.pack(">II", 3, 0) + value))


def image_node(name, *blocks):
    tag = sub(b"NNME", name + b"\0") + sub(b"NDTA", b"".join(blocks))
    return sub(b"NSRV", b"Image\0") + sub(b"NTAG", tag)


def test_image_nodes(tmp_path):
    def image(path):
        return sub(b"IIMG", sub(b"CLIP", sub(b"STIL", path)))

    nodes = sub(
        b"NNDS",
        image_node(
            b"Image (1)",
            parameter(b"IOPC", 0.5),
            sub(b"IINV", "I", 1),
            image(b"C:a.png\0"),
            sub(b"IMAP", "I", 5),
            sub(b"IAXS", "I", 2),
            parameter(b"ISCL", 1, 2, 3),
            sub(b"IUVI", b"UV\0"),
        )
        + image_node(b"Image (2)", image(b"C:b.png\0"))
        + image_node(b"Image (3)", sub(b"IIMG")),
    )
    x = read_lwo2(
        tmp_path,
        block(b"CLIP", struct.pack(">I", 7) + sub(b"STIL", b"C:a.png\0")),
        surface(sub(b"NODS", nodes)),
    )
    first, second, empty = x.surfs["a"].nodes.servers
    t = first.image
    assert (t.clipid, t.clip.path) == (7, "C:a.png")  # The same as the clip
    assert (t.opac, t.nega, t.projection, t.axis) == (0.5, 1, 5, 2)
    assert (t.position.size, t.uvname) == ((1, 2, 3, 0), "UV")
    assert first.settings["IOPC"] == (0.5,)
    # An image that is only in the node gets a clip of its own.
    assert x.clips[second.image.clipid] == "C:b.png"
    assert len(x.clips) == 2
    assert empty.image is None


@pytest.mark.parametrize("state, disabled", [(0, True), (1, False)])
def test_node_state(tmp_path, state, disabled):
    lwo2 = surface(sub(b"NODS", sub(b"NROT", sub(b"NSTA", "H", state))))
    root = form(b"NROT", block(b"NSTA", struct.pack(">H", state)))
    lwo3 = form(b"SURF", block(ANON, b"a\0\0\0"), form(b"NODS", root))
    for version, surf in ((b"LWO2", lwo2), (b"LWO3", lwo3)):
        x = read(write_lwo(tmp_path / "x.lwo", version, surf))
        assert x.surfs["a"].nodes.root.disabled is disabled


def test_clips_and_envelopes(tmp_path):
    def clip(index, *blocks):
        return block(b"CLIP", struct.pack(">I", index) + b"".join(blocks))

    sequence = struct.pack(">BBhHhh", 3, 1, 2, 0, 7, 9) + b"C:a/f.\0\0.png\0\0"
    x = read_lwo2(
        tmp_path,
        clip(
            1,
            sub(b"STIL", b"C:a.png\0"),
            sub(b"BRIT", "fH", 0.5, 3),
            sub(b"NEGA", "H", 1),
        ),
        clip(2, sub(b"ISEQ", sequence), sub(b"TIME", "fff", 0, 2, 25)),
        clip(3, sub(b"XREF", b"\0\0\0\1copy\0\0")),
        clip(4, sub(b"STCC", struct.pack(">hh", 1, 5) + b"C:cycle.png\0")),
        clip(5, sub(b"ANIM", b"C:a.avi\0" + b"AVI\0" + b"\0\1xy")),
        block(
            b"ENVL",
            struct.pack(">H", 3)
            + sub(b"TYPE", "BB", 4, 10)
            + sub(b"PRE ", "H", 1)
            + sub(b"KEY ", "ff", 0, 1)
            + sub(b"SPAN", b"TCB " + struct.pack(">fff", 0, 1, 0))
            + sub(b"KEY ", "ff", 2, 5)
            + sub(b"POST", "H", 2)
            + sub(b"NAME", b"Color.R\0"),
        ),
        block(b"DESC", b"A ship\0\0"),
    )
    assert x.clips == {
        1: "C:a.png",
        2: "C:a/f.007.png",
        3: "C:a.png",
        4: "C:cycle.png",
        5: "C:a.avi",
    }
    c = x.clip_info
    assert (c[1].brit, c[1].nega, c[1].envelopes) == (0.5, 1, {"BRIT": 3})
    assert (c[2].source, c[2].time) == ("ISEQ", (0, 2, 25))
    assert (c[2].info["start"], c[2].info["end"]) == (7, 9)
    assert c[3].info == {"index": 1, "name": "copy"}
    assert c[4].info == {"low": 1, "high": 5}
    assert c[5].info == {"server": "AVI", "flags": 1, "data": b"xy"}

    e = x.envelopes[3]
    assert (e.name, e.type, e.pre, e.post) == ("Color.R", (4, 10), 1, 2)
    assert e.keys == [(0, 1, "TCB", (0, 1, 0)), (2, 5, None, ())]
    assert x.description == "A ship"


@pytest.mark.parametrize("version", [b"LWO2", b"LWO3"])
def test_object_tags(tmp_path, version):
    x = read(
        write_lwo(
            tmp_path / "x.lwo",
            version,
            block(b"OTAG", b"TXUVUVChannel_1\0"),
            block(b"OTAG", b"AB  c\0"),
            block(b"TAGS", b"a\0"),
        )
    )
    assert x.object_tags == [("TXUV", "UVChannel_1"), ("AB", "c")]
    assert x.tags == ["a"]
    assert x.raw == []


def test_vertex_maps_and_tags(tmp_path):
    x = read_lwo2(
        tmp_path,
        block(b"TAGS", b"a\0b\0"),
        layer(0, 0, 0.0),
        block(b"PTAG", b"PART" + struct.pack(">2H", 0, 1)),
        block(b"VMAP", b"PICK\0\0set\0" + struct.pack(">2H", 0, 2)),
        # This is for the map after it, LightWave has it in that order.
        block(b"VMPA", struct.pack(">II", 1, 6)),
        block(b"VMAP", b"RGBA\0\4c\0" + struct.pack(">H4f", 1, 1, 0, 0, 0.5)),
        block(b"VMAD", b"WGHT\0\1w\0" + struct.pack(">HHf", 1, 0, 0.5)),
        block(b"POLS", b"CURV" + struct.pack(">3H", 0x0402, 0, 1)),
        block(b"PTAG", b"SURF" + struct.pack(">2H", 0, 1)),
        block(b"NEWC", b"1234"),
    )
    y = x.layers[0]
    assert y.pol_tags == {"PART": {0: 1}}
    assert y.colmaps == {"c": {"PointMap": {1: (1, 0, 0)}}}
    assert y.colalphas == {"c": {"PointMap": {1: 0.5}}}
    assert y.vmap_params == [("RGBA", "c", 1, 6)]
    pick, weight = y.vmaps
    assert (pick.type, pick.name, pick.values) == ("PICK", "set", {0: (), 2: ()})
    assert (weight.type, weight.per_pol, weight.values) == (
        "WGHT",
        True,
        {0: {1: (0.5,)}},
    )
    # A curve isn't one of the polygons, and nor is its surface.
    assert y.pols == [[2, 1, 0]]
    assert y.other_pols == {"CURV": [(0x0400, [0, 1])]}
    assert y.surf_tags == {0: [0]}
    assert y.other_tags == {("CURV", "SURF"): {0: 1}}
    assert x.raw == [LWOBlock(b"NEWC", b"1234")]


def test_polygon_flags(tmp_path):
    pols = block(b"POLS", b"FACE" + struct.pack(">4H", 0x0403, 0, 1, 2))
    y = read_lwo2(tmp_path, layer(0, 0, 0.0), pols).layers[0]
    assert y.pols == [[2, 1, 0], [2, 1, 0]]
    assert y.pol_flags == {1: 0x0400}
    assert y.pol_types == [("FACE", 0, 1), ("FACE", 1, 1)]

    # More points than the format allows, instead of flags.
    count = 1100
    pnts = block(b"PNTS", bytes(12 * count))
    pols = block(b"POLS", b"FACE" + struct.pack(f">{count + 1}H", count, *range(count)))
    head = block(b"LAYR", bytes(18))
    y = read_lwo2(tmp_path, head, pnts, pols).layers[0]
    assert len(y.pols[0]) == count
    assert y.pol_flags == {}


def test_lwob_polygon_surfaces(tmp_path, caplog):
    x = read(
        write_lwo(
            tmp_path / "x.lwo",
            b"LWOB",
            block(b"SRFS", b"a\0b\0"),
            block(b"PNTS", bytes(4 * 12)),
            block(
                b"POLS",
                # The second one has a detail polygon, the third has no surface.
                struct.pack(">5h", 3, 0, 1, 2, 2)
                + struct.pack(">5h", 3, 1, 2, 3, -1)
                + struct.pack(">6h", 1, 3, 0, 1, 3, 2)
                + struct.pack(">5h", 3, 0, 2, 3, 0),
            ),
            block(b"PCHS", struct.pack(">6h", 4, 0, 1, 2, 3, 1)),
        )
    )
    y = x.layers[0]
    assert y.pols == [[2, 1, 0], [3, 2, 1], [3, 2, 0], [3, 2, 1, 0]]
    assert y.surf_tags == {1: [0], 0: [1, 3]}
    assert y.other_pols == {"DETAIL": [(0, [3, 1, 0])]}
    assert y.other_tags == {("DETAIL", "SURF"): {0: 1}}
    assert "Polygon 2 has no surface" in caplog.text


def test_lwob_curves(tmp_path):
    x = read(
        write_lwo(
            tmp_path / "x.lwo",
            b"LWOB",
            block(b"SRFS", b"a\0b\0"),
            block(b"PNTS", bytes(4 * 12)),
            block(
                b"CRVS",
                struct.pack(">6H", 3, 0, 1, 2, 2, 1)
                + struct.pack(">5H", 2, 2, 3, 1, 2),
            ),
        )
    )
    y = x.layers[0]
    assert y.pols == []
    assert y.other_pols == {"CURV": [(0x0400, [0, 1, 2]), (0x0800, [2, 3])]}
    assert y.other_tags == {("CURV", "SURF"): {0: 1, 1: 0}}
    assert x.raw == []


def test_lwob_textures(tmp_path):
    surf = block(
        b"SURF",
        b"a\0"
        + sub(b"DIFF", "h", 128)
        + sub(b"VDIF", "f", 0.501)
        + sub(b"BTEX", b"Planar Image Map\0\0")
        + sub(b"TIMG", b"C:bump.iff\0\0")
        + sub(b"TFLG", "H", 0x22)
        + sub(b"TSIZ", "fff", 1, 2, 3)
        + sub(b"TAMP", "f", 0.5)
        + sub(b"TWRP", "HH", 2, 0)
        + sub(b"CTEX", b"Grid\0\0")
        + sub(b"TCLR", "BBBB", 1, 2, 3, 0)
        + sub(b"TFP0", "f", 0.1),
    )
    x = read(write_lwo(tmp_path / "x.lwo", b"LWOB", surf))
    y = x.surfs["a"]
    assert (y.diff, round(y.vdif, 3)) == (0.5, 0.501)
    bump, grid = y.texture_blocks
    assert (bump.channel, bump.name) == ("BUMP", "Planar Image Map")
    assert (bump.path, x.clips[bump.clipid]) == ("C:bump.iff", "C:bump.iff")
    assert (bump.X, bump.Y, bump.Z, bump.flags) == (False, True, False, 0x22)
    assert (bump.size, bump.tamp, bump.wrap) == ((1, 2, 3), 0.5, (2, 0))
    assert (grid.channel, grid.name, grid.colr) == ("COLR", "Grid", (1, 2, 3, 0))
    # Only the textures with an image are in here.
    assert list(y.textures.values()) == [[bump]]


def test_lwob_without_diffuse(tmp_path):
    """LightWave 5 leaves out a diffuse value of zero, for glowing surfaces."""
    surf = block(b"SURF", b"a\0" + sub(b"LUMI", "h", 256))
    x = read(write_lwo(tmp_path / "x.lwo", b"LWOB", surf))
    y = x.surfs["a"]
    assert (y.lumi, y.diff) == (1.0, 0.0)


def parameter_block(data):
    """A node setting of an LWO3 file."""
    inner = form(b"VPVL", block(ANON, data))
    return form(b"TPOS", form(b"VPRM", block(ANON, b"\0\0\0\3\0\0\0\0"), inner))


def test_node_envelopes(tmp_path, caplog):
    """A setting has a flag, then an envelope index for each value."""

    def setting(data):
        tag = form(
            b"NTAG", block(b"NNME", b"T (1)\0"), form(b"NDTA", parameter_block(data))
        )
        nodes = form(b"NODS", form(b"NNDS", block(b"NSRV", b"Turbulence\0\0"), tag))
        surf = form(b"SURF", block(ANON, b"a\0\0\0"), nodes)
        x = read(write_lwo(tmp_path / "x.lwo", b"LWO3", surf))
        node = x.surfs["a"].nodes.find("T (1)")
        return node.settings.get("TPOS"), node.envelopes.get("TPOS")

    values = struct.pack(">fff", 1, 2, 3)
    assert setting(values + b"\0\0") == ((1, 2, 3), None)
    # As in ENTERPRISE_G_LWO3_v01.lwo
    data = values + struct.pack(">4H", 1, 1, 2, 3)
    assert setting(data) == ((1, 2, 3), (1, 2, 3))
    assert setting(struct.pack(">f2H", 5, 1, 7)) == ((5,), (7,))
    # An unknown layout doesn't stop the rest from being read.
    assert setting(b"\0" * 7) == (None, None)
    assert "Unknown layout" in caplog.text


def test_values_outside_the_nodes(tmp_path):
    color = form(b"COLR", block(ANON, struct.pack(">fffH", 1, 0.5, 0, 0)))
    surf = form(b"SURF", block(ANON, b"a\0\0\0"), color)
    y = read(write_lwo(tmp_path / "x.lwo", b"LWO3", surf)).surfs["a"]
    assert y.colr == (1, 0.5, 0)
    assert y.base_values == {"COLR": (1, 0.5, 0)}


def test_morphs_are_relative_to_the_pivot(tmp_path):
    layer = block(b"LAYR", struct.pack(">HHfff", 0, 0, 10, 20, 30) + b"a\0")
    points = block(b"PNTS", struct.pack(">3f", 10, 20, 30))
    # Both morphs move the point by (1, 2, 3).
    absolute = block(b"VMAP", b"SPOT\0\3a\0" + struct.pack(">H3f", 0, 11, 22, 33))
    relative = block(b"VMAP", b"MORF\0\3r\0" + struct.pack(">H3f", 0, 1, 2, 3))
    x = read_lwo2(tmp_path, layer, points, absolute, relative)
    # Y and Z are swapped.
    assert x.layers[0].pnts == [[0, 0, 0]]
    assert x.layers[0].morphs == {"a": [[0, 1, 3, 2]], "r": [[0, 1, 3, 2]]}


def test_node_layers(tmp_path):
    """The layers in an LWO2 Color Layer node are read like those of a surface."""

    def layer(kind, ordinal, *blocks):
        header = ordinal + sub(b"CHAN", b"txtr") + sub(b"OPAC", "HfH", 0, 0.5, 0)
        return sub(b"BLOK", sub(kind, header + sub(b"ENAB", "H", 1)) + b"".join(blocks))

    image = layer(b"IMAP", b"*\x80\0\0", sub(b"IMAG", "H", 0))
    value = layer(
        b"PROC",
        b"*\x90\0\0",
        sub(b"VALU", "fff", 0.25, 0.5, 1),
        sub(b"FUNC", b"Value\0"),
    )
    layers = sub(b"IWAT", sub(b"TBLK", image + value)) + sub(b"IWAL", b"")
    tag = sub(b"NNME", b"Color Layer (1)\0") + sub(b"NDTA", sub(b"CTEX", layers))
    nodes = sub(b"NNDS", sub(b"NSRV", b"Color Layer\0") + sub(b"NTAG", tag))
    surf = block(b"SURF", b"a\0\0\0" + sub(b"NODS", nodes))
    x = read(write_lwo(tmp_path / "x.lwo", b"LWO2", surf))
    node = x.surfs["a"].nodes.find("Color Layer (1)")
    first, second = node.textures["CTEX"]
    assert (first.type, first.clipid, first.opac) == ("IMAP", 0, 0.5)
    assert (second.type, second.func, second.valu) == ("PROC", "Value", (0.25, 0.5, 1))
    assert second.ordinal == b"*\x90"
    assert node.settings["CTEX"] == layers
    assert x.surfs["a"].textures == {}


@pytest.mark.parametrize("data", [b"IWAT\0\0", b"IWAT\0\4TBLK"])
def test_cut_short_node_layers(tmp_path, data):
    tag = sub(b"NNME", b"T (1)\0") + sub(b"NDTA", sub(b"CTEX", data))
    nodes = sub(b"NNDS", sub(b"NSRV", b"T\0") + sub(b"NTAG", tag))
    surf = block(b"SURF", b"a\0\0\0" + sub(b"NODS", nodes))
    x = read(write_lwo(tmp_path / "x.lwo", b"LWO2", surf))
    assert x.surfs["a"].nodes.find("T (1)").textures == {"CTEX": []}
