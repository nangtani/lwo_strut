[![Travis Build Status](https://travis-ci.org/douglaskastle/lwo_strut.svg?branch=master)](https://travis-ci.org/douglaskastle/lwo_strut)
[![Github Build Status](https://github.com/douglaskastle/lwo_strut/workflows/lwo_struct/badge.svg)](https://github.com/douglaskastle/lwo_strut/actions)
[![CircleCI](https://circleci.com/gh/douglaskastle/lwo_strut.svg?style=svg)](https://circleci.com/gh/douglaskastle/lwo_strut)

# lwo_strut

This is a python only parser of the Lightwave format LWO.  This code was originally lifted from the blender project, however this is only the part that reads the lwo file and loads it into a python object.  

The subsequent conversion into a blender format has been excised so there is no requirement on the bpy module. 

This code can be run on a standard python install, and needs Python 3.10 or later. It is tested from 3.10 to 3.13. Please refer to the CI session to see it in operation.

The LWOB, LWLO, LWO2 and LWO3 formats are read. For LWO3 the surface values and textures come from the material node that is connected to the surface. "Standard", "Principled BSDF" and "Dielectric" are supported, for any other material only the color is copied to the surface. Every value that was read, of every node, is in `surf.nodes`. Images and normal maps that are connected to the material are in `surf.textures`.

    from lwo_strut.lwoObject import lwoObject
    
    infile = "tests/basic/src/LWO2/box/box0.lwo"
    x = lwoObject(infile)
    x.read()
    
    x.pprint()
    
    {'layers': [{'name': 'Layer 1',
                 'index': 0,
                 'parent_index': -1,
                 'pivot': [0.0, 0.0, 0.0],
                 'pols': [[3, 2, 1, 0],
                          [1, 5, 4, 0],
                          [2, 6, 5, 1],
                          [7, 6, 2, 3],
                          [4, 7, 3, 0],
                          [5, 6, 7, 4]],
                 'bones': [],
                 'bone_names': {},
                 'bone_rolls': {},
                 'pnts': [[-0.5, -0.5, -0.5],
                          [0.5, -0.5, -0.5],
                          [0.5, 0.5, -0.5],
                          [-0.5, 0.5, -0.5],
                          [-0.5, -0.5, 0.5],
                          [0.5, -0.5, 0.5],
                          [0.5, 0.5, 0.5],
                          [-0.5, 0.5, 0.5]],
                 'vnorms': {},
                 'lnorms': {},
                 'wmaps': {},
                 'colmaps': {},
                 'uvmaps_vmad': {},
                 'uvmaps_vmap': {},
                 'morphs': {},
                 'edge_weights': {},
                 'surf_tags': {1: [0, 1, 2, 3, 4, 5]},
                 'has_subds': False,
                 'bbox': [(-0.5, -0.5, -0.5), (0.5, 0.5, 0.5)]}],
     'surfs': {'Default': {'name': 'Default',
                           'source_name': '',
                           'colr': (0.7843137383460999,
                                    0.7843137383460999,
                                    0.7843137383460999),
                           'diff': 1.0,
                           'lumi': 0.0,
                           'spec': 0.0,
                           'refl': 0.0,
                           'rblr': 0.0,
                           'tran': 0.0,
                           'rind': 1.0,
                           'tblr': 0.0,
                           'trnl': 0.0,
                           'glos': 0.4,
                           'shrp': 0.0,
                           'bump': 1.0,
                           'strs': 0.0,
                           'smooth': False,
                           'textures': {}}},
     'tags': ['DkBlu', 'Default'],
     'clips': {},
     'images': []}

## Reading everything

The parser reads all that is in a file, and leaves it to the importer to use what it needs.
Values are `None` when the file doesn't have them.

    surf = x.surfs["Default"]
    surf.side, surf.angle, surf.clrh      # Surface options
    surf.nodes                            # The node network
    surf.nodes.servers[0].image           # The texture of an Image node, None for other nodes
    surf.envelopes                        # {"COLR": 3}, an index into x.envelopes

    for texture in surf.texture_blocks:   # Textures and shaders, in file order
        texture.channel, texture.type
        texture.wrap, texture.wrpw        # Image wrap, and number of repeats
        texture.fkey, texture.ikey        # The keys of a gradient
        texture.func, texture.func_data   # A procedural, and its parameters

    x.clip_info[1].brit                   # Changes made to an image
    x.layers[0].pol_tags["PART"]          # Tags other than surfaces
    x.layers[0].vmaps                     # Vertex maps of any other type

The `dict` of an object has the basic values, and `details` has all of them.
Surfaces, textures, nodes, clips and envelopes also have a `raw` list, with every block as it is in the file.
Chunks that aren't understood are in the `raw` list of the object.
The attribute that each block is kept in is listed in `lwo_strut/lwoFields.py`.

To check the code with pyflakes, ruff and mypy, the settings are in `pyproject.toml`:

    pip install -r requirements.txt -r requirements-lint.txt
    make lint

To run pytest:

    export PYTHONPATH=`pwd`
    pytest
    
    
    ============================= test session starts ==============================
    platform linux -- Python 3.12.3, pytest-7.1.3, pluggy-1.4.0
    collected 74 items

    tests/basic/test_load_lwo.py .....                                       [  6%]
    tests/basic/test_lwo3_twins.py ...................                       [ 32%]
    tests/basic/test_lwo_chunks.py ............                              [ 48%]
    tests/basic/test_lwo_everything.py ...................................   [ 95%]
    tests/basic/test_resolve_clips.py ..                                     [ 98%]
    tests/lwo_interceptor/test_load_lwo_interceptor.py .                     [100%]

    ============================== 74 passed in 2.70s ==============================
