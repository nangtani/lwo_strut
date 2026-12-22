"""Readers for the IFF style chunks that LWO files are built from."""
import struct

# LWO3 blocks that hold only data, such as a name, have a blank ID.
ANON = b"    "


def read_file_chunks(f, error=None):
    """
    Yield (name, data) for each top level chunk, from the current position.

    If the file ends inside a chunk, error is called with a message, and what
    there is of that chunk is still returned.

    This replaces the chunk module, which was removed in Python 3.13.
    """
    while True:
        header = f.read(8)
        if len(header) < 8:
            return
        name, length = struct.unpack(">4sL", header)
        data = f.read(length)
        if len(data) < length and error is not None:
            error(f"File is cut short: {name} has {len(data)} of {length} bytes")
        if length % 2 == 1:  # Chunks are padded to an even length.
            f.read(1)
        yield name, data


def read_string(data, offset=0):
    """Return a zero-padded string, and the offset of what follows it."""
    end = data.find(b"\0", offset)
    if end < 0:
        end = len(data)
    name = data[offset:end].decode("utf-8", "ignore")
    length = end + 1 - offset
    if length % 2 == 1:  # Test for oddness.
        length += 1
    return name, offset + length


class LWO3Block:
    """
    A block nested inside an LWO3 chunk.

    LWO3 uses 4 byte lengths at every level, and a FORM block holds more
    blocks. The name of a FORM is its type, for example BLOK or ENTR.
    """

    __slots__ = ("name", "data", "is_form")

    def __init__(self, name, data, is_form=False):
        self.name = name
        self.data = data
        self.is_form = is_form

    def __iter__(self):
        """Yield the blocks directly inside this one."""
        offset = 0
        while offset + 8 <= len(self.data):
            name, length = struct.unpack(">4sL", self.data[offset : offset + 8])
            offset += 8
            data = self.data[offset : offset + length]
            if b"FORM" == name:
                yield LWO3Block(data[:4], data[4:], True)
            else:
                yield LWO3Block(name, data)
            offset += length + length % 2

    def find(self, name):
        """Return the first block with this name, or None."""
        for b in self:
            if name == b.name:
                return b
        return None

    def unpack(self, fmt):
        return struct.unpack(fmt, self.data[: struct.calcsize(fmt)])

    @property
    def string(self):
        return read_string(self.data)[0]

    @property
    def value(self):
        """The unnamed block that holds the data of a FORM."""
        return self.find(ANON)
