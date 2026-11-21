class Checksum(object):
    def __init__(self):
        self.selftest()
    #An Arithmetic Checksum for Serial Transmissions (J.Fletcher)
    #ISSN (Print): 0096-2244
    #DOI: 10.1109/TCOM.1982.1095369
    #SO-VID: 15c92cc0-836a-4c9e-8d00-36c799a00d07
    #https://datatracker.ietf.org/doc/html/rfc1146
    def fletcher16(self, data):
        a = b = 0
        for d in data:
            a = (a+d) % 0xff
            b = (b+a)
        b %= 0xff
        return (b<<8)|a
    #The textbook form, both sums reduced at every byte, which fletcher16 must match
    def fletcher16_slow(self, data):
        a = b = 0
        for d in data:
            a = (a+d) % 0xff
            b = (b+a) % 0xff
        return (b<<8)|a
    #Fletcher-8, which no standard defines: whole bytes summed mod 15 into a, a into b, both from 0, b<<4|a
    #matches https://github.com/gchq/CyberChef/blob/master/src/core/operations/Fletcher8Checksum.mjs
    #matches https://www.convertcase.com/hashing/fletcher-checksum
    def fletcher8(self, data):
        a = b = 0
        for d in data:
            a = (a+d) % 0xf
            b = (b+a)
        b %= 0xf
        return (b<<4)+a
    #https://datatracker.ietf.org/doc/html/rfc1146
    #matches https://github.com/gchq/CyberChef/blob/master/src/core/operations/Fletcher32Checksum.mjs
    #little endian
    def fletcher32le(self, data):
        a = b = 0
        for i in range(0, len(data), 2):
            a = (a+(data[i])+(data[i+1]<<8 if len(data)>i+1 else 0)) % 0xffff
            b = (b+a)
        b %= 0xffff
        return (b<<16)|a
    #byte by byte version
    #matches https://www.convertcase.com/hashing/fletcher-checksum
    def fletcher32b(self, data):
        a = b = 0
        for d in data:
            a = (a+d) % 0xffff
            b = (b+a)
        b %= 0xffff
        return (b<<16)|a
    #Adler-8, which no standard defines: Adler-32's two sums mod 13, the largest prime below 16, b<<4|a
    #matches https://www.convertcase.com/hashing/adler-checksum
    def adler8(self, data):
        a = 1
        b = 0
        for d in data:
            a = (a+d) % 13
            b = (b+a)
        b %= 13
        return (b<<4)+a
    #Adler-16, which no standard defines: Adler-32's two sums mod 251, the largest prime below 256, b<<8|a
    #matches https://www.convertcase.com/hashing/adler-checksum
    #AIUI adler16 is stronger than fletcher16
    def adler16(self, data):
        a = 1
        b = 0
        for d in data:
            a = (a+d) % 251
            b = (b+a)
        b %= 251
        return (b<<8)+a
    #Adler-32 (RFC 1950)
    #matches https://github.com/gchq/CyberChef/blob/master/src/core/operations/Adler32Checksum.mjs
    #matches https://www.convertcase.com/hashing/adler-checksum
    def adler32(self, data):
        a = 1
        b = 0
        for d in data:
            a = (a+d) % 65521
            b = (b+a)
        b %= 65521
        return (b<<16)|a
    #Fletcher-64W, ours (asm/include/fletcher64w.i): big-endian longwords each XORed with 0x9e3779b9, both sums folded mod 2**32-1 as addx folds them, a 1-3 byte tail padded with zeros
    def fletcher64w(self, data):
        mask = 0xffffffff
        a = b = 0
        padded = bytes(data) + bytes(-len(data) % 4)
        for i in range(0, len(padded), 4):
            a += int.from_bytes(padded[i:i+4], "big") ^ 0x9e3779b9
            a = (a & mask) + (a >> 32)
            b += a
            b = (b & mask) + (b >> 32)
        return (a, b)
    def test(self, function, data, expected):
        if (result := function(data)) != expected:
            raise AssertionError(f'Checksum Result {hex(result)} does not match expected {hex(expected)}')
        return
    def selftest(self):
        self.test(self.fletcher16, b"abcde", 0xc8f0) #https://en.wikipedia.org/wiki/Fletcher%27s_checksum#Test_vectors
        self.test(self.fletcher16, b"abcdef", 0x2057) #https://en.wikipedia.org/wiki/Fletcher%27s_checksum#Test_vectors
        self.test(self.fletcher16, b"abcdefgh", 0x0627) #https://en.wikipedia.org/wiki/Fletcher%27s_checksum#Test_vectors
        self.test(self.fletcher16, b"123456789", 0x1ede) #CyberChef+convertcase
        self.test(self.fletcher16_slow, b"abcde", 0xc8f0) #https://en.wikipedia.org/wiki/Fletcher%27s_checksum#Test_vectors
        self.test(self.fletcher16_slow, b"123456789", 0x1ede) #CyberChef+convertcase
        self.test(self.fletcher8, b"123456789", 0x0c) #convertcase
        self.test(self.fletcher8, b"abcdefgh", 0x69) #convertcase
        self.test(self.fletcher32le, b"abcde", 0xf04fc729) #https://en.wikipedia.org/wiki/Fletcher%27s_checksum#Test_vectors
        self.test(self.fletcher32le, b"abcdef", 0x56502d2a) #https://en.wikipedia.org/wiki/Fletcher%27s_checksum#Test_vectors
        self.test(self.fletcher32le, b"abcdefgh", 0xebe19591) #https://en.wikipedia.org/wiki/Fletcher%27s_checksum#Test_vectors
        self.test(self.fletcher32le, b"1234567890", 0x0f0a050a) #CyberChef
        self.test(self.fletcher32le, b"123456789", 0xdf09d509) #CyberChef
        self.test(self.fletcher32b, b"123456789", 0x091501dd) #convertcase
        self.test(self.adler8, b"123456789", 0x7a) #convertcase
        self.test(self.adler16, b"123456789", 0x4be3) #convertcase
        self.test(self.adler32, b"123456789", 0x091e01de) #CyberChef+convertcase
        self.test(lambda data: (lambda ab: ab[0] << 32 | ab[1])(self.fletcher64w(data)), b"123456789", 0x013e12c90a49f666) #our own definition, pinned so the host and the Amiga cannot drift apart
if __name__ == '__main__':
    import timeit
    print(timeit.timeit('c=Checksum()\nc.test(c.fletcher16_slow, b"123456789", 0x1ede)', setup="from __main__ import Checksum", number=1000000))
