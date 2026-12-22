import io
import struct

from lwo_strut.lwoChunk import ANON, LWO3Block, read_file_chunks, read_string
from lwo_strut.lwoObject import lwoObject, chd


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
        block(b"SURF", b"a\0\0\0" + b"ZZZZ\0\2\0\0" + b"DIFF\0\6" + struct.pack(">fH", 0.5, 0)),
    )
    assert read(infile).surfs["a"].diff == 0.5


def material(server, *entries):
    """A surface with one material node, connected to the surface."""
    tag = form(b"NTAG", block(b"NNME", b"Mat (1)\0"), form(b"NDTA", form(b"ADAT", *entries)))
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
    infile = write_lwo(tmp_path / "o.lwo", b"LWO3", material(b"Principled", *entries))
    surf = read(infile).surfs["paint"]
    assert surf.colr == (0.1, 0.2, 0.3)
    assert surf.spec == 0.0
    assert surf.nodes.material.values["Specular"] == (0.7,)
