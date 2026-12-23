"""What is written has to be the same as what was read, or what was set."""

import glob
import logging
import struct
from collections import Counter

import pytest

from lwo_strut.lwoBase import (
    _obj_envelope,
    _obj_layer,
    _obj_node,
    _obj_nodeName,
    _obj_nodeserver,
    _obj_nodeTag,
    _obj_surf,
    _obj_vmap,
    _surf_texture,
)
from lwo_strut.lwoChunk import read_file_chunks
from lwo_strut.lwoExceptions import lwoUnsupportedFileException
from lwo_strut.lwoFields import decode, encode, read_vx, write_vx
from lwo_strut.lwoObject import lwoObject
from tests.basic.test_lwo_chunks import block, layer, read, write_lwo
from tests.basic.test_lwo_everything import sub, surface, texture

FILES = sorted(glob.glob("tests/basic/src/LWO2/**/*.lwo", recursive=True))


def chunks_of(path):
    """The chunks, without their order."""
    with open(path, "rb") as f:
        assert f.read(12)[8:] == b"LWO2"
        return Counter(read_file_chunks(f))


def write_again(tmp_path, x):
    outfile = str(tmp_path / "again.lwo")
    x.write(outfile)
    return outfile, read(outfile)


@pytest.mark.parametrize("infile", FILES)
def test_same_as_lightwave(tmp_path, infile):
    """These files were saved by LightWave, so this also tests the format."""
    outfile, _ = write_again(tmp_path, read(infile))
    assert chunks_of(outfile) == chunks_of(infile)


def check_chunks(tmp_path, *chunks):
    """Write what is read from the chunks, this has to give the same chunks."""
    infile = write_lwo(tmp_path / "x.lwo", b"LWO2", *chunks)
    x = read(infile)
    outfile, y = write_again(tmp_path, x)
    assert chunks_of(outfile) == chunks_of(infile)
    return x, y


def test_layer_chunks(tmp_path):
    pnts = [(1, 2, 3), (4, 2, 3), (4, 6, 3), (1, 6, 8)]
    vmad = struct.pack(">HHfff", 0, 0, 0, 1, 0)
    x, _ = check_chunks(
        tmp_path,
        block(b"TAGS", b"a\0b\0"),
        block(b"DESC", b"A ship\0\0"),
        block(b"TEXT", b"Text\0\0"),
        block(b"OTAG", b"AB  c\0"),
        block(b"LAYR", struct.pack(">HHfff", 3, 1, 1, 2, 3) + b"Hull\0\0" + b"\0\1"),
        block(b"PNTS", b"".join(struct.pack(">fff", *p) for p in pnts)),
        block(b"BBOX", struct.pack(">6f", 1, 2, 3, 4, 6, 8)),
        block(b"VMAP", b"WGHT\0\1w\0" + struct.pack(">Hf", 2, 0.5)),
        block(b"VMAP", b"MORF\0\3m\0" + struct.pack(">H3f", 1, 0.5, 1, 2)),
        block(b"VMAP", b"SPOT\0\3s\0" + struct.pack(">H3f", 1, 0.5, 1, 2)),
        block(b"VMPA", struct.pack(">II", 1, 6)),
        block(b"VMAP", b"TXUV\0\2u\0" + struct.pack(">H2fH2f", 0, 0.5, 1, 1, 0.25, 0)),
        block(b"VMAP", b"RGB \0\3c\0" + struct.pack(">H3f", 0, 0.5, 1, 0)),
        block(b"VMAP", b"NORM\0\3n\0" + struct.pack(">H3f", 0, 1, 0, 0)),
        block(b"VMAP", b"PICK\0\0p\0" + struct.pack(">H", 2)),
        # The polygons in the maps are counted from the first one in the POLS.
        block(b"POLS", b"FACE" + struct.pack(">4H", 3, 0, 1, 2)),
        block(b"PTAG", b"SURF" + struct.pack(">2H", 0, 1)),
        block(b"VMAD", b"NORM\0\3n\0" + vmad),
        block(b"POLS", b"SUBD" + struct.pack(">5H", 0x0404, 0, 1, 2, 3)),
        block(b"PTAG", b"SURF" + struct.pack(">2H", 0, 0)),
        block(b"PTAG", b"PART" + struct.pack(">2H", 0, 1)),
        block(b"VMPA", struct.pack(">II", 2, 7)),
        block(b"VMAD", b"TXUV\0\2u\0" + struct.pack(">HHff", 0, 0, 1, 1)),
        block(b"VMAD", b"RGBA\0\4d\0" + struct.pack(">HH4f", 0, 0, 1, 1, 0, 0.5)),
        block(b"VMAD", b"NORM\0\3n\0" + vmad),
        block(b"VMAD", b"WGHT\0\1Edge Weight\0" + struct.pack(">HHf", 3, 0, 0.5)),
        block(b"VMAD", b"WGHT\0\1v\0" + struct.pack(">HHf", 3, 0, 0.5)),
        block(b"POLS", b"BONE" + struct.pack(">3H", 2, 0, 3)),
        block(b"PTAG", b"BONE" + struct.pack(">2H", 0, 0)),
        block(b"PTAG", b"BNUP" + struct.pack(">2H", 0, 1)),
        block(b"PTAG", b"BNWT" + struct.pack(">2H", 0, 1)),
        block(b"POLS", b"CURV" + struct.pack(">3H", 0x0402, 0, 1)),
        block(b"PTAG", b"SURF" + struct.pack(">2H", 0, 1)),
        block(b"NEWC", b"1234"),
    )
    y = x.layers[0]
    assert y.vmap_params == [("TXUV", "u", 1, 6), ("TXUV", "u", 2, 7)]
    assert y.absolute_morphs == ["s"]
    assert list(y.lnorms) == [0, 1]
    assert y.edge_weights == {"2 3": 0.5}


def test_surface_chunks(tmp_path):
    position = (
        sub(b"CNTR", "fffH", 1, 2, 3, 4)
        + sub(b"FALL", "HfffH", 1, 4, 5, 6, 9)
        + sub(b"OREF", b"Null\0\0")
        + sub(b"NEWP", b"12")
    )
    check_chunks(
        tmp_path,
        block(b"TAGS", b"a\0"),
        surface(
            sub(b"COLR", "fffH", 1, 0.5, 0, 7),
            sub(b"DIFF", "fI", 1, 0xFF00FF01),
            sub(b"SMAN", "f", 1.5),
            sub(b"GLOW", "HfHfH", 1, 0.5, 0, 2.0, 8),
            sub(b"LINE", "HfH", 1, 2.0, 0),
            sub(b"VCOL", struct.pack(">fH", 1, 0) + b"RGB Paint\0"),
            sub(b"NEWB", b"123"),
            texture(
                b"IMAP",
                b"BUMP",
                sub(b"TMAP", position),
                sub(b"PROJ", "H", 1),
                sub(b"IMAG", "H", 3),
                sub(b"WRPH", "fH", 3.0, 5),
                sub(b"ZZZZ", b"new"),
            ),
            texture(
                b"GRAD",
                b"COLR",
                sub(b"PNAM", b"Incidence Angle\0"),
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
            sub(b"NODS", sub(b"NROT", sub(b"NSTA", "H", 1))),
        ),
    )


def test_clip_and_envelope_chunks(tmp_path):
    def clip(index, *blocks):
        return block(b"CLIP", struct.pack(">I", index) + b"".join(blocks))

    sequence = struct.pack(">BBhHhh", 3, 1, 2, 0, 7, 9) + b"C:a/f.\0\0.png\0\0"
    check_chunks(
        tmp_path,
        block(b"TAGS", b"a\0"),
        clip(
            1,
            sub(b"STIL", b"C:a.png\0" + b"rubbish\0"),
            sub(b"BRIT", "fH", 0.5, 3),
            sub(b"NEGA", "H", 1),
            sub(b"IFLT", b"F\0" + b"\0\1xy"),
        ),
        clip(2, sub(b"ISEQ", sequence), sub(b"TIME", "fff", 0, 2, 25)),
        clip(3, sub(b"XREF", b"\0\0\0\1copy\0\0")),
        clip(4, sub(b"STCC", struct.pack(">hh", 1, 5) + b"C:cycle.png\0")),
        clip(5, sub(b"ANIM", b"C:a.avi\0" + b"AVI\0" + b"\0\1xy")),
        block(
            b"ENVL",
            struct.pack(">H", 3)
            + sub(b"NAME", b"Color.R\0")
            + sub(b"TYPE", "BB", 4, 10)
            + sub(b"PRE ", "H", 1)
            + sub(b"KEY ", "ff", 0, 1)
            + sub(b"SPAN", b"TCB " + struct.pack(">fff", 0, 1, 0))
            + sub(b"KEY ", "ff", 2, 5)
            + sub(b"POST", "H", 2)
            + sub(b"CHAN", b"P\0" + b"\0\1xy"),
        ),
    )


def new_object(tmp_path):
    x = lwoObject(str(tmp_path / "new.lwo"), logging.WARNING)
    y = _obj_layer()
    y.pnts = [[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 2]]
    y.pols = [[0, 1, 2, 3], [2, 1, 0]]
    y.surf_tags = {0: [0, 1]}
    x.layers.append(y)
    x.tags.append("a")
    x.surfs["a"] = _obj_surf()
    x.surfs["a"].name = "a"
    return x


def test_new_object(tmp_path):
    x = new_object(tmp_path)
    y = x.layers[0]
    y.name = "Café"
    y.pivot = [1, 2, 3]
    y.pol_types = [("PTCH", 0, 1)]  # The other one is a FACE
    y.bones = [[0, 3]]
    y.bone_names = {0: "arm"}  # This isn't in the tags
    y.uvmaps_vmap = {"u": {"PointMap": {0: (0.5, 1)}}}
    y.uvmaps_vmad = {"u": {"FaceMap": {1: {0: (0.25, 1)}}}}
    vmap = _obj_vmap("PICK", "set")
    vmap.values = {1: ()}
    y.vmaps.append(vmap)
    x.layers.append(_obj_layer())
    x.clips[1] = "a.png"
    envelope = _obj_envelope()
    envelope.keys = [(0, 1, None, ()), (1, 2, "LINE", ())]
    x.envelopes[1] = envelope

    surf = x.surfs["a"]
    surf.colr = (1, 0.5, 0.25)
    surf.side = 3
    surf.angle = 0.5
    surf.envelopes = {"DIFF": 1}
    for kind in ("IMAP", "GRAD", "PROC", "SHDR"):
        t = _surf_texture()
        t.type = kind
        surf.texture_blocks.append(t)
    image, gradient, procedural, shader = surf.texture_blocks
    image.uvname = "u"
    image.opac = 0.5
    image.wrap = (1, 1)
    gradient.fkey = [(0, (1, 0, 0, 1))]
    procedural.func, procedural.func_data = "Value", b"1234"
    shader.func = "Fur"
    x.write()

    z = read(x.filename)
    first, second = z.layers
    assert (first.name, first.index, second.index) == ("Café", 0, 1)
    assert (first.pnts, first.pivot, first.pols) == (y.pnts, y.pivot, y.pols)
    assert first.pol_types == [("PTCH", 0, 1), ("FACE", 1, 1)]
    assert (first.bones, first.bone_names) == (y.bones, y.bone_names)
    assert (first.uvmaps_vmap, first.uvmaps_vmad) == (y.uvmaps_vmap, y.uvmaps_vmad)
    assert first.vmaps == [vmap]
    assert (second.pnts, second.pols) == ([], [])
    assert z.clips == x.clips
    assert z.envelopes[1].keys == envelope.keys

    result = z.surfs["a"]
    assert (result.colr, result.side, result.angle) == (surf.colr, 3, 0.5)
    assert (result.glos, result.envelopes) == (pytest.approx(0.4), {"DIFF": 1})
    image, gradient, procedural, shader = result.texture_blocks
    assert (image.uvname, image.clipid, image.projection) == ("u", 1, 5)
    assert (image.opac, image.wrap) == (0.5, (1, 1))
    assert gradient.fkey == [(0, (1, 0, 0, 1))]
    assert (procedural.func, procedural.func_data) == ("Value", b"1234")
    assert shader.func == "Fur"


def add_node(x, kind, name, output, target, path):
    """Add an image node to the surface, and connect it."""
    surf = x.surfs["a"]
    if surf.nodes is None:
        surf.nodes = _obj_node()
    node = _obj_nodeserver()
    node.name = kind
    node.tag = _obj_nodeTag()
    node.tag.name = name
    node.tag.coords = (-300, 20)
    node.image = _surf_texture()
    node.image.clipid = len(x.clips) + 1
    node.image.uvname = "u"
    x.clips[node.image.clipid] = path
    surf.nodes.servers.append(node)
    link = _obj_nodeName()
    link.name, link.inputname = "Surface", target
    link.inputnodename, link.inputoutputname = name, output
    surf.nodes.connections.append(link)
    return node.image


def test_new_nodes(tmp_path):
    x = new_object(tmp_path)
    x.surfs["a"].texture_blocks.append(_surf_texture())
    normal = add_node(x, "NormalMap", "NormalMap (1)", "Normal", "Normal", "n.png")
    normal.settings = {"IBMP": (0.5,), "IINY": 1}
    image = add_node(x, "Image", "Image (1)", "Color", "Reflection", "Images/m.png")
    image.opac, image.nega, image.wrap = 0.25, 1, (2, 3)
    image.position.size = (1, 2, 3, 0)
    x.write()

    y, again = write_again(tmp_path, read(x.filename))
    surf = again.surfs["a"]
    assert [b.name for b in surf.raw][-3:] == [b"BLOK", b"VERS", b"NODS"]
    assert surf.vers == 2003
    nodes = surf.nodes
    assert (nodes.version, nodes.root.disabled, nodes.root.zoom) == (1, False, 1.0)
    assert [n.name for n in nodes.servers] == ["Surface", "NormalMap", "Image"]
    _, first, second = nodes.servers
    assert (first.tag.name, first.tag.realname) == ("NormalMap (1)", "NormalMap")
    assert (first.tag.coords, first.tag.comment) == ((-300, 20), "")
    assert again.clips[first.image.clipid] == "n.png"
    assert (first.image.uvname, first.image.projection) == ("u", 5)
    assert first.settings["IBMP"] == (0.5,)
    assert [first.image.settings[k] for k in ("IINX", "IINY", "IINZ")] == [0, 1, 0]
    assert again.clips[second.image.clipid] == "Images/m.png"
    assert (second.image.opac, second.image.nega) == (0.25, 1)
    assert second.image.position.size[:3] == (1, 2, 3)
    assert (second.image.settings["IWTI"], second.image.settings["IHTI"]) == (2, 3)
    links = [
        (c.name, c.inputname, c.inputnodename, c.inputoutputname)
        for c in nodes.connections
    ]
    assert links == [
        ("Surface", "Normal", "NormalMap (1)", "Normal"),
        ("Surface", "Reflection", "Image (1)", "Color"),
    ]


def test_new_node_without_a_name(tmp_path):
    x = new_object(tmp_path)
    add_node(x, "NormalMap", "NormalMap", "Normal", "Normal", "n.png")
    x.surfs["a"].nodes.servers[0].tag = None
    x.surfs["a"].vers = 2002
    x.write()
    surf = read(x.filename).surfs["a"]
    assert surf.nodes.find("NormalMap").image.uvname == "u"
    assert surf.vers == 2002


def test_node_errors(tmp_path):
    x = new_object(tmp_path)
    add_node(x, "Image", "A", "Color", "Color", "a.png")
    nodes = x.surfs["a"].nodes
    (node,) = nodes.servers
    nodes.servers = []
    with pytest.raises(ValueError, match="missing node: A"):
        x.write()
    nodes.servers = [node, node]
    with pytest.raises(ValueError, match="same name: A"):
        x.write()
    nodes.servers = [node]
    node.image.clipid = 9
    with pytest.raises(ValueError, match="image of a node is missing: A"):
        x.write()
    node.image = None
    with pytest.raises(ValueError, match="without an image: A"):
        x.write()
    node.name = "Mixer"
    with pytest.raises(ValueError, match="new Mixer node can't be written"):
        x.write()


def test_changed_values(tmp_path):
    """A value that is changed is written, not the raw data."""
    x = read("tests/basic/src/LWO2/box/box7.lwo")
    surf = next(s for s in x.surfs.values() if s.texture_blocks)
    surf.colr = (0, 0.5, 1)
    surf.rind = 1.5  # Without this block in the file
    surf.side = None
    surf.texture_blocks[0].opac = 0.25
    surf.texture_blocks[0].position.size = (2, 3, 4, 0)
    surf.texture_blocks.append(_surf_texture())
    x.clips[1] = "Images/other.png"
    count = len(surf.texture_blocks)

    _, y = write_again(tmp_path, x)
    result = y.surfs[surf.name]
    assert (result.colr, result.rind, result.side) == ((0, 0.5, 1), 1.5, None)
    assert result.texture_blocks[0].opac == 0.25
    assert result.texture_blocks[0].position.size == (2, 3, 4, 0)
    assert len(result.texture_blocks) == count
    assert y.clips[1] == "Images/other.png"


def test_clip_of_a_node_is_not_written(tmp_path):
    x = new_object(tmp_path)
    x.clips[x.lwo.FIRST_NODE_CLIP] = "node.png"
    x.write()
    assert read(x.filename).clips == {}


def test_errors(tmp_path):
    x = new_object(tmp_path)
    x.layers[0].pols[0][0] = 4
    with pytest.raises(ValueError, match="missing point"):
        x.write()
    x = new_object(tmp_path)
    x.layers[0].surf_tags = {1: [0]}
    with pytest.raises(ValueError, match="isn't in tags"):
        x.write()
    x.layers[0].surf_tags = {0: [2]}
    with pytest.raises(ValueError, match="missing polygon"):
        x.write()
    x = new_object(tmp_path)
    x.surfs["a"].cmnt = "a" * 0x10000
    with pytest.raises(ValueError, match="Too much data"):
        x.write()
    assert not (tmp_path / "new.lwo").exists()

    infile = write_lwo(tmp_path / "x.lwo", b"LWO2", layer(0, 0, 0.0))
    with pytest.raises(ValueError, match="needs its name"):
        read(infile).write()
    x = read("tests/basic/src/LWO3/box/box0.lwo")
    with pytest.raises(lwoUnsupportedFileException, match="LWO3"):
        x.write(tmp_path / "new.lwo")


@pytest.mark.parametrize("index", [0, 0xFEFF, 0xFF00, 0xFFFFFE])
def test_index(index):
    data = write_vx(index)
    assert read_vx(data, 0) == (index, len(data))


def test_index_too_large():
    for index in (-1, 0xFFFFFF):
        with pytest.raises(ValueError):
            write_vx(index)


@pytest.mark.parametrize(
    "layout, value, envelopes",
    [
        ("fE", 0.5, [70000]),
        ("HfEfE", (1, 0.5, 2.0), [0, 8]),
        ("4SX", ("RGB ", "odd", 3), []),
        ("*", (1.0, 2.0), []),
        ("HR", (1, b"abc"), []),
    ],
)
def test_encode_is_the_reverse_of_decode(layout, value, envelopes):
    data = encode(value, layout, tuple(envelopes))
    assert decode(data, layout) == (value, envelopes)
