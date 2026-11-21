import struct
#amigagfxmangle's iff.py, on open binary files rather than paths so a FORM can be read from bytes and written into one.
class iffreader(object):
    def __init__(self, fd):
        self.fd = fd
        if fd.read(4) != b"FORM":
            raise ValueError("not an IFF file: it does not start with FORM.")
        self.fsize = struct.unpack(">i", fd.read(4))[0]
        self.form = fd.read(4).decode("latin-1")
        return
    def getchunk(self):
        f = self.fd
        while True:
            ctype = f.read(4).decode("latin-1")
            if not ctype:
                break
            csize = struct.unpack(">i", f.read(4))[0]
            cdata = f.read(csize)
            if csize % 2:
                f.read(1)
            yield [ctype, csize, cdata]
class iffwriter(object):
    def __init__(self, fd, form):
        if len(form) != 4:
            raise ValueError(f"a FORM type is four characters, and {form!r} is not.")
        self.fd = fd
        self.start = fd.tell()
        fd.write(b"FORM" + struct.pack(">i", 4) + form.encode("latin-1"))
        return
    def writechunk(self, ctype, cdata):
        f = self.fd
        f.write(ctype.encode("latin-1"))
        f.write(struct.pack(">i", len(cdata)))
        f.write(cdata)
        if len(cdata) % 2:
            f.write(b"\0")
    def close(self):
        f = self.fd
        end = f.tell()
        f.seek(self.start + 4)
        f.write(struct.pack(">i", end - self.start - 8))
        f.seek(end)
