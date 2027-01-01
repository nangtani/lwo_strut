import io
import struct

import pytest

from lwo_strut.lwoChunk import ANON, LWO3Block, read_file_chunks, read_string
from lwo_strut.lwoObject import chd, lwoObject


def block(name, data):
    return struct.pack(">4sL", name, len(data)) + data + b"\0" * (len(data) % 2)


def form(name, *blocks):
    return block(b"FORM", name + b"".join(blocks))


def write_lwo(path, version, *chunks):
    path.write_bytes(form(version, *chunks))
    return str(path)


def layer(index, flags, x):
    """A layer of one triangle, placed at x."""
    pnts = [(x, 0, 0), (x + 1, 0, 0), (x, 1, 0)]
    return (
        block(b"LAYR", struct.pack(">HHfff", index, flags, 0, 0, 0) + b"\0\0")
        + block(b"PNTS", b"".join(struct.pack(">fff", *p) for p in pnts))
        + block(b"BBOX", struct.pack(">6f", x, 0, 0, x + 1, 1, 0))
        + block(b"POLS", b"FACE" + struct.pack(">4H", 3, 0, 1, 2))
        + block(b"PTAG", b"SURF" + struct.pack(">2H", 0, index))
    )


def read(infile, load_hidden=True):
    x = lwoObject(infile)
    ch = chd()
    ch.load_hidden = load_hidden
    x.read(ch)
    return x


def test_file_chunks_padding():
    f = io.BytesIO(block(b"ODD ", b"abc") + block(b"EVEN", b"defg") + b"end")
    assert list(read_file_chunks(f)) == [(b"ODD ", b"abc"), (b"EVEN", b"defg")]


def test_file_cut_short(tmp_path, caplog):
    whole = open("tests/basic/src/LWO3/box/box0.lwo", "rb").read()
    infile = tmp_path / "short.lwo"
    infile.write_bytes(whole)
    read(str(infile))
    assert "cut short" not in caplog.text

    infile.write_bytes(whole[:700])
    x = read(str(infile))
    assert "cut short" in caplog.text
    assert len(x.layers[0].pnts) == 8


@pytest.mark.parametrize(
    "source",
    [
        "LWO/box/box3-uv-layers.lwo",
        "LWO2/box/box3-uv-layers.lwo",
        "LWO2/box/box11.lwo",
        "LWO3/box/box3-uv-layers.lwo",
    ],
)
def test_file_cut_short_anywhere(tmp_path, source):
    whole = open(f"tests/basic/src/{source}", "rb").read()
    infile = tmp_path / "short.lwo"
    for size in range(12, len(whole), len(whole) // 50):
        infile.write_bytes(whole[:size])
        x = read(str(infile))
        for y in x.layers:
            assert all(i < len(y.pnts) for pol in y.pols for i in pol)


def test_read_string():
    assert read_string(b"abc\0next") == ("abc", 4)
    assert read_string(b"ab\0\0next") == ("ab", 4)
    assert read_string(b"\0\0next") == ("", 2)
    assert read_string(b"xxabc\0", 2) == ("abc", 6)
    # An unterminated string still has to move the offset on.
    assert read_string(b"abc")[1] >= 3


def test_nested_blocks():
    data = form(b"BLOK", form(b"IMAP", block(ANON, b"\x80\0")), block(b"PROJ", b"\0\5"))
    (blok,) = LWO3Block(b"TXTR", data, True)
    assert [b.name for b in blok] == [b"IMAP", b"PROJ"]
    assert blok.find(b"IMAP").value.data == b"\x80\0"
    assert blok.find(b"PROJ").unpack(">H") == (5,)
    assert blok.find(b"NONE") is None


def test_hidden_layers(tmp_path):
    for version in (b"LWO2", b"LWO3"):
        infile = write_lwo(
            tmp_path / "hidden.lwo",
            version,
            block(b"TAGS", b"a\0b\0c\0"),
            layer(0, 0, 0.0),
            layer(1, 1, 10.0),
            layer(2, 0, 20.0),
        )
        x = read(infile, load_hidden=True)
        assert [y.index for y in x.layers] == [0, 1, 2]

        x = read(infile, load_hidden=False)
        assert [y.index for y in x.layers] == [0, 2]
        assert [len(y.pnts) for y in x.layers] == [3, 3]
        assert [len(y.pols) for y in x.layers] == [1, 1]
        assert [y.surf_tags for y in x.layers] == [{0: [0]}, {2: [0]}]
        assert x.layers[0].bbox[1] == (1, 1, 0)


def test_hidden_first_layer():
    x = read("tests/basic/src/LWO2/box/box6-hidden.lwo", load_hidden=False)
    assert [y.index for y in x.layers] == [0]
    assert len(x.layers[0].pnts) == 8


def test_background_layers(tmp_path):
    """LWLO files have a flag for the active layers, not for the hidden ones."""
    chunks = [block(b"SRFS", b"a\0b\0c\0")]
    for index, flags, name in (
        (1, 1, b"noname\0\0"),
        (3, 0, b"Old\0"),
        (6, 1, b"New\0"),
    ):
        chunks += [
            block(b"LAYR", struct.pack(">HH", index, flags) + name),
            block(b"PNTS", struct.pack(">9f", index, 0, 0, 1, 0, 0, 0, 1, 0)),
            block(b"POLS", struct.pack(">5h", 3, 0, 1, 2, 1)),
            block(b"PCHS", struct.pack(">5h", 3, 0, 1, 2, 2)),
            block(b"CRVS", struct.pack(">5H", 2, 0, 1, 3, 0)),
        ]
    # This isn't part of the last layer, which is in the background here.
    chunks += chunks[6:11] + [block(b"SURF", b"a\0" + b"COLR\0\4\xff\0\0\0")]
    infile = write_lwo(tmp_path / "layers.lwo", b"LWLO", *chunks)

    x = read(infile, load_hidden=True)
    assert [y.name for y in x.layers] == ["Layer 1", "Old", "New", "Old"]
    assert [y.flags for y in x.layers] == [0, 1, 0, 1]

    x = read(infile, load_hidden=False)
    assert [(y.index, y.name) for y in x.layers] == [(1, "Layer 1"), (6, "New")]
    assert [y.pnts[0][0] for y in x.layers] == [1, 6]
    for y in x.layers:
        assert (len(y.pnts), len(y.pols)) == (3, 2)
        assert y.surf_tags == {0: [0], 1: [1]}
        assert len(y.other_pols["CURV"]) == 1
    assert x.surfs["a"].colr == [1, 0, 0]


def test_bone_surface_tags(tmp_path):
    """The surface tags after skelegons aren't for the polygons."""
    infile = write_lwo(
        tmp_path / "bones.lwo",
        b"LWO2",
        block(b"TAGS", b"a\0b\0"),
        layer(0, 0, 0.0),
        block(b"POLS", b"BONE" + struct.pack(">3H", 2, 0, 1)),
        block(b"PTAG", b"SURF" + struct.pack(">2H", 0, 1)),
    )
    x = read(infile)
    assert x.layers[0].bones == [[0, 1]]
    assert x.layers[0].surf_tags == {0: [0]}


def test_unknown_surface_block(tmp_path):
    infile = write_lwo(
        tmp_path / "surf.lwo",
        b"LWO2",
        block(
            b"SURF",
            b"a\0\0\0" + b"ZZZZ\0\2\0\0" + b"DIFF\0\6" + struct.pack(">fH", 0.5, 0),
        ),
    )
    assert read(infile).surfs["a"].diff == 0.5


def material(server, *entries):
    """A surface with one material node, connected to the surface."""
    tag = form(
        b"NTAG", block(b"NNME", b"Mat (1)\0"), form(b"NDTA", form(b"ADAT", *entries))
    )
    other = form(b"NTAG", block(b"NNME", b"Surface\0"), form(b"NDTA"))
    return form(
        b"SURF",
        block(ANON, b"paint\0\0\0"),
        form(
            b"NODS",
            form(
                b"NNDS",
                block(b"NSRV", server + b"\0" * (2 - len(server) % 2)),
                tag,
                block(b"NSRV", b"Surface\0"),
                other,
            ),
            form(
                b"NCON",
                block(b"INME", b"Surface\0"),
                block(b"IINM", b"Material\0\0"),
                block(b"IINN", b"Mat (1)\0"),
                block(b"IONM", b"Material\0\0"),
            ),
        ),
    )


def entry(name, *values):
    data = struct.pack(f">L{len(values)}d", len(values), *values)
    return form(
        b"ENTR",
        block(b"NAME", name + b"\0" * (2 - len(name) % 2)),
        form(b"VALU", block(ANON, b"vparam\0\0"), form(b"VALU", block(ANON, data))),
    )


def test_material_nodes(tmp_path):
    entries = entry(b"Color", 0.1, 0.2, 0.3), entry(b"Specular", 0.7)
    infile = write_lwo(tmp_path / "s.lwo", b"LWO3", material(b"Standard", *entries))
    surf = read(infile).surfs["paint"]
    assert surf.colr == (0.1, 0.2, 0.3)
    assert surf.spec == 0.7
    # The material isn't the last node, every node has to be kept.
    assert [n.name for n in surf.nodes.servers] == ["Standard", "Surface"]


def test_other_material(tmp_path):
    """Only the color is used, the rest is kept on the node."""
    entries = entry(b"Color", 0.1, 0.2, 0.3), entry(b"Specular", 0.7)
    infile = write_lwo(tmp_path / "o.lwo", b"LWO3", material(b"Skin", *entries))
    surf = read(infile).surfs["paint"]
    assert surf.colr == (0.1, 0.2, 0.3)
    assert surf.spec == 0.0
    assert surf.nodes.material.values["Specular"] == (0.7,)


def text(s):
    s = s.encode() + b"\0"
    return s + b"\0" * (len(s) % 2)


def node(server, name, data):
    tag = form(b"NTAG", block(b"NNME", text(name)), form(b"NDTA", data))
    return block(b"NSRV", text(server)) + tag


def link(source, output, target, name):
    return (
        block(b"INME", text(target))
        + block(b"IINM", text(name))
        + block(b"IINN", text(source))
        + block(b"IONM", text(output))
    )


def surface(nodes, links):
    return form(
        b"SURF",
        block(ANON, b"paint\0\0\0"),
        form(b"NODS", form(b"NNDS", *nodes), form(b"NCON", *links)),
    )


def setting(name, *values):
    """An image node setting, laid out as LightWave writes it."""
    data = struct.pack(f">{len(values)}fH", *values, 0)
    return form(
        name,
        form(
            b"VPRM",
            block(ANON, struct.pack(">2L", 3, 0)),
            form(b"VPVL", block(ANON, data)),
        ),
    )


def image(clip):
    return b"".join(
        [
            setting(b"IOPC", 0.5),
            block(b"IINV", struct.pack(">L", 1)),
            form(b"IIMG", form(b"CLIP", clip, block(b"FLAG", b"\0\0\0\x80"))),
            block(b"IMAP", struct.pack(">L", 5)),
            block(b"IAXS", struct.pack(">L", 2)),
            setting(b"ISCL", 1.0, 2.0, 3.0),
            block(b"IUVI", text("UVChannel_1")),
        ]
    )


def still(path):
    return form(b"STIL", block(ANON, text(path)))


def test_principled_material(tmp_path):
    thin = form(
        b"ENTR",
        block(b"NAME", text("Thin")),
        form(b"VALU", block(ANON, b"int\0" + struct.pack(">L", 1))),
    )
    used = [
        entry(b"Color", 0.1, 0.2, 0.3),
        entry(b"Roughness", 0.4),
        entry(b"Metallic", 0.6),
        entry(b"Luminous", 2.0),
        entry(b"Luminous Color", 0.7, 0.8, 0.9),
        thin,
    ]
    nodes = [
        node("Surface", "Surface", b""),
        node("Standard", "Standard (1)", entry(b"Color", 1.0, 0.0, 0.0)),
        node("Principled BSDF", "Principled BSDF (1)", entry(b"Color", 0.0, 1.0, 0.0)),
        node("Principled BSDF", "Principled BSDF (2)", b"".join(used)),
        node("Image", "Image (1)", image(still("C:a/color.png"))),
        node("Image", "Image (2)", image(still("C:a/shared.png"))),
        node("Image", "Image (3)", image(still("C:a/unused.png"))),
        node("NormalMap", "NormalMap (1)", image(still("C:a/normal.png"))),
        node("Turbulence", "Turbulence (1)", b""),
    ]
    links = [
        link("Principled BSDF (2)", "Material", "Surface", "Material"),
        link("NormalMap (1)", "Normal", "Surface", "Normal"),
        link("Image (1)", "Color", "Principled BSDF (2)", "Color"),
        link("Image (2)", "Red", "Principled BSDF (2)", "Roughness"),
        link("Image (2)", "Color", "Principled BSDF (2)", "Metallic"),
        link("Turbulence (1)", "Color", "Principled BSDF (2)", "Luminous Color"),
    ]
    clip = form(b"CLIP", block(ANON, struct.pack(">L", 3)), still("C:a/color.png"))
    infile = write_lwo(tmp_path / "p.lwo", b"LWO3", clip, surface(nodes, links))
    x = read(infile)
    surf = x.surfs["paint"]

    # Not the leftover materials, which are in the file before it.
    assert surf.material == "Principled BSDF"
    assert surf.colr == (0.1, 0.2, 0.3)
    assert (surf.roughness, surf.metallic, surf.lumi) == (0.4, 0.6, 2.0)
    assert surf.lumi_colr == (0.7, 0.8, 0.9)
    assert surf.nodes.material.values["Thin"] == (1,)

    found = {
        channel: [(x.clips[t.clipid], t.output, t.channel) for t in textures]
        for channel, textures in surf.textures.items()
    }
    assert found == {
        "COLR": [("C:a/color.png", "Color", "COLR")],
        "Roughness": [("C:a/shared.png", "Red", "Roughness")],
        "Metallic": [("C:a/shared.png", "Color", "Metallic")],
        "NORM": [("C:a/normal.png", "Normal", "NORM")],
    }
    (texture,) = surf.textures["COLR"]
    assert texture.clipid == 3  # The same image as the top level clip
    assert (texture.opac, texture.nega) == (0.5, 1)
    assert (texture.projection, texture.axis, texture.uvname) == (5, 2, "UVChannel_1")
    assert texture.position.size == (1.0, 2.0, 3.0, 0)


def test_image_sequence(tmp_path):
    # Digits, flags, offset, reserved, start and end, as in a real file.
    header = bytes.fromhex("04110000000000010032")
    data = header + text("F:Objects/shed_") + text(".png")
    clip = form(
        b"CLIP",
        block(ANON, struct.pack(">L", 38)),
        form(b"ISEQ", block(ANON, data)),
        block(b"TIME", b"\0" * 20),
    )
    x = read(write_lwo(tmp_path / "i.lwo", b"LWO3", clip))
    assert x.clips == {38: "F:Objects/shed_0001.png"}
