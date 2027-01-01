[![Github Build Status](https://github.com/nangtani/lwo_strut/actions/workflows/lwo_strut_test.yml/badge.svg?branch=main)](https://github.com/nangtani/lwo_strut/actions/workflows/lwo_strut_test.yml)

# lwo_strut

A parser for LightWave object files (`.lwo`) and scene files (`.lws`), in plain Python. It reads a file into Python objects: the layers, points, polygons, vertex maps, surfaces, textures, nodes and images. It can also write these objects to an `LWO2` file, and scenes to an `LWSC` file.

The code started as the reading half of the LightWave importer for Blender. The half that made Blender objects was removed, so `bpy` isn't needed.

| Format | LightWave version | Read | Written |
| --- | --- | --- | --- |
| `LWOB`, `LWLO` | before 6 | Yes | No |
| `LWO2` | 6 and later | Yes | Yes |
| `LWO3` | 2018 and later | Yes | No |
| `LWSC` (`.lws`) | all | Yes | From LightWave 6 (version 3) |

## Install

Python 3.10 or later is needed, and nothing else. It is tested on 3.10 to 3.15, and on PyPy 3.10.

There is no package to install with pip. Clone the repository and run your code from there, or copy the `lwo_strut` folder into your own project.

    git clone https://github.com/nangtani/lwo_strut.git
    cd lwo_strut

## Quick start

The examples use the sample files in `tests`, run them from the top folder of the repository.

```python
from lwo_strut.lwoObject import lwoObject

x = lwoObject("tests/basic/src/LWO2/box/box0.lwo")
x.read()

for layer in x.layers:
    print(layer.name, len(layer.pnts), "points", len(layer.pols), "polygons")

for name, surf in x.surfs.items():
    print(name, surf.colr, surf.diff, surf.smooth)
```

This prints, after a few lines of log:

    Layer 1 8 points 6 polygons
    Default (0.7843137383460999, 0.7843137383460999, 0.7843137383460999) 1.0 False

`x.pprint()` prints all of the basic values. `x.elements` has the same values as a dictionary.

The log goes to stdout. Use `lwoObject(infile, logging.WARNING)` for only the warnings and errors. With `logging.DEBUG` an error in the file raises an exception, instead of being logged.

## What is read

| Attribute | Contents |
| --- | --- |
| `x.layers` | List of layers |
| `x.surfs` | Surfaces, by name |
| `x.tags` | Names that the layers refer to by index, for example of the surfaces |
| `x.clips` | Path of each image as it is in the file, by clip ID |
| `x.clip_info` | Everything about each image, by the same ID |
| `x.envelopes` | Values that change over time, by index |
| `x.description`, `x.comment`, `x.object_tags` | Texts about the object |
| `x.raw` | Chunks that aren't understood |

### Layers

```python
layer = x.layers[0]
layer.pnts                                # [[x, y, z], ...]
layer.pols                                # Point indexes of each polygon

for tag, polygons in layer.surf_tags.items():
    surf = x.surfs[x.tags[tag]]           # The surface of these polygons
```

- The points and the pivot have Y and Z swapped, to match Blender. The points are relative to the pivot. The order of the points in a polygon is reversed, so that the normals are correct.
- `bbox` and `vmaps` aren't changed, they have the axes of the file.
- UV maps are in `uvmaps_vmap[name]["PointMap"][point]`. Values that are different for each polygon are in `uvmaps_vmad[name]["FaceMap"][polygon][point]`.
- Weights, vertex colors, morphs and normals are in `wmaps`, `colmaps`, `morphs`, `vnorms` and `lnorms`. Vertex maps of any other type are in `vmaps`.
- Hidden layers are read too, they have the lowest bit of `layer.flags` set. These are the background layers in an LWLO file. Set `x.ch.load_hidden = False` before `read()` to skip them.

### Surfaces and textures

The basic values, such as `colr`, `diff`, `spec` and `tran`, are always there. All others are `None` if the file doesn't have them.

```python
surf = x.surfs["Default"]
surf.side, surf.angle, surf.clrh          # Surface options
surf.envelopes                            # {"COLR": 3}, an index into x.envelopes

for texture in surf.texture_blocks:       # Textures and shaders, in file order
    texture.channel, texture.type
    texture.wrap, texture.wrpw            # Image wrap, and number of repeats
    texture.fkey, texture.ikey            # The keys of a gradient
    texture.func, texture.func_data       # A procedural, and its parameters
```

`surf.textures` has the textures by channel, for example `surf.textures["COLR"]`. For `LWOB` files it only has the ones with an image, by clip ID.

### Nodes

`surf.nodes` is the node network, or `None` if the surface doesn't have one. It has every node, and the connections between them.

```python
y = lwoObject("tests/basic/src/LWO3/box/box1.lwo")
y.read()

nodes = y.surfs["Back"].nodes
nodes.root.disabled                       # If the network is switched off
nodes.material.name                       # The connected material, "Standard"
nodes.material.values["Color"]

for node in nodes.servers:
    node.name, node.tag.name              # Type and name of the node
    node.settings                         # Values, by block name
    node.image                            # Texture of an Image or NormalMap node
    node.textures                         # Texture layers, of a Color Layer node and others

for c in nodes.connections:               # The output of one node to the input of another
    c.inputnodename, c.inputoutputname, c.name, c.inputname
```

How much of this is also copied to the surface depends on the format:

- **LWO3:** the surface values come from the connected material. "Standard", "Principled BSDF" and "Dielectric" are supported, only the color is copied from any other material. Images and normal maps that are connected to the material are in `surf.textures`.
- **LWO2:** nothing is copied. `surf.textures` only has the texture layers, look for the images of nodes in `surf.nodes`.

### Images

The paths in a file are the ones from the computer that it was saved on. `resolve_clips()` uses the image at that path if there is one, a relative path can start at any of the folders that are searched. Otherwise it looks for files with the same name, in any case, in the folder of the object and the folders below it. `x.ch.search_paths` adds more folders, relative to the object. LightWave projects often have `Images` next to `Objects`, for these use `[".."]`.

```python
z = lwoObject("tests/basic/src/LWO2/box/box6.lwo")
z.ch.search_paths = ["../images"]
z.read()
z.resolve_clips()
z.clips[1]                                # The path in the file
z.ch.images[1]                            # The path on this computer

z.validate_lwo()                          # Sets the image of each texture
z.surfs["Side0"].textures["COLR"][0].image
```

If an image isn't found this raises `lwoNoImageFoundException`. Set `x.ch.cancel_search = True` to get `None` for the image instead.

### Everything else

The parser reads as much as it can, and leaves it to your code to use what it needs. Blocks that it doesn't understand are kept as raw data. The `dict` of an object has the basic values, and `details` has all of them. Surfaces, textures, nodes, clips and envelopes also have a `raw` list, with every block as it is in the file.

[`lwo_strut/lwoFields.py`](lwo_strut/lwoFields.py) lists the attribute that each block is kept in. The file formats are described in the [wiki](https://github.com/nangtani/lwo_strut/wiki).

## Writing objects

`write` makes an `LWO2` file, from a file of that version that was read or from nothing. This is a new object with one triangle:

```python
from lwo_strut.lwoBase import _obj_layer, _obj_surf, _surf_texture

new = lwoObject("triangle.lwo")
new.tags.append("Paint")

layer = _obj_layer()
layer.name = "Triangle"
layer.pnts = [[0, 0, 0], [1, 0, 0], [0, 0, 1]]
layer.pols = [[0, 1, 2]]
layer.surf_tags = {0: [0]}                # Tag 0, "Paint", for polygon 0
layer.uvmaps_vmap["UV"] = {"PointMap": {0: (0, 0), 1: (1, 0), 2: (0, 1)}}
new.layers.append(layer)

surf = _obj_surf()
surf.name = "Paint"                       # The same name as the tag
surf.colr = (1, 0.5, 0)
surf.angle = 0.5                          # Smooth up to this angle, in radians
new.surfs[surf.name] = surf

new.clips[1] = "Images/paint.png"
image = _surf_texture()                   # An image on the color
image.clipid = 1
image.uvname = "UV"
surf.texture_blocks.append(image)

new.write()                               # Or write("other.lwo")
```

- The values are the ones described above, with Y and Z swapped. `layer.pol_types` sets the type of the polygons: `[("SUBD", 0, 1)]` makes the first one a Catmull-Clark polygon, `PTCH` is for subpatches. They are `FACE` without it.
- A changed value is written, also in an object that was read. The `raw` lists are only used for what isn't understood. Set `surf.angle` and `surf.texture_blocks`, because `surf.smooth` and `surf.textures` are made from these. An attribute that is `None` isn't written.
- Nodes that were read are written as they were, changes to them are ignored. A new network can have `Image` and `NormalMap` nodes, that is the only way to give a surface a normal map. There is an example below.
- `write` raises an error for a polygon with a point or a tag that doesn't exist. No file is made then.
- Hidden layers are lost if `load_hidden` was `False` for reading.
- The order of the chunks can be different from the file that was read. If a file has an `RGB` and an `RGBA` map with the same name they become one map.

This adds a normal map to the surface of the triangle:

```python
from lwo_strut.lwoBase import _obj_node, _obj_nodeName, _obj_nodeserver

new.clips[2] = "Images/normals.png"
node = _obj_nodeserver()
node.name = "NormalMap"                 # The type, node.tag can give it a name
node.image = _surf_texture()
node.image.clipid = 2
node.image.uvname = "UV"
link = _obj_nodeName()                  # From the node to the surface
link.inputnodename, link.inputoutputname = "NormalMap", "Normal"
link.name, link.inputname = "Surface", "Normal"
surf.nodes = _obj_node()
surf.nodes.servers = [node]
surf.nodes.connections = [link]
```

## Scenes

A scene file (`.lws`) places objects, lights, cameras and bones, and says how they move. It only has the paths of the objects, read those with `lwoObject`.

```python
from lwo_strut.lwsScene import lwsScene

s = lwsScene("tests/basic/scenes/box.lws")
s.read()

for item in s.items:                      # Everything, in file order
    item.kind, item.name                  # object, null, bone, light or camera
    item.parent                           # The ID of another item, or None
    item.pivot, item.pivot_rotation

box = s.objects[1]                        # Objects and nulls, also s.lights and so on
box.path, box.layer                       # As it is in the file, the first layer is 1
s.find(box.parent).name                   # "Ship"

for channel, envelope in box.channels.items():
    envelope.pre, envelope.post           # What happens before and after the keys
    envelope.keys                         # [(seconds, value, shape, parameters), ...]
    envelope.evaluate(0.5)                # The value at any time, in seconds

position, rotation, scale = s.motion(s.objects[0], s.current_frame / s.fps)
```

- Scenes from before LightWave 6 (`LWSC` version 1), and from LightWave 6 and later (versions 3, 5 and 8) are read into the same attributes.
- The channels are the position (0 to 2), the rotation as heading, pitch and bank (3 to 5), and the scale (6 to 8). Cameras can be without a scale.
- The axes are the ones of the file. Unlike the points of an object, Y and Z aren't swapped.
- Angles are in radians and times in seconds, whatever the version. Colors are from 0 to 1.
- Lights have a `type`, `color`, `intensity`, `falloff`, `range`, `cone_angle` and `edge_angle`. Cameras have a `zoom_factor`, `aperture_height`, `frame_size` and `pixel_aspect`. They are `None` if the file doesn't have them.
- The `falloff` of a light is 0 for off, 1 for linear, 2 for inverse distance and 3 for inverse distance squared. Scenes of version 8 only have off and on, which is read as 3.
- `evaluate` and `motion` follow the curve between the keys. `s.motion` also uses the expressions, `item.motion` only the keys. They don't use plugins, targets or IK.
- `s.expressions` has the text of the expressions, and `s.sliders` the envelopes of the sliders (master channels) that they use. `s.get_expression(envelope)` returns one as a tree, see `lwsExpression.py`.
- If one of these values changes over time it's the one of the first key. The keys are in `item.envelopes`, by the keyword in the file.
- `s.fps`, `s.first_frame`, `s.last_frame` and `s.current_frame` are the timing of the scene.

Everything else is kept as text, by keyword. `s` has the same attributes for what belongs to the whole scene.

```python
box.settings["ShadowOptions"]             # ["7"], one for each line with this keyword
box.numbers("ShadowOptions")              # [7.0]
box.plugins                               # The type, name and lines of each plugin
s.numbers("BackdropColor")
```

### Writing a scene

`write` makes a scene file, of a scene that was read or of a new one. That is version 5, the one of LightWave 9 to 2015. Scenes from before LightWave 6 can't be written.

```python
import math

from lwo_strut.lwsScene import CAMERA, OBJECT, _scene_camera, _scene_object, item_id

s = lwsScene("new.lws")
s.first_frame, s.last_frame, s.current_frame = 0, 60, 0

ship = _scene_object(item_id(OBJECT, 0), "Ship")  # Without a path it is a null
box = _scene_object(item_id(OBJECT, 1), "Box", "objects/box.lwo", 1)
box.parent = ship.id
box.place((0, 1, 5), (math.pi / 2, 0, 0))   # Position and rotation, or fill in channels

camera = _scene_camera(item_id(CAMERA, 0))
camera.name, camera.zoom_factor = "Camera", 3.2
camera.settings["MotionBlur"] = ["0"]       # Any other setting, as in the file
s.items = [ship, box, camera]
s.write()
```

- If an attribute has another value than the settings it is used, everything else is written from `settings`, `envelopes`, `blocks` and `plugins`. The exceptions are `expressions`, `sliders` and `slider_ranges`, changes to those aren't written.
- Settings that LightWave has a default for can be left out.

## Development

    pip install -r requirements.txt -r requirements-lint.txt

    pytest         # Run the tests, these include the examples above
    make lint      # Check the code with pyflakes, ruff and mypy
    make format    # Format the code with black

The settings are in `pyproject.toml`. GitHub runs the tests and the checks on every push.

## License

GPL, see [LICENSE](LICENSE).
