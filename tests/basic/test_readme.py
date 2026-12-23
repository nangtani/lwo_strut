"""The examples in the README have to work."""

import re

from lwo_strut.lwoObject import lwoObject
from lwo_strut.lwsScene import lwsScene


def test_readme_examples(capsys, tmp_path, monkeypatch):
    # The new files of the examples go here.
    save = lwsScene.write
    monkeypatch.setattr(lwsScene, "write", lambda x: save(x, tmp_path / "x.lws"))
    write = lwoObject.write
    monkeypatch.setattr(lwoObject, "write", lambda x: write(x, tmp_path / "x.lwo"))
    with open("README.md", encoding="utf-8") as f:
        readme = f.read()
    examples = re.findall(r"```python\n(.*?)```", readme, re.S)
    assert len(examples) > 1

    names: dict = {}
    for i, example in enumerate(examples):
        exec(compile(example, f"README example {i + 1}", "exec"), names)
        if 0 == i:
            # The output is in the README as well.
            for line in capsys.readouterr().out.splitlines():
                assert "INFO" in line or f"    {line}\n" in readme

    assert "Standard" == names["nodes"].material.name
    image = names["z"].surfs["Side0"].textures["COLR"][0].image
    assert image == names["z"].ch.images[1]
    assert image.endswith("1_noalpha.png")

    x = lwoObject(str(tmp_path / "x.lwo"))
    x.read()
    assert x.layers[0].pnts == [[0, 0, 0], [1, 0, 0], [0, 0, 1]]
    assert x.clips == {1: "Images/paint.png"}
    assert x.surfs["Paint"].textures["COLR"][0].uvname == "UV"

    scene = lwsScene(str(tmp_path / "x.lws"))
    scene.read()
    box = scene.objects[1]
    assert scene.find(box.parent).name == "Ship"
    assert box.motion(0)[0] == (0, 1, 5)
    assert scene.cameras[0].settings["MotionBlur"] == ["0"]
