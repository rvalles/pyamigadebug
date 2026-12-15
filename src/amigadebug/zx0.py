#ZX0 streams, the format's version 2, for zx0unpack.o: packed by salvador where its shared library is to be had. Nothing here packs ZX0 itself, and without the library no transfer uses it.
#The library is the file $AMIGADEBUG_SALVADOR names. salvador ships as a command: the library is its expand.c, matchfinder.c and shrink.c and its libdivsufsort's four files, compiled as one shared object.
import ctypes, os, threading
#salvador's flag for the format's version 2, the one zx0unpack.o's decoder takes.
INVERTED = 1
def _library():
    path = os.environ.get("AMIGADEBUG_SALVADOR")
    if not path:
        return None
    try:
        library = ctypes.CDLL(path)
    except OSError as error:
        raise OSError(f"$AMIGADEBUG_SALVADOR names {path}, which will not load as a library: {error}") from None
    library.salvador_get_max_compressed_size.restype = ctypes.c_size_t
    library.salvador_get_max_compressed_size.argtypes = [ctypes.c_size_t]
    library.salvador_compress.restype = ctypes.c_size_t
    library.salvador_compress.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_uint, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p]
    return library
LIBRARY = _library()
#One call at a time: a chunk packed ahead on its own thread and one packed in the caller's must not meet inside the library.
LOCK = threading.Lock()
def pack(data):
    #data as one stream, its matches reaching back as far as the format lets them, which is past any 32 KB chunk's start.
    room = LIBRARY.salvador_get_max_compressed_size(len(data))
    out = ctypes.create_string_buffer(room)
    with LOCK:
        size = LIBRARY.salvador_compress(data, out, len(data), room, INVERTED, 0, 0, None, None)
    if size > room:
        raise RuntimeError(f"salvador answered {size} for {len(data)} bytes")
    return out.raw[:size]
