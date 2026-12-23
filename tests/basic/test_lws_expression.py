import math

import pytest
from test_lws import envelope, read  # type: ignore[import-not-found]

from lwo_strut.lwsExpression import ExpressionError, evaluate, parse


def value(text, **channels):
    return evaluate(parse(text), lambda part: channels[part[1]])


@pytest.mark.parametrize(
    "text, result",
    [
        ("1 + 2 * 3", 7),
        ("(1 + 2) * 3", 9),
        ("8 / 2 / 2 - 1 - 1", 0),
        ("-2 * -(3)", 6),
        ("6/3*-180", -360),
        ("2 ^ 3 ^ 2", 512),
        ("-2 ^ 2", -4),
        (".5e1", 5),
        ("sin(0) + cos(0)", 1),
        ("atan(1) * 4", math.pi),
        ("max(1, min(5, 3))", 3),
        ("1 < 2 ? 10 : 20", 10),
        ("0 ? 1 : 0 ? 2 : 3", 3),
        ("1 && !0 || 0", 1),
        ("[A] <= 0.5 ? [A] * -2 : -1", -0.5),
        ("[A] * Value", 0.75),
    ],
)
def test_expression(text, result):
    assert value(text, A=0.25, value=3) == pytest.approx(result)


@pytest.mark.parametrize(
    "text", ["", "1 +", "(1", "1 2", "[A", "foo(1)", "bar", "1 $ 2", "sin(1", "1 ? 2"]
)
def test_unreadable(text):
    with pytest.raises(ExpressionError):
        parse(text)


@pytest.mark.parametrize("text", ["1 / 0", "sqrt(-1)", "sin(1, 2)", "exp(10000)"])
def test_no_value(text):
    with pytest.raises(ExpressionError):
        value(text)


def linked(name, value=0):
    """An envelope that has an expression."""
    first, *middle, last = envelope((value, 0, 3))
    link = [
        "  { ChannelHandler",
        '    ".EnvExprLink"',
        "    0",
        "    1",
        f'    "{name}"',
    ]
    return [first, *middle, *link, "  }", last]


def motion(**channels):
    lines = ["ObjectMotion", "NumChannels 9"]
    for i in range(9):
        lines += [f"Channel {i}", *channels.get(f"c{i}", envelope((i > 5, 0, 3)))]
    return lines


def library(**expressions):
    lines = [f'  Expression "{k}" "{v}" 0' for k, v in expressions.items()]
    start = ["GraphEditorData", "{ GraphEd_Favorites", "}", "{ GE_Expression_Lib"]
    return [*start, f"  {len(lines)}", *lines, "}"]


SLIDER = [
    "Plugin MasterHandler 1 LW_MasterChannel",
    "1",
    "2",
    '"Turn"',
    '"MC"',
    *envelope((0, 0, 3), (40, 1, 3)),
    "EndPlugin",
]
PANEL = [
    "Plugin CustomObjHandler 1 Sliders",
    "2",
    "0 0",
    '"MC"',
    '"Turn"',
    "0",
    "0 35",
    "0.9 0.3 0.9",
    "EndPlugin",
]


def test_slider(tmp_path):
    x = read(
        tmp_path,
        *SLIDER,
        "AddNullObject Nacelle",
        *motion(c0=linked("Move"), c5=linked("Turn", 1), c1=linked("Gone", 7)),
        "AddNullObject Panel",
        *motion(),
        *PANEL,
        "AddCamera",
        "CurrentCamera 0",
        *library(Move="2*(1-cos([MC.Turn]*0.01745))", Turn="[MC.Turn]*-1"),
    )
    assert x.sliders["MC.Turn"].evaluate(0.5) == 20
    assert x.slider_ranges == {"MC.Turn": (0, 35)}
    nacelle = x.objects[0]
    # An expression has degrees, and the motion radians.
    position, rotation, _ = x.motion(nacelle, 0.5)
    assert rotation == pytest.approx((0, 0, math.radians(-20)))
    assert position == pytest.approx((2 * (1 - math.cos(20 * 0.01745)), 7, 0))
    # The keys on their own
    assert nacelle.motion(0.5)[1][2] == 1


def test_names(tmp_path):
    x = read(
        tmp_path,
        "LoadObjectLayer 1 Objects/Gear.lwo",
        *motion(c4=envelope((1, 0, 3))),
        "LoadObjectLayer 3 Objects/Gear.lwo",
        *motion(c1=envelope((5, 0, 3))),
        "AddBone",
        "BoneName Bone",
        "BoneMotion",
        *motion(c2=envelope((6, 0, 3)))[1:],
        "AddBone",
        "BoneName Bone",
        "BoneMotion",
        *motion(c2=envelope((8, 0, 3)))[1:],
        "AddNullObject A.B",
        *motion(c0=envelope((9, 0, 3))),
        "AddLight",
        "LightName Key",
        *motion()[1:],
        "LightIntensity 0.5",
    )

    def get(name):
        item, found, key = x.find_channel(name)
        return found.evaluate(0) if found else key and item.number(key)

    assert get("Gear:Layer3.Position.Y") == 5
    assert get("Gear.Rotation.P") == get("Gear:Layer1.Rotation.P") == 1
    assert get("Gear:Layer3.Bone (1).Position.Z") == 6
    assert get(">>>gear:layer3.bone (2).position.z<<<") == 8
    assert get("A.B.Position.X") == 9
    assert get("Lights.Key.Intensity") == 0.5
    assert get("Gear:Layer3.Bone.Position.Z") is None
    assert get("Surfaces.Hull.Luminosity") is None


def test_expressions_that_are_not_used(tmp_path):
    x = read(
        tmp_path,
        "AddNullObject A",
        *motion(
            c0=linked("Loop", 1),
            c1=linked("Value", 2),
            c2=linked("Broken", 3),
            c3=linked("Lost", 4),
        ),
        "AddCamera",
        "CurrentCamera 0",
        *library(
            Loop="[A.Position.X]+1", Value="Value", Broken="1+", Lost="[B.Scale.X]"
        ),
    )
    position, rotation, _ = x.motion(x.objects[0], 0)
    # The one that depends on itself uses its keys for that.
    assert position == (2, 2, 3)
    assert rotation == (4, 0, 0)
    with pytest.raises(ExpressionError, match="B.Scale.X"):
        x.evaluate(x.objects[0].channels[3], 0, strict=True)


def test_cone_angle(tmp_path):
    lines = ["AddLight", "LightConeAngle (envelope)", *envelope((0.5, 0, 3))]
    x = read(tmp_path, *lines, "LightEdgeAngle 45")
    assert x.lights[0].cone_angle == 0.5
    assert x.lights[0].edge_angle == pytest.approx(math.pi / 4)
