"""Write scenes, and compare them with what was read."""

import math

import pytest

from lwo_strut.lwoBase import _obj_envelope
from lwo_strut.lwoExceptions import lwoUnsupportedFileException
from lwo_strut.lwsScene import (
    BONE,
    CAMERA,
    LIGHT,
    OBJECT,
    _scene_bone,
    _scene_camera,
    _scene_light,
    _scene_object,
    _scene_plugin,
    item_id,
    lwsScene,
)

CONSTANT = ["{ Envelope", "  1", "  Key 1 0 0 0 0 0 0 0 0", "  Behaviors 1 1", "}"]


def load(path):
    x = lwsScene(str(path))
    x.read()
    return x


def make(tmp_path, *lines, version=5):
    path = tmp_path / "in.lws"
    path.write_text("\n".join(["LWSC", str(version), *lines, ""]))
    return load(path)


def rewrite(scene, tmp_path):
    path = tmp_path / "out.lws"
    scene.write(str(path))
    return load(path)


def get_lines(path):
    return [x.strip() for x in path.read_text().split("\n") if x.strip()]


def compare(a, b):
    assert a.items == b.items
    names = ("settings", "envelopes", "blocks", "plugins", "version", "fps")
    for name in (*names, "first_frame", "last_frame", "current_frame", "sections"):
        assert getattr(a, name) == getattr(b, name), name


LINES = [
    "FirstFrame 0",
    "LastFrame 60",
    "FramesPerSecond 24",
    "Plugin MasterHandler 1 Something",
    "1 2",
    "EndPlugin",
    "",
    "AddNullObject 10000000 Two Words",
    "// LINK=10000001",
    "ShowObject 7 7",
    "ObjectMotion",
    "NumChannels 1",
    "Channel 0",
    "{ Envelope",
    "  2",
    "  Key 0.1 0 0 0 0 0 0 0 0",
    "  Key 3 1.5 5 -0.1 0.2 0.1 -0.3 0 0",
    "  Behaviors 2 3",
    "  { ChannelHandler",
    '    "Follower"',
    "    0",
    "  }",
    "}",
    "PivotPosition 0 0.123456789 0",
    "NodeDisplacement 0",
    "{ Nodal_Block",
    "  { Root",
    "    Zoom 1",
    "  }",
    "}",
    "Plugin ItemMotionHandler 3 Mover",
    "EndPlugin",
    "PluginEnabled 0",
    "",
    "LoadObjectLayer 2 10000001 a folder/box.lwo",
    "ObjectMotion",
    "ParentItem 10000000",
    "AddBone 40000001",
    "BoneName Arm",
    "BoneMotion",
    "",
    "AmbientColor 1 1 1",
    "AmbientIntensity 0.25",
    "",
    "AddLight 20000000",
    "LightName Key",
    "LightMotion",
    "LightColor (envelope) (envelope) (envelope)",
    *CONSTANT,
    *CONSTANT,
    *CONSTANT,
    "LightIntensity 0.123",
    "LightConeAngle 30",
    "",
    "AddCamera 30000000",
    "CameraMotion",
    "ZoomFactor (envelope)",
    *CONSTANT,
    "",
    "BackdropColor 0 0.5 0",
    "Plugin PixelFilterHandler 1 Glow",
    "EndPlugin",
    "Clip 0",
    "{ ClipObject",
    "  1",
    "}",
    "Clip 1",
    "{ ClipObject",
    "  2",
    "}",
    "AnimationSaver a.avi",
    "data",
    "EndPlugin",
]


def test_same_file(tmp_path):
    x = make(tmp_path, *LINES)
    y = rewrite(x, tmp_path)
    compare(x, y)
    assert x.blocks["Clip"][0].name == "ClipObject"
    before = get_lines(tmp_path / "in.lws")
    after = get_lines(tmp_path / "out.lws")
    # LightWave isn't given the plugins and settings in exactly the same order.
    assert sorted(before) == sorted(after)
    assert not y.objects[0].plugins[0].enabled


def test_scene_without_ids(tmp_path):
    x = lwsScene("tests/basic/scenes/box.lws")
    x.read()
    y = rewrite(x, tmp_path)
    compare(x, y)
    assert "AddNullObject Ship" in get_lines(tmp_path / "out.lws")
    # There would be another object with this ID.
    x.items.remove(x.objects[0])
    with pytest.raises(ValueError, match="in order"):
        x.write(str(tmp_path / "no.lws"))
    assert not (tmp_path / "no.lws").exists()


def test_changes(tmp_path):
    x = make(tmp_path, *LINES)
    null, box = x.objects
    light, camera = x.lights[0], x.cameras[0]
    x.fps, x.last_frame, x.current_camera = 25, 10, 0
    box.parent = None
    null.parent = box.id
    null.pivot = [0, 2, 0]
    null.pivot_rotation = (0, math.pi / 2, 0)
    light.intensity, light.cone_angle, light.name = 2.5, math.radians(20), "New\nname"
    light.range = 3
    light.color = (0, 0, 0)  # It has keys, so this isn't used
    camera.frame_size = (640, 480)
    camera.target = null.id
    box.bones_from = null.id

    y = rewrite(x, tmp_path)
    assert (y.fps, y.last_frame, y.current_camera) == (25, 10, 0)
    null, box = y.objects
    light, camera = y.lights[0], y.cameras[0]
    assert (box.parent, null.parent) == (None, box.id)
    assert null.pivot == (0, 2, 0)
    assert null.pivot_rotation == pytest.approx((0, math.pi / 2, 0))
    assert (light.intensity, light.range, light.name) == (2.5, 3, "New name")
    assert light.cone_angle == pytest.approx(math.radians(20))
    assert light.color == (1, 1, 1)
    assert (camera.frame_size, camera.target) == ((640, 480), null.id)
    assert box.text("UseBonesFrom") == "1"


def test_older_keywords(tmp_path):
    lines = ["AddNullObject A", "ObjectMotion", "AddNullObject B", "ObjectMotion"]
    lines += ["ParentObject 1", "AddLight", "LightMotion", "LgtIntensity 1"]
    x = make(tmp_path, *lines, version=3)
    a, b = x.objects
    a.parent, b.parent, x.lights[0].intensity = b.id, None, 0.5
    y = rewrite(x, tmp_path)
    assert [i.parent for i in y.objects] == [b.id, None]
    assert y.lights[0].settings["LgtIntensity"] == ["0.5"]


def test_new_scene(tmp_path):
    x = lwsScene(str(tmp_path / "new.lws"))
    x.first_frame, x.last_frame, x.fps = 1, 48, 23.976
    x.settings["BackdropColor"] = ["1 0 0"]
    x.settings["AmbientIntensity"] = ["0.5"]
    null = _scene_object(item_id(OBJECT, 0), "Null")
    ship = _scene_object(item_id(OBJECT, 1), "ship", "ship.lwo", 3)
    ship.parent = null.id
    ship.place((1, 2, 3), (0.1, 0.2, 0.3), (-1, 1, 2))
    bone = _scene_bone(item_id(BONE, 0, 1), ship.id)
    bone.name = "Arm"
    light = _scene_light(item_id(LIGHT, 0))
    light.name, light.type, light.color = "Lamp", 2, (1, 0.5, 0)
    light.plugins.append(_scene_plugin("LightHandler", "SpotLight"))
    envelope = _obj_envelope()
    envelope.keys = [(0, 1, "LINE", ()), (2, 1e-7, "STEP", (1, 2))]
    light.envelopes["LightIntensity"] = [envelope]
    camera = _scene_camera(item_id(CAMERA, 0))
    camera.place((0, 0, -5))
    x.items = [camera, light, null, ship, bone]
    x.write()

    y = load(tmp_path / "new.lws")
    assert (y.version, y.first_frame, y.last_frame, y.fps) == (5, 1, 48, 23.976)
    assert y.text("FrameStep") == "1"
    assert y.numbers("BackdropColor") == [1, 0, 0]
    assert y.sections["BackdropColor"] == 2
    assert y.sections["AmbientIntensity"] == 1
    assert [i.kind for i in y.items] == ["null", "object", "bone", "light", "camera"]
    null, ship, bone, light, camera = y.items
    assert (ship.path, ship.layer, ship.parent) == ("ship.lwo", 3, null.id)
    assert ship.motion(0) == ((1, 2, 3), (0.1, 0.2, 0.3), (-1, 1, 2))
    assert null.motion(0) == ((0, 0, 0), (0, 0, 0), (1, 1, 1))
    assert (bone.owner, bone.name) == (ship.id, "Arm")
    assert (light.name, light.type, light.color) == ("Lamp", 2, (1, 0.5, 0))
    keys = light.envelopes["LightIntensity"][0].keys
    assert keys == [(0, 1, "LINE", (0,) * 6), (2, 1e-7, "STEP", (1, 2, 0, 0, 0, 0))]
    assert len(camera.channels) == 6
    assert camera.motion(0)[0] == (0, 0, -5)


def test_falloff_in_another_version(tmp_path):
    """On is inverse squared in version 8, the older ones have a number for it."""
    x = make(tmp_path, "AddLight 20000000", "LightFalloffType 1", version=8)
    same = rewrite(x, tmp_path)
    assert same.lights[0].settings["LightFalloffType"] == ["1"]
    x.version = 5
    older = rewrite(x, tmp_path)
    assert older.lights[0].settings["LightFalloffType"] == ["3"]
    assert older.lights[0].falloff == same.lights[0].falloff == 3


def test_settings_without_a_camera(tmp_path):
    """They aren't given to the last light."""
    x = lwsScene(str(tmp_path / "new.lws"))
    x.settings["BackdropColor"] = ["1 0 0"]
    x.items = [_scene_light(item_id(LIGHT, 0))]
    x.write()
    assert load(tmp_path / "new.lws").numbers("BackdropColor") == [1, 0, 0]


def test_errors(tmp_path):
    x = make(tmp_path, *LINES)
    with pytest.raises(ValueError, match="needs its name"):
        x.write()
    out = tmp_path / "out.lws"
    x.items[0].channels[0].keys[0] = (0, 0, None, ())
    with pytest.raises(ValueError, match="shape"):
        x.write(str(out))
    x.items[0].place((math.nan, 0, 0))
    with pytest.raises(ValueError, match="number"):
        x.write(str(out))
    x.items[0].id = x.items[1].id
    with pytest.raises(ValueError, match="own ID"):
        x.write(str(out))
    x = make(tmp_path, "AddNullObject 10000000 A", version=1)
    with pytest.raises(lwoUnsupportedFileException, match="version 1"):
        x.write(str(out))
    assert not out.exists()
