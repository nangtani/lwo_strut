import copy
import struct

from .LWO2 import LWO2
from .lwoBase import (
    _obj_node,
    _obj_nodeName,
    _obj_nodeRoot,
    _obj_nodeserver,
    _obj_nodeTag,
    _obj_surf,
    _surf_position,
    _surf_texture,
)
from .lwoChunk import ANON, LWO3Block, read_string


class _obj_surf3(_obj_surf):
    __slots__ = _obj_surf.__slots__ + (
        "material",
        "roughness",
        "metallic",
        "lumi_colr",
        "nodes",
    )

    def __init__(self):
        super().__init__()
        self.angle = 0.0  # Surface Smoothing angle
        self.side = 0
        self.material = None  # Type of the material node, "Standard" etc.
        # Values that only the physically based materials have, otherwise None
        self.roughness = None
        self.metallic = None
        self.lumi_colr = None  # Luminous Color
        self.nodes = None


class LWO3(LWO2):
    """
    Read version 3 file, LW 2018+.

    The geometry chunks are the same as in LWO2. The surfaces and clips are
    not, their values are held in a tree of nested blocks.
    """

    # For each type of material node, its attributes: the surface value that
    # each one sets, and the channel that its textures belong to. Attributes
    # that LWO2 doesn't have use their own name as the channel. Everything
    # else that was read stays in the values of the node.
    MATERIALS = {
        "Standard": {
            "Color": ("colr", "COLR"),
            "Luminosity": ("lumi", "LUMI"),
            "Diffuse": ("diff", "DIFF"),
            "Specular": ("spec", "SPEC"),
            "Glossiness": ("glos", "GLOS"),
            "Reflection": ("refl", "REFL"),
            "Reflection Blur": ("rblr", "RBLR"),
            "Transparency": ("tran", "TRAN"),
            "Refraction Index": ("rind", "RIND"),
            "Refraction Blur": ("tblr", "TBLR"),
            "Translucency": ("trnl", "TRNL"),
            "Diffuse Sharpness": ("shrp", "SHRP"),
            "Bump": (None, "BUMP"),
            "Bump Height": ("bump", None),
            "Normal": (None, "NORM"),
        },
        "Principled BSDF": {
            "Color": ("colr", "COLR"),
            "Roughness": ("roughness", "Roughness"),
            "Metallic": ("metallic", "Metallic"),
            "Specular": ("spec", "SPEC"),
            "Luminous": ("lumi", "LUMI"),
            "Luminous Color": ("lumi_colr", "Luminous Color"),
            "Transparency": ("tran", "TRAN"),
            "Refraction Index": ("rind", "RIND"),
            "Translucency": ("trnl", "TRNL"),
            "Bump": (None, "BUMP"),
            "Bump Height": ("bump", None),
            "Normal": (None, "NORM"),
        },
        "Dielectric": {
            "Color": ("colr", "COLR"),
            "Roughness": ("roughness", "Roughness"),
            "Refraction Index": ("rind", "RIND"),
            "Bump": (None, "BUMP"),
            "Bump Height": ("bump", None),
            "Normal": (None, "NORM"),
        },
    }
    # The names above could have a different meaning in any other material.
    OTHER = {"Color": ("colr", "COLR"), "Normal": (None, "NORM")}
    COLORS = ("colr", "lumi_colr")

    # The clips inside image nodes have no ID, they are given one from here.
    FIRST_NODE_CLIP = 0x1000000

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.file_types = [b"LWO3"]

    def read_clip_path(self, form):
        """Return the path of the image in a clip, or None."""
        for b in form:
            if b.name in (b"STIL", b"UDIM"):
                return b.value.string
            elif b"ISEQ" == b.name:
                # Use the first image of the sequence.
                data = b.value.data
                digits, _, _, _, start = struct.unpack(">BBhHh", data[:8])
                prefix, offset = read_string(data, 10)
                suffix = read_string(data, offset)[0]
                return f"{prefix}{start:0{digits}d}{suffix}"
        names = [b.name for b in form]
        self.error(f"Unsupported Clip: {names}")
        return None

    def read_clip(self, form):
        """Read texture clip path"""
        (c_id,) = form.value.unpack(">I")
        path = self.read_clip_path(form)
        if path is not None:
            self.clips[c_id] = path

    def read_node_clip(self, form):
        """Read the clip inside an image node, and return its ID."""
        path = self.read_clip_path(form)
        if path is None:
            return None
        for c_id in self.clips:
            if path == self.clips[c_id]:
                return c_id
        c_id = max([self.FIRST_NODE_CLIP - 1, *self.clips]) + 1
        self.clips[c_id] = path
        return c_id

    def read_position(self, form):
        """Read the placement of a texture."""
        p = _surf_position()
        for b in form:
            if b"CNTR" == b.name:
                p.cntr = b.value.unpack(">fffh")
            elif b"SIZE" == b.name:
                p.size = b.value.unpack(">fffh")
            elif b"ROTA" == b.name:
                p.rota = b.value.unpack(">fffh")
            elif b"FALL" == b.name:
                p.fall = b.value.unpack(">hfffh")
            elif b"OREF" == b.name:
                p.oref = b.string
            elif b"CSYS" == b.name:
                (p.csys,) = b.unpack(">h")
        return p

    def read_texture(self, form, name):
        """Read one texture layer, the BLOK of a surface attribute."""
        texture = _surf_texture()
        texture.channel = name
        for b in form:
            if b.name in (b"IMAP", b"PROC", b"GRAD", b"SHDR"):
                texture.type = b.name.decode("ascii")
                for h in b:
                    if b"OPAC" == h.name:
                        texture.opactype, texture.opac = h.value.unpack(">Hf")
                    elif b"ENAB" == h.name:
                        (texture.enab,) = h.unpack(">H")
                    elif b"NEGA" == h.name:
                        (texture.nega,) = h.unpack(">H")
            elif b"TMAP" == b.name:
                texture.position = self.read_position(b)
            elif b"IMAG" == b.name:
                (texture.clipid,) = b.unpack(">H")
            elif b"PROJ" == b.name:
                (texture.projection,) = b.unpack(">H")
            elif b"AXIS" == b.name:
                (texture.axis,) = b.unpack(">H")
            elif b"VMAP" == b.name:
                texture.uvname = b.string
            elif b"FUNC" == b.name:  # This is the procedural
                texture.func = b.value.string
            else:
                self.debug(f"Unimplemented Texture Block: {b.name}")
        return texture

    def read_attribute(self, form, node):
        """Read one named attribute, its value and its texture layers."""
        name = form.find(b"NAME").string
        valu = form.find(b"VALU")
        if valu is None:
            return

        for b in valu:
            if b"VALU" == b.name:
                # A count, followed by that many doubles.
                (count,) = b.value.unpack(">I")
                node.values[name] = struct.unpack(
                    f">{count}d", b.value.data[4 : 4 + 8 * count]
                )
            elif ANON == b.name:
                # The type, which for these types has the value after it.
                kind, offset = read_string(b.data)
                fmt = {"int": ">I", "double": ">d"}.get(kind)
                if fmt and len(b.data) >= offset + struct.calcsize(fmt):
                    node.values[name] = struct.unpack_from(fmt, b.data, offset)
            elif b"TXTR" == b.name:
                node.textures[name] = [
                    self.read_texture(blok, name)
                    for blok in b
                    if b"BLOK" == blok.name
                ]

    def read_attributes(self, form, node):
        """Find the attributes, wherever they are nested in the node data."""
        for b in form:
            if b"ENTR" == b.name:
                self.read_attribute(b, node)
            elif b.is_form:
                self.read_attributes(b, node)

    def read_image_value(self, form):
        """Return the floats of an image node setting, and its envelope."""
        data = form.find(b"VPRM").find(b"VPVL").value.data
        return struct.unpack(f">{len(data) // 4}fh", data)

    def read_image(self, form, node):
        """
        Read the data of an image node, as a texture.

        The clip is held in the node, it doesn't refer to a top level clip.
        """
        texture = _surf_texture()
        p = texture.position
        for b in form:
            if b"IIMG" == b.name:
                clip = b.find(b"CLIP")
                if clip is not None:
                    texture.clipid = self.read_node_clip(clip)
                    node.image = texture
            elif b"IOPC" == b.name:
                texture.opac = self.read_image_value(b)[0]
            elif b"IINV" == b.name:
                (texture.nega,) = b.unpack(">I")
            elif b"IMAP" == b.name:
                (texture.projection,) = b.unpack(">I")
            elif b"IAXS" == b.name:
                (texture.axis,) = b.unpack(">I")
            elif b"ISCL" == b.name:
                p.size = self.read_image_value(b)
            elif b"IPOS" == b.name:
                p.cntr = self.read_image_value(b)
            elif b"IROT" == b.name:
                p.rota = self.read_image_value(b)
            elif b"IFAL" == b.name:
                p.fall = (0,) + self.read_image_value(b)
            elif b"IREF" == b.name:
                p.oref = b.string
            elif b"IWRL" == b.name:
                (p.csys,) = b.unpack(">I")
            elif b"IUVI" == b.name:
                texture.uvname = b.string

    def read_node_tags(self, form, node):
        t = _obj_nodeTag()
        for b in form:
            if b"NRNM" == b.name:  # RealName
                t.realname = b.string
            elif b"NNME" == b.name:  # Name
                t.name = b.string
            elif b"NCRD" == b.name:  # Coordinates
                t.coords = b.unpack(">ii")
            elif b"NMOD" == b.name:  # Mode
                (t.mode,) = b.unpack(">I")
            elif b"NDTA" == b.name:  # Data
                if node.name in ("Image", "NormalMap"):
                    self.read_image(b, node)
                else:
                    self.read_attributes(b, node)
            elif b"NPRW" == b.name:  # Preview
                t.preview = b.string
            elif b"NCOM" == b.name:  # Comment
                t.comment = b.string
            elif b"NPLA" == b.name:  # Placement
                (t.placement,) = b.unpack(">I")
        node.tag = t

    def read_node_root(self, form):
        t = _obj_nodeRoot()
        for b in form:
            if b"NLOC" == b.name:  # Location
                t.loc = b.unpack(">II")
            elif b"NZOM" == b.name:  # Zoom
                (t.zoom,) = b.unpack(">f")
            elif b"NSTA" == b.name:  # Disabled
                t.disabled = bool(b.unpack(">H")[0])
        return t

    def read_node_servers(self, form):
        """Read the nodes, each one is a server name followed by its tags."""
        servers = []
        for b in form:
            if b"NSRV" == b.name:
                node = _obj_nodeserver()
                node.name = b.string
                servers.append(node)
            elif b"NTAG" == b.name and servers:
                self.read_node_tags(b, servers[-1])
        return servers

    def read_node_connections(self, form):
        """Read the links between nodes, each one starts with an INME."""
        connections = []
        for b in form:
            if b"INME" == b.name:  # NodeName
                connections.append(_obj_nodeName())
                connections[-1].name = b.string
            elif not connections:
                continue
            elif b"IINM" == b.name:  # InputName
                connections[-1].inputname = b.string
            elif b"IINN" == b.name:  # InputNodeName
                connections[-1].inputnodename = b.string
            elif b"IONM" == b.name:  # InputOutputName
                connections[-1].inputoutputname = b.string
        return connections

    def read_nodes(self, form):
        n = _obj_node()
        for b in form:
            if b"NVER" == b.name:
                (n.version,) = b.unpack(">I")
            elif b"NROT" == b.name:
                n.root = self.read_node_root(b)
            elif b"NNDS" == b.name:
                n.servers = self.read_node_servers(b)
            elif b"NCON" == b.name:
                n.connections = self.read_node_connections(b)
            else:
                self.debug(f"Unimplemented Node Block: {b.name}")
        return n

    def add_image(self, surf, connection, channel):
        """Add the image at the other end of a connection as a texture."""
        source = surf.nodes.find(connection.inputnodename)
        if source is None or source.image is None or source.image.clipid is None:
            name = source.name if source else connection.inputnodename
            self.debug(f"Surface {surf.name}: {channel} from {name} is not read")
            return
        # One image can be connected to more than one input.
        texture = copy.copy(source.image)
        texture.channel = channel
        texture.output = connection.inputoutputname
        surf.textures.setdefault(channel, []).append(texture)

    def apply_material(self, surf):
        """Copy the values of the surface's material node to the surface."""
        node = surf.nodes.material
        if node is None:
            self.warning(f"Surface {surf.name}: no material node found")
            return

        surf.material = node.name
        attributes = self.MATERIALS.get(node.name)
        if attributes is None:
            attributes = self.OTHER
            self.warning(
                f"Surface {surf.name}: only the color of a "
                f'"{node.name}" material is read'
            )

        for name, (key, channel) in attributes.items():
            if key and name in node.values:
                value = node.values[name]
                setattr(surf, key, value if key in self.COLORS else value[0])
            if channel and node.textures.get(name):
                surf.textures[channel] = node.textures[name]
                for texture in surf.textures[channel]:
                    texture.channel = channel

        for c in surf.nodes.connections:
            if node.tag.name == c.name:
                channel = attributes.get(c.inputname, (None, None))[1]
            elif "Surface" == c.name:
                channel = {"Normal": "NORM", "Bump": "BUMP"}.get(c.inputname)
            else:
                continue
            if channel:
                self.add_image(surf, c, channel)

    def read_surf(self, form):
        """Read the object's surface data."""
        if len(self.surfs) == 0:
            self.info("Reading Object Surfaces")

        surf = _obj_surf3()
        for b in form:
            if ANON == b.name:
                # This also holds the source name, which isn't used...yet.
                surf.name = b.string or surf.name
            elif b"NODS" == b.name:
                surf.nodes = self.read_nodes(b)
            elif b"SMAN" == b.name:
                (surf.angle,) = b.unpack(">f")
                surf.smooth = surf.angle > 0.0
            elif b"SIDE" == b.name:
                (surf.side,) = b.unpack(">H")
            else:
                self.debug(f"Unimplemented Surface Block: {b.name}")

        if surf.nodes is not None:
            self.apply_material(surf)
        self.surfs[surf.name] = surf

    def mapping_tags(self):
        if b"FORM" == self.chunkname:
            form = LWO3Block(self.bytes[:4], self.bytes[4:], True)
            if b"SURF" == form.name:
                self.read_surf(form)
            elif b"CLIP" == form.name:
                self.read_clip(form)
            elif b"ENVL" == form.name:
                self.debug(f"Unimplemented FORM: {form.name}")
            else:
                self.error(f"Unsupported FORM: {form.name}")
        elif b"OTAG" == self.chunkname:
            tag = read_string(self.bytes, 4)[0]
            self.debug(f"Unimplemented Chunk: {self.chunkname} {tag}")
        else:
            super().mapping_tags()
