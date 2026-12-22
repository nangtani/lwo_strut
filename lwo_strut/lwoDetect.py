import logging
import struct
from .LWO1 import LWO1
from .LWO2 import LWO2
from .LWO3 import LWO3
from .lwoExceptions import lwoUnsupportedFileException


class LWODetect:
    def __new__(cls, filename, loglevel=logging.INFO):
        with open(filename, "rb") as f:
            header = f.read(12)
        try:
            _, _, chunk_name = struct.unpack(">4sL4s", header)
        except struct.error as e:
            raise Exception(f"Error parsing file header! Filename {filename}") from e

        if chunk_name == b"LWO2":
            lwo = LWO2(filename, loglevel)
        elif chunk_name == b"LWO3":
            lwo = LWO3(filename, loglevel)
        elif chunk_name in (b"LWOB", b"LWLO"):
            # LWOB and LWLO are the old format, LWLO is a layered object.
            lwo = LWO1(filename, loglevel)
        else:
            msg = f"Invalid LWO File Type: {filename}"
            raise lwoUnsupportedFileException(msg)

        return lwo
