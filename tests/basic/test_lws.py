import math

import pytest

from lwo_strut.lwoExceptions import lwoUnsupportedFileException
from lwo_strut.lwsScene import lwsScene


def read(tmp_path, *lines, version=3, newline="\n"):
    infile = tmp_path / "x.lws"
    infile.write_bytes(newline.join(["LWSC", str(version), *lines, ""]).encode())
    x = lwsScene(str(infile))
    x.read()
    return x


def envelope(*keys, behaviors="1 1"):
    """An envelope with keys of (value, time, shape, parameters)."""
    return [
        "{ Envelope",
        f"  {len(keys)}",
        *(f"  Key {' '.join(str(x) for x in key)}" for key in keys),
        f"  Behaviors {behaviors}",
        "}",
    ]


def names(items):
    return [x.name for x in items]


def test_scene():
    x = lwsScene("tests/basic/scenes/box.lws")
    x.read()
    assert (x.name, x.version, x.fps) == ("box", 3, 30)
    assert (x.first_frame, x.last_frame, x.current_frame) == (0, 60, 15)
    assert [i.kind for i in x.items] == ["null", "object", "light", "camera"]
    assert names(x.items) == ["Ship", "box0", "Key", "Camera"]
    assert [i.id for i in x.items] == [0x10000000, 0x10000001, 0x20000000, 0x30000000]

    ship, box = x.objects
    assert (ship.path, ship.layer, ship.parent) == (None, None, None)
    assert ship.channels[0].keys == [
        (0, 0, "TCB", (0,) * 6),
        (1, 3, "TCB", (0,) * 6),
    ]
    assert (box.path, box.layer) == ("src/LWO2/box/box0.lwo", 1)
    assert x.find(box.parent) is ship
    assert box.pivot == (0, 0.5, 0)
    assert len(box.channels) == 9

    light = x.lights[0]
    assert (light.type, light.intensity, light.color) == (0, 1, (1, 0.5, 0))
    assert light.range is None
    camera = x.cameras[0]
    assert len(camera.channels) == 6
    assert (camera.zoom_factor, camera.aperture_height) == (3.2, 0.015)
    assert (camera.frame_size, camera.pixel_aspect) == ((640, 480), 1)

    # What follows the last object and the camera is for the whole scene.
    assert "AmbientColor" not in box.settings
    assert x.numbers("AmbientIntensity") == [0.25]
    assert x.numbers("BackdropColor") == [0, 0, 0.2]
    assert "BackdropColor" not in camera.settings


OLD_SCENE = [
    "FirstFrame 1",
    "FramesPerSecond 25",
    "AddNullObject Goal",
    "ObjectMotion (unnamed)",
    "  9",
    "  1",
    "  0 0 0 0 0 0 1 1 1",
    "  0 0 0 0 0",
    "EndBehavior 1",
    "LoadObject C:\\Ships\\Main Hull.lwo",
    "ObjectMotion (unnamed)",
    "  9",
    "  2",
    "  1 2 3 90 0 0 1 1 1",
    "  0 0 0.5 0 0",
    "  4 5 6 180 0 0 1 1 1",
    "  50 1 0 0 0",
    "EndBehavior 2",
    "ParentObject 1",
    "GoalObject 1",
    "PivotPoint 27 6 0",
    "AmbientColor 255 255 255",
    "AddLight",
    "LightName Spot",
    "LightMotion (unnamed)",
    "  9",
    "  1",
    "  0 0 0 0 0 0 1 1 1",
    "  0 0 0 0 0",
    "EndBehavior 1",
    "TargetObject 2",
    "LightColor 255 0 51",
    "LgtIntensity (envelope)",
    "  1",
    "  2",
    "  0.5",
    "  0 0 0 0 0",
    "  1",
    "  25 0 0 0 0",
    "EndBehavior 1",
    "LightType 2",
    "ConeAngle 30",
    "ShowCamera 1 7",
    "CameraMotion (unnamed)",
    "  9",
    "  1",
    "  0 0 -5 0 0 0 1 1 1",
    "  0 0 0 0 0",
    "EndBehavior 1",
    "ZoomFactor 3.2",
    "SolidBackdrop 1",
]


@pytest.mark.parametrize("newline", ["\n", "\r\n", "\r"])
def test_version_1(tmp_path, newline):
    x = read(tmp_path, *OLD_SCENE, version=1, newline=newline)
    assert names(x.objects) == ["Goal", "Main Hull"]
    goal, hull = x.objects
    assert hull.path == "C:\\Ships\\Main Hull.lwo"
    assert hull.parent == hull.goal == goal.id
    assert hull.pivot == (27, 6, 0)
    # Frames are turned into seconds, and degrees into radians.
    assert hull.channels[0].keys == [
        (0, 1, "TCB", (0.5, 0, 0)),
        (2, 4, "LINE", (0, 0, 0)),
    ]
    assert [k[1] for k in hull.channels[3].keys] == [math.pi / 2, math.pi]
    assert hull.channels[8].post == 2

    light = x.lights[0]
    assert light.target == hull.id
    assert (light.type, light.intensity, light.color) == (2, 0.5, (1, 0, 0.2))
    assert light.cone_angle == pytest.approx(math.pi / 6)
    assert [k[:2] for k in light.envelopes["LgtIntensity"][0].keys] == [
        (0, 0.5),
        (1, 1),
    ]

    assert len(x.cameras) == 1
    assert x.cameras[0].zoom_factor == 3.2
    assert x.numbers("SolidBackdrop") == [1]


def test_version_2(tmp_path):
    x = read(
        tmp_path,
        "LoadObject cube.lwo",
        "ObjectMotion (unnamed)",
        "  2",
        "  2",
        "  0 0 2 0 0 0",
        "  5 1.5 2 0 0 0",
        "  1",
        "  7 0 2 0 0 0",
        "Pre/PostBehavior 1 2 0 4",
        "ShadowOptions 7",
        version=2,
    )
    a, b = x.objects[0].channels.values()
    assert [k[:3] for k in a.keys] == [(0, 0, "TCB"), (1.5, 5, "TCB")]
    assert b.keys[0][1] == 7
    assert (a.pre, a.post, b.pre, b.post) == (1, 2, 0, 4)


def test_ids(tmp_path):
    x = read(
        tmp_path,
        "LoadObjectLayer 2 10000005 Objects/Main Hull.lwo",
        "AddNullObject 10000002 Parent of all",
        "AddBone 40000005",
        "BoneName Root",
        "AddLight 20000003",
        "ParentItem 10000005",
        "TargetItem 10000002",
        version=5,
    )
    assert [i.id for i in x.items] == [0x10000005, 0x10000002, 0x40000005, 0x20000003]
    hull, null, bone, light = x.items
    assert (hull.name, hull.path, hull.layer) == (
        "Main Hull",
        "Objects/Main Hull.lwo",
        2,
    )
    assert null.name == "Parent of all"
    assert bone.owner == null.id
    assert x.find(light.parent) is hull
    assert x.find(light.target) is null


def test_name_like_an_id(tmp_path):
    x = read(tmp_path, "AddNullObject deadbeef")
    assert (x.items[0].name, x.items[0].id) == ("deadbeef", 0x10000000)


def test_bones(tmp_path):
    x = read(
        tmp_path,
        "AddNullObject First",
        "LoadObjectLayer 1 man.lwo",
        "BoneFalloffType 5",
        "AddBone",
        "BoneName Hip",
        "ParentItem 10000001",
        "AddBone",
        "BoneName Knee",
        "PivotRotation 180 0 90",
        "ParentItem 40000001",
        "Plugin DisplacementHandler 1 LW_MorphMixer",
        "EndPlugin",
        "ShadowOptions 7",
    )
    man = x.objects[1]
    hip, knee = x.bones
    assert [i.id for i in x.bones] == [0x40000001, 0x40010001]
    assert hip.owner == knee.owner == hip.parent == man.id
    assert knee.parent == hip.id
    assert knee.pivot_rotation == (math.pi, 0, math.pi / 2)
    # The settings of the object go on after its bones.
    assert man.text("ShadowOptions") == "7"
    assert [p.name for p in man.plugins] == ["LW_MorphMixer"]


def test_envelopes(tmp_path):
    handler = ["  { ChannelHandler", '    "LW_Cycler"', "    0", "  }"]
    motion = envelope((0, 0, 0), (1, 2, 5, 1, 2, 3), behaviors="0 3")
    x = read(
        tmp_path,
        "AddLight",
        "LightMotion",
        "NumChannels 1",
        "Channel 0",
        "",  # One of the scenes that was tested has this.
        *motion[:-1],
        *handler,
        "}",
        "LightColor (envelope)",
        *envelope((0.25, 0, 3)),
        *envelope((0.5, 0, 4)),
        *envelope((1, 0, 9)),
        "LightType 1",
    )
    light = x.lights[0]
    e = light.channels[0]
    assert e.keys == [(0, 0, "TCB", ()), (2, 1, "BEZ2", (1, 2, 3))]
    assert (e.pre, e.post) == (0, 3)
    assert e.plugins == [("LW_Cycler", 0, ["0"])]
    assert light.color == (0.25, 0.5, 1)
    shapes = [e.keys[0][2] for e in light.envelopes["LightColor"]]
    assert shapes == ["LINE", "STEP", None]
    assert light.type == 1


@pytest.mark.parametrize(
    "version, falloffs", [(1, [0, 1, 2, 3]), (5, [0, 1, 2, 3]), (8, [0, 3, 3, 3])]
)
def test_falloff(tmp_path, version, falloffs):
    """Since version 8 it is only off or on, and that is inverse squared."""
    keyword = "LightFalloff" if 1 == version else "LightFalloffType"
    for number, falloff in enumerate(falloffs):
        x = read(tmp_path, "AddLight", f"{keyword} {number}", version=version)
        assert x.lights[0].falloff == falloff
    assert read(tmp_path, "AddLight", version=version).lights[0].falloff is None


def test_plugins_and_blocks(tmp_path):
    x = read(
        tmp_path,
        "AddNullObject A",
        "APSDisplay",
        "{ Group",
        "  { Inner",
        "  }",
        "  AddLight",
        "}",
        "Plugin CustomObjHandler 1 LW_ItemShape",
        "AddLight",
        "\x0b\x1c1",  # Control characters aren't the end of a line.
        "EndPlugin",
        "PluginEnabled 0",
        "Plugin MasterHandler 1 .Scene Editor",
        "EndPlugin",
        "AddCamera",
        "AnimationSaver AVI(.avi)",
        "1000",
        "EndPlugin",
        "SaveRGB 0",
    )
    assert [i.kind for i in x.items] == ["null", "camera"]
    null = x.items[0]
    assert null.blocks == {"APSDisplay": [["{ Inner", "}", "AddLight"]]}
    plugin = null.plugins[0]
    assert (plugin.type, plugin.name) == ("CustomObjHandler", "LW_ItemShape")
    assert not plugin.enabled
    assert len(plugin.lines) == 2
    assert [p.name for p in x.plugins] == [".Scene Editor"]
    assert x.blocks["AnimationSaver"] == [["1000"]]
    assert x.text("SaveRGB") == "0"


def test_aperture_height(tmp_path):
    lines = ["AddCamera", "ZoomFactor 3", "AddCamera", "ApertureHeight 0.024"]
    x = read(tmp_path, *lines)
    assert [c.aperture_height for c in x.cameras] == [0.024, 0.024]
    x = read(tmp_path, *lines, version=5)
    assert [c.aperture_height for c in x.cameras] == [None, 0.024]


def test_decimal_comma(tmp_path):
    x = read(tmp_path, "AddCamera", "ZoomFactor 2,5")
    assert x.cameras[0].zoom_factor == 2.5


def test_missing_items(tmp_path, caplog):
    x = read(tmp_path, "AddLight", "ParentItem 10000007", "TargetObject 3")
    assert x.lights[0].parent == 0x10000007
    assert x.lights[0].target is None
    assert x.find(0x10000007) is None
    assert "10000007 doesn't exist" in caplog.text
    assert "TargetObject 3 doesn't exist" in caplog.text


@pytest.mark.parametrize("version", [1, 3])
def test_cut_short(tmp_path, version):
    if 1 == version:
        lines = OLD_SCENE
    else:
        with open("tests/basic/scenes/box.lws") as f:
            lines = f.read().split("\n")[2:]
    for end in range(len(lines)):
        read(tmp_path, *lines[:end], version=version)


@pytest.mark.parametrize("data", [b"", b"FORM\0\0", b"LWSC", b"LWSC\nx\n"])
def test_unsupported(tmp_path, data):
    infile = tmp_path / "x.lws"
    infile.write_bytes(data)
    with pytest.raises(lwoUnsupportedFileException):
        lwsScene(str(infile)).read()


def test_joined_lines(tmp_path):
    # This is how LightWave writes them.
    bone = ["AddBone", "BoneName Elbow", "HController 3", "HLimits -12 170"]
    x = read(
        tmp_path,
        "AddNullObject A",
        "AddNullObject B",
        *bone,
        "HJointStiffness 0.5PController 3",
        "PJointStiffness 0ParentItem 10000000",
    )
    assert x.bones[0].parent == x.objects[0].id
    assert x.bones[0].numbers("HJointStiffness") == [0.5]
    assert x.bones[0].integer("PController") == 3


def test_bones_from(tmp_path):
    lines = ["AddNullObject A", "UseBonesFrom 2", "AddNullObject B"]
    x = read(tmp_path, *lines)
    assert [i.bones_from for i in x.objects] == [x.objects[1].id, None]
