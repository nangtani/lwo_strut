"""The examples in the README have to work."""

import re


def test_readme_examples(capsys):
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
