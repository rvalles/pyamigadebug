import struct
def modesensepages(data):
    #{page code: the page's bytes} of a MODE SENSE(6) answer, its header and block descriptors passed over.
    (pages, at) = ({}, 4 + data[3] if len(data) > 3 else len(data))
    while at + 2 <= len(data):
        pages[data[at] & 0x3f] = data[at:at + 2 + data[at + 1]]
        at += 2 + data[at + 1]
    return pages
class SCSIDevice(object):
    #ioreq: 0x20
    #iostdreq: +0x10 = 0x30
    io_Message = 0x0
    io_Command = 0x1c
    io_Flags = 0x1e
    io_Error = 0x1f
    io_Actual = 0x20
    io_Length = 0x24
    io_Data = 0x28
    io_Offset = 0x2c
    io_HighOffset = 0x20 #same field as io_Actual.
    CMD_INVALID = 0
    CMD_RESET = 1
    CMD_READ = 2
    CMD_WRITE = 3
    CMD_UPDATE = 4
    CMD_CLEAR = 5
    CMD_STOP = 6
    CMD_START = 7
    CMD_FLUSH = 8
    CMD_NONSTD = 9
    #Trackdisk commands supported by scsi.device as per ndk2.1 docs
    TD_SEEK = 10
    TD_FORMAT = 11
    TD_CHANGESTATE = 14
    TD_PROTSTATUS = 15
    TD_GETGEOMETRY = 22
    HD_SCSICMD = 28
    #TD64/Trackdisk64
    TD_READ64 = 24
    TD_WRITE64 = 25
    TD_SEEK64 = 26
    TD_FORMAT64 = 27
    #NSD
    NSCMD_DEVICEQUERY = 0x4000
    NSCMD_TD_READ64 = 0xC000
    NSCMD_TD_WRITE64 = 0xC001
    NSCMD_TD_SEEK64 = 0xC002
    NSCMD_TD_FORMAT64 = 0xC003
    #NSDeviceQueryResult/nsdqr
    NSDQR_DevQueryFormat = 0
    NSDQR_SizeAvailable = 4
    NSDQR_DeviceType = 8
    NSDQR_DeviceSubType = 10
    NSDQR_SupportedCommands = 12 #pointer to 0-terminated array of commands.
    NSDQR_Size = 16
    #struct DriveGeometry: sector size, total sectors, then cylinders, cylinder sectors, heads, track sectors, buffer memory type, device type, flags.
    dg_Size = 32
    #struct SCSICmd: data, length, actual, command, command length, command actual, flags, status, sense data, sense length, sense actual.
    SCSICmd_Size = 30
    SCSIF_READ = 1
    SCSIF_AUTOSENSE = 2
    #flags
    IOTDF_INDEXSYNC = 1<<4
    IOTDF_WORDSYNC = 1<<5
    #tderr
    TDERR_NotSpecified = 20
    TDERR_NoSecHdr = 21
    TDERR_BadSecPreamble = 22
    TDERR_BadSecID = 23
    TDERR_BadHdrSum = 24
    TDERR_BadSecSum = 25
    TDERR_TooFewSecs = 26
    TDERR_BadSecHdr = 27
    TDERR_WriteProt = 28
    TDERR_DiskChanged = 29
    TDERR_SeekError = 30
    TDERR_NoMem = 31
    TDERR_BadUnitNum = 32
    TDERR_BadDriveType = 33
    TDERR_DriveInUse = 34
    TDERR_PostReset = 35
    #ioerr
    IOERR_OPENFAIL = 0xFF
    IOERR_ABORTED = 0xFE
    IOERR_NOCMD = 0xFD
    IOERR_BADLENGTH = 0xFC
    IOERR_BADADDRESS = 0xFB
    IOERR_UNITBUSY = 0xFA
    IOERR_SELFTEST = 0xF9
    def __init__(self, **kwargs):
        if (not "execlib" in kwargs) or (not "debugger" in kwargs) or (not "ioreqaddr" in kwargs):
            raise ValueError()
        self.debug = False
        if "debug" in kwargs:
            self.debug = kwargs["debug"]
        self.amiga = kwargs["debugger"]
        self.execlib = kwargs["execlib"]
        self.ioreqaddr = kwargs["ioreqaddr"]
        #The buffers its controller reaches, as a DosEnvec Mask: the partition's from the RDB, $00FFFFFE for a 24-bit DMA controller.
        self.mask = kwargs.get("mask", 0xfffffffe)
        #0x1FE00 a request, rdb.py's GAYLEMAXTRANSFER: Commodore's IDE driver moves the wrong blocks past 256 on a drive that does not update its address registers. BlockDevice splits anything longer.
        self.maxblocks = kwargs.get("maxblocks", 255)
        #Whether the unit is a disk on Gayle's IDE port or the A4000's: the caller's word, else prepare()'s finding from MODE SENSE, else None.
        self.gayle = kwargs.get("gayle")
        #The drive's own cylinders, heads and sectors: MODE SENSE pages 3 and 4 where prepare() finds an IDE drive; None on SCSI, whose pages are notional.
        self.chs = None
        #"ide" or "scsi" as prepare() finds the unit, None where it cannot tell.
        self.interface = None
        #None tests for TD64 and NSD in prepare(), for a disk past 4 GB; "td64", "nsd" or "none" (the first 4 GB only) skips the test, for a driver that might not survive it.
        mode64 = kwargs.get("mode64")
        if mode64 not in (None, "td64", "nsd", "none"):
            raise ValueError(f"mode64 {mode64!r} is none of None, 'td64', 'nsd', 'none'")
        self.can64 = False if mode64 == "none" else mode64
        #False asks the driver for the disk's size alone, for one that might not survive more: no MODE SENSE, NSD query or TD64 test, and READ CAPACITY only where TD_GETGEOMETRY gives no size.
        self.probe = kwargs.get("probe", True)
        #(blocksize, blocks) skips TD_GETGEOMETRY, for a driver older than it.
        self.geometry = kwargs.get("geometry")
        #"scsi": every block by HD_SCSICMD's READ(10)/WRITE(10), past the driver's own reach (scsidisk 36.42's CMD_READ stops at 1 GiB); cmdbuffer is the caller's 128 bytes for the SCSICmd, command block and sense data.
        self.route = kwargs.get("route", "device")
        self.cmdbuffer = kwargs.get("cmdbuffer")
        if self.route not in ("device", "scsi"):
            raise ValueError(f"route {self.route!r} is neither 'device' nor 'scsi'")
        if self.route == "scsi" and (self.cmdbuffer is None or self.cmdbuffer & ~self.mask & 0xffffffff):
            raise ValueError(f"the scsi route needs a cmdbuffer reachable by the device (mask {self.mask:#010x})")
        (self.blocksize, self.blocks) = (None, None)
        return
    def cmd_read(self, addr, length, offset):
        self.amiga.poke32(self.ioreqaddr + self.io_Data, addr)
        self.amiga.poke32(self.ioreqaddr + self.io_Length, length)
        self.amiga.poke32(self.ioreqaddr + self.io_Offset, offset)
        self.amiga.poke16(self.ioreqaddr + self.io_Command, self.CMD_READ)
        ioerr = self.execlib.DoIO(self.ioreqaddr)
        return ioerr
    def cmd_write(self, addr, length, offset):
        self.amiga.poke32(self.ioreqaddr + self.io_Data, addr)
        self.amiga.poke32(self.ioreqaddr + self.io_Length, length)
        self.amiga.poke32(self.ioreqaddr + self.io_Offset, offset)
        self.amiga.poke16(self.ioreqaddr + self.io_Command, self.CMD_WRITE)
        ioerr = self.execlib.DoIO(self.ioreqaddr)
        return ioerr
    def td_format(self, addr, length, offset):
        self.amiga.poke32(self.ioreqaddr + self.io_Data, addr)
        self.amiga.poke32(self.ioreqaddr + self.io_Length, length)
        self.amiga.poke32(self.ioreqaddr + self.io_Offset, offset)
        self.amiga.poke16(self.ioreqaddr + self.io_Command, self.TD_FORMAT)
        ioerr = self.execlib.DoIO(self.ioreqaddr)
        return ioerr
    def td_read64(self, addr, length, offset):
        self.amiga.poke32(self.ioreqaddr + self.io_Data, addr)
        self.amiga.poke32(self.ioreqaddr + self.io_Length, length)
        self.amiga.poke32(self.ioreqaddr + self.io_Offset, offset&0xFFFFFFFF)
        self.amiga.poke32(self.ioreqaddr + self.io_HighOffset, offset>>32)
        self.amiga.poke16(self.ioreqaddr + self.io_Command, self.TD_READ64)
        ioerr = self.execlib.DoIO(self.ioreqaddr)
        return ioerr
    def td_write64(self, addr, length, offset):
        self.amiga.poke32(self.ioreqaddr + self.io_Data, addr)
        self.amiga.poke32(self.ioreqaddr + self.io_Length, length)
        self.amiga.poke32(self.ioreqaddr + self.io_Offset, offset&0xFFFFFFFF)
        self.amiga.poke32(self.ioreqaddr + self.io_HighOffset, offset>>32)
        self.amiga.poke16(self.ioreqaddr + self.io_Command, self.TD_WRITE64)
        ioerr = self.execlib.DoIO(self.ioreqaddr)
        return ioerr
    def nsd_td_read64(self, addr, length, offset):
        self.amiga.poke32(self.ioreqaddr + self.io_Data, addr)
        self.amiga.poke32(self.ioreqaddr + self.io_Length, length)
        self.amiga.poke32(self.ioreqaddr + self.io_Offset, offset&0xFFFFFFFF)
        self.amiga.poke32(self.ioreqaddr + self.io_HighOffset, offset>>32)
        self.amiga.poke16(self.ioreqaddr + self.io_Command, self.NSCMD_TD_READ64)
        ioerr = self.execlib.DoIO(self.ioreqaddr)
        return ioerr
    def nsd_td_write64(self, addr, length, offset):
        self.amiga.poke32(self.ioreqaddr + self.io_Data, addr)
        self.amiga.poke32(self.ioreqaddr + self.io_Length, length)
        self.amiga.poke32(self.ioreqaddr + self.io_Offset, offset&0xFFFFFFFF)
        self.amiga.poke32(self.ioreqaddr + self.io_HighOffset, offset>>32)
        self.amiga.poke16(self.ioreqaddr + self.io_Command, self.NSCMD_TD_WRITE64)
        ioerr = self.execlib.DoIO(self.ioreqaddr)
        return ioerr
    def cmd_update(self):
        self.amiga.poke8(self.ioreqaddr + self.io_Flags, 0)
        self.amiga.poke16(self.ioreqaddr + self.io_Command, self.CMD_UPDATE)
        ioerr = self.execlib.DoIO(self.ioreqaddr)
        return ioerr
    def cmd_clear(self):
        self.amiga.poke8(self.ioreqaddr + self.io_Flags, 0)
        self.amiga.poke16(self.ioreqaddr + self.io_Command, self.CMD_CLEAR)
        ioerr = self.execlib.DoIO(self.ioreqaddr)
        return ioerr
    def has_td64(self):
        self.amiga.poke32(self.ioreqaddr + self.io_Length, 0)
        self.amiga.poke32(self.ioreqaddr + self.io_Offset, 0)
        self.amiga.poke32(self.ioreqaddr + self.io_HighOffset, 0)
        self.amiga.poke16(self.ioreqaddr + self.io_Command, self.TD_READ64)
        ioerr = self.execlib.DoIO(self.ioreqaddr)
        return (ioerr != self.IOERR_NOCMD) and (ioerr != self.IOERR_OPENFAIL)
    def nsdcommands(self, buffer):
        #NSD's query into buffer: the commands it lists, or None for a device without NSD.
        self.amiga.writemem(buffer, bytes(self.NSDQR_Size))
        self.amiga.poke32(self.ioreqaddr + self.io_Data, buffer)
        self.amiga.poke32(self.ioreqaddr + self.io_Length, self.NSDQR_Size)
        self.amiga.poke16(self.ioreqaddr + self.io_Command, self.NSCMD_DEVICEQUERY)
        ioerr = self.execlib.DoIO(self.ioreqaddr)
        actual = self.amiga.peek32(self.ioreqaddr + self.io_Actual)
        if ioerr or actual != self.NSDQR_Size:
            return None
        commands = []
        at = self.amiga.peek32(buffer + self.NSDQR_SupportedCommands)
        while command := self.amiga.peek16(at):
            commands.append(command)
            at += 2
        return commands
    def detect64(self, buffer):
        #NSD's query first, being made to be asked; TD64 wherever it is there, NSD's own commands otherwise.
        commands = self.nsdcommands(buffer)
        if commands is not None:
            return "td64" if self.TD_READ64 in commands else "nsd" if self.NSCMD_TD_READ64 in commands else False
        return "td64" if self.has_td64() else False
    def has_64bit(self):
        if self.can64 is None:
            raise ValueError("64-bit access needs prepare() first, to find TD64 or NSD")
        return self.can64
    def _scsicmd(self, at, cdb, data, length, read):
        #The SCSICmd at at, its command block 32 bytes in, sense data 64 in. Returns io_Error, the SCSI status, the bytes moved and the sense data, None where a command left none.
        self.amiga.writemem(at, struct.pack(">IIIIHHBBIHH", data, length, 0, at + 32, len(cdb), 0, (self.SCSIF_READ if read else 0) | self.SCSIF_AUTOSENSE, 0, at + 64, 32, 0) + bytes(2) + cdb)
        self.amiga.poke32(self.ioreqaddr + self.io_Data, at)
        self.amiga.poke32(self.ioreqaddr + self.io_Length, self.SCSICmd_Size)
        self.amiga.poke16(self.ioreqaddr + self.io_Command, self.HD_SCSICMD)
        ioerr = self.execlib.DoIO(self.ioreqaddr)
        result = self.amiga.readmem(at, self.SCSICmd_Size)
        (actual, status, sensed) = (struct.unpack(">I", result[8:12])[0], result[21], struct.unpack(">H", result[28:30])[0])
        return (ioerr, status, actual, self.amiga.readmem(at + 64, 14) if status and sensed >= 14 else None)
    def scsicmd(self, buffer, cdb, length):
        #A reading HD_SCSICMD laid out in buffer, the data 128 bytes in. Returns io_Error, the SCSI status and the data.
        (ioerr, status, actual, sense) = self._scsicmd(buffer, cdb, buffer + 128, length, True)
        return (ioerr, status, self.amiga.readmem(buffer + 128, min(actual, length)) if actual else b"")
    def capacity(self, buffer):
        #READ CAPACITY(10): (block size, blocks), or None.
        #A disk answers its first command after a reset or a change of medium with UNIT ATTENTION, sense key 6, once for each thing that happened, and means the command to be asked again.
        for attempt in range(10):
            (ioerr, status, actual, sense) = self._scsicmd(buffer, bytes([0x25] + [0] * 9), buffer + 128, 8, True)
            if status != 2 or sense is None or sense[2] & 15 != 6:
                break
        if ioerr or status or actual < 8:
            return None
        (last, blocksize) = struct.unpack(">II", self.amiga.readmem(buffer + 128, 8))
        #SBC's "too large, ask READ CAPACITY(16)", never a size; 3.9's and 3.2's IDE drivers also send it after fs-uae hands them a stale IDENTIFY. A block length of 0 is no size either.
        return None if last == 0xffffffff or not blocksize else (blocksize, last + 1)
    def inquiry(self, buffer):
        #INQUIRY's vendor, product and revision, or None where HD_SCSICMD or the command is refused.
        (ioerr, status, data) = self.scsicmd(buffer, bytes([0x12, 0, 0, 0, 36, 0]), 36)
        if ioerr or status or len(data) < 36:
            return None
        return tuple(data[at:end].decode("latin-1").strip() for (at, end) in ((8, 16), (16, 32), (32, 36)))
    def sensepages(self, buffer, page):
        (ioerr, status, data) = self.scsicmd(buffer, bytes([0x1a, 0, page, 0, 252, 0]), 252)
        return None if ioerr or status or len(data) < 4 else modesensepages(data)
    def prepare(self, buffer):
        if self.geometry:
            ((self.blocksize, self.blocks), whole) = (self.geometry, True)
        elif self.route == "scsi":
            if not (found := self.capacity(buffer)):
                raise IOError("READ CAPACITY gives no size: pass geometry=(blocksize, blocks)")
            ((self.blocksize, self.blocks), whole) = (found, False)
        else:
            #CBM's scsi.device 37 refuses TD_GETGEOMETRY and 36 answers it without filling anything in; READ CAPACITY, which both translate for IDE too, gives what they can reach.
            self.amiga.writemem(buffer, bytes(self.dg_Size))
            self.amiga.poke32(self.ioreqaddr + self.io_Data, buffer)
            self.amiga.poke32(self.ioreqaddr + self.io_Length, self.dg_Size)
            self.amiga.poke16(self.ioreqaddr + self.io_Command, self.TD_GETGEOMETRY)
            ioerr = self.execlib.DoIO(self.ioreqaddr)
            found = struct.unpack(">II", self.amiga.readmem(buffer, 8))
            whole = not ioerr and all(found)
            capacity = self.capacity(buffer) if self.probe or not whole else None
            #The A4000's scsidisk 40.20 answers TD_GETGEOMETRY with its last block's number for the count, one short of READ CAPACITY's.
            #AROS's ata.device before 43.11 errs the other way, its count where READ CAPACITY's last block belongs: exactly one block more than its TD_GETGEOMETRY's, which is right.
            if not whole or capacity and capacity[0] == found[0] and capacity[1] > found[1] and (self.execlib.version < 50 or capacity[1] != found[1] + 1):
                if not capacity:
                    raise IOError(f"neither TD_GETGEOMETRY (io_Error {ioerr}) nor READ CAPACITY gives the disk's size: pass geometry=(blocksize, blocks)")
                (found, whole) = (capacity, False)
            (self.blocksize, self.blocks) = found
        #Every IDE driver measured (Commodore's 37.x to 40.x, Hyperion's 45.x and 47.x) answers MODE SENSE for all pages with a page $3F of length 0, a number only requests use; a SCSI disk lists its own pages.
        pages = self.sensepages(buffer, 0x3f) if self.probe else None
        if pages is not None and list(pages) == [0x3f] and pages[0x3f] == bytes([0x3f, 0]):
            self.interface = "ide"
            (page3, page4) = (self.sensepages(buffer, 3) or {}, self.sensepages(buffer, 4) or {})
            if len(page3.get(3, b"")) >= 12 and len(page4.get(4, b"")) >= 6:
                self.chs = (int.from_bytes(page4[4][2:5], "big"), page4[4][5], int.from_bytes(page3[3][10:12], "big"))
        elif pages and 0x3f not in pages:
            self.interface = "scsi"
        if self.gayle is None and self.interface:
            self.gayle = self.interface == "ide"
        #fullsize: whether blocks is the disk's own end. A SCSI disk's READ CAPACITY is; an IDE driver's size is not, capped as it may be at the CHS product (Commodore's) or at 2^28-1 (3.9's 43.35). Without probes nothing tells.
        self.fullsize = bool(self.geometry) or self.interface == "scsi" or whole and self.interface != "ide" and self.probe
        #64-bit commands only for a disk that needs them, so a driver older than them never sees one.
        if self.route == "device" and self.can64 is None and self.probe and self.blocks * self.blocksize > 1 << 32:
            self.can64 = self.detect64(buffer)
        return
    def _done(self, ioerr, length, what):
        if ioerr:
            raise IOError(f"{what}: io_Error {ioerr}")
        actual = self.amiga.peek32(self.ioreqaddr + self.io_Actual)
        if actual != length:
            raise IOError(f"{what}: {actual} of {length} bytes moved")
        return
    def _scsiio(self, addr, count, block, write):
        #READ(10) and WRITE(10): a 32-bit block number and a 16-bit count.
        cdb = struct.pack(">BBIBHB", 0x2a if write else 0x28, 0, block, 0, count, 0)
        (ioerr, status, actual, sense) = self._scsicmd(self.cmdbuffer, cdb, addr, count * self.blocksize, not write)
        if ioerr or status or actual != count * self.blocksize:
            raise IOError(f"{'WRITE' if write else 'READ'}(10) of {count} blocks at {block}: io_Error {ioerr}, SCSI status {status}, {actual} of {count * self.blocksize} bytes, " + (f"sense key {sense[2] & 15:#x}, ASC {sense[12]:#04x}, ASCQ {sense[13]:#04x}" if sense else "no sense data"))
        return
    def readblocks(self, addr, count, block):
        if self.route == "scsi":
            return self._scsiio(addr, count, block, False)
        self._done(self.read(addr, count * self.blocksize, block * self.blocksize), count * self.blocksize, f"reading {count} blocks at {block}")
        return
    def writeblocks(self, addr, count, block):
        if self.route == "scsi":
            return self._scsiio(addr, count, block, True)
        self._done(self.write(addr, count * self.blocksize, block * self.blocksize), count * self.blocksize, f"writing {count} blocks at {block}")
        return
    def flush(self):
        ioerr = self.cmd_update()
        if ioerr and ioerr != self.IOERR_NOCMD:
            raise IOError(f"CMD_UPDATE failed with io_Error {ioerr}")
        return
    def read(self, addr, length, offset):
        if offset + length > 1 << 32:
            if self.has_64bit() == "td64":
                ioerr = self.td_read64(addr, length, offset)
            elif self.has_64bit() == "nsd":
                ioerr = self.nsd_td_read64(addr, length, offset)
            else:
                raise ValueError("past 4 GB, and the device has neither TD64 nor NSD")
        else:
            ioerr = self.cmd_read(addr, length, offset)
        return ioerr
    def write(self, addr, length, offset):
        if offset + length > 1 << 32:
            if self.has_64bit() == "td64":
                ioerr = self.td_write64(addr, length, offset)
            elif self.has_64bit() == "nsd":
                ioerr = self.nsd_td_write64(addr, length, offset)
            else:
                raise ValueError("past 4 GB, and the device has neither TD64 nor NSD")
        else:
            ioerr = self.cmd_write(addr, length, offset)
        return ioerr
    def read_steps(self, addr, length, start, step):
        if start + length > 1 << 32 and not self.has_64bit():
            raise ValueError()
        data = bytearray()
        for offset in range(start, start+length, step):
            if self.debug:
                print(f'Reading @ {hex(offset)}, {hex((offset-start)//1024)}/{hex(length//1024)} KBytes', end='\r', flush=True)
            size = min((start+length)-offset, step)
            ioerr = self.read(addr, size, offset)
            if ioerr:
                raise BufferError()
            data += self.amiga.readmem(addr, size)
        if self.debug:
            print('Read done')
        return data
    def write_steps(self, addr, data, start, step):
        if start + len(data) > 1 << 32 and not self.has_64bit():
            raise ValueError()
        for offset in range(0, len(data), step):
            if self.debug:
                print(f'Writing @ {hex(start+offset)}, {hex((offset)//1024)}/{hex(len(data)//1024)} KBytes', end='\r', flush=True)
            size = min(len(data)-offset, step)
            self.amiga.writemem(addr, data[offset:offset+size])
            ioerr = self.write(addr, size, start+offset)
            if ioerr:
                raise BufferError()
        if self.debug:
            print('Write done')
        return
