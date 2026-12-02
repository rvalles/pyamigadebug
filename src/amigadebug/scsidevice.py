import struct
class SCSIDevice(object):
    #ioreq: 0x20
    #iostdreq: +0x10 = 0x30
    #http://lclevy.free.fr/adflib/adf_info.html#p6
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
    IOTDB_INDEXSYNC = 1<<4
    IOTDB_WORDSYNC = 1<<5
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
    #RigidDiskBlock structure
    rdb_ID = 0
    rdb_SummedLongs = 4
    rdb_ChkSum = 8
    rdb_HostID = 12
    rdb_BlockBytes = 16
    rdb_Flags = 20
    #block list heads
    rdb_BadBlockList = 24
    rdb_PartitionList = 28
    rdb_FileSysHeaderList = 32
    rdb_DriveInit = 36
    rdb_Reserved1 = 40 #ulong[6] = 24 bytes
    #physical drive characteristics
    rdb_Cylinders = 64
    rdb_Sectors = 68
    rdb_Heads = 72
    rdb_Interleave = 76
    rdb_Park = 80
    rdb_Reserved2 = 84 #ulong[3] = 12 bytes
    rdb_WritePreComp = 96
    rdb_ReducedWrite = 100
    rdb_StepRate = 104
    rdb_Reserved3 = 108 #ulong[5] = 20 bytes
    rdb_RDBBlocksLo = 128
    rdb_RDBBlocksHi = 132
    rdb_LoCylinder = 136
    rdb_HiCylinder = 140
    rdb_CylBlocks = 144
    rdb_AutoParkSeconds = 148
    rdb_HighRDSKBlock = 152
    rdb_Reserved4 = 156
    #drive identification
    rdb_DiskVendor = 160 #char[8]
    rdb_DiskProduct = 168 #char[16]
    rdb_DiskRevision = 184 #char[4]
    rdb_ControllerVendor = 188 #char[8]
    rdb_ControllerProduct = 196 #char[16]
    rdb_ControllerRevision = 212 #char[4]
    rdb_Reserved5 = 216 #ulong[10] = 40 bytes
    #PartitionBlock structure
    pb_ID = 0 #char[4]
    pb_SummedLongs = 4
    pb_ChkSum = 8
    pb_HostID = 12
    pb_Next = 16
    pb_Flags = 20
    pb_Reserved1 = 24 #ulong[2]
    pb_DevFlags = 32
    pb_DriveName = 36 #char[32]
    pb_Reserved2 = 68 #ulong[15]
    pb_Environment = 128 #ulong[17]
    pb_EReserved = 196 #ulong[15]
    #DosEnvVec
    DOSEnvVec_VecSize = 128
    DOSEnvVec_SizeBlock = 132 #in longs, 128 = 512byte
    #CHS pain
    DOSEnvVec_Surfaces = 140
    DOSEnvVec_SectorsPerBlock = 144 #1
    DOSEnvVec_BlocksPerTrack = 148
    DOSEnvVec_Interleave = 160
    DOSEnvVec_LowCyl = 164
    DOSEnvVec_HighCyl = 168
    DOSEnvVec_MaxTransfer = 180 #http://www.boomerangsworld.de/cms/blog/2021/2021-08-15.html
    DOSEnvVec_DosType = 192
    DOSEnvVec_BootBlocks = 204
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
        #0x1FE00 a request, short of the 256 blocks some drivers and drives mishandle; BlockDevice splits anything longer.
        self.maxblocks = kwargs.get("maxblocks", 255)
        #None tests for TD64 and NSD in prepare(), for a disk past 4 GB; "td64", "nsd" or "none" (the first 4 GB only) skips the test, for a driver that might not survive it.
        mode64 = kwargs.get("mode64")
        if mode64 not in (None, "td64", "nsd", "none"):
            raise ValueError(f"mode64 {mode64!r} is none of None, 'td64', 'nsd', 'none'")
        self.can64 = False if mode64 == "none" else mode64
        #(blocksize, blocks) skips TD_GETGEOMETRY, for a driver older than it.
        self.geometry = kwargs.get("geometry")
        #"scsi": every block by HD_SCSICMD's READ(10)/WRITE(10), past the driver's own reach (scsidisk 36.42's CMD_READ stops at 1 GiB); cmdbuffer is the caller's 128 bytes for the SCSICmd, command block and sense data.
        self.route = kwargs.get("route", "device")
        self.cmdbuffer = kwargs.get("cmdbuffer")
        if self.route not in ("device", "scsi"):
            raise ValueError(f"route {self.route!r} is neither 'device' nor 'scsi'")
        if self.route == "scsi" and (self.cmdbuffer is None or self.cmdbuffer & ~self.mask & 0xffffffff):
            raise ValueError(f"the scsi route needs a cmdbuffer the device reaches (mask {self.mask:#010x})")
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
        #The SCSICmd at at, its command block 32 bytes in, sense data 64 in. Returns io_Error, the SCSI status, the bytes moved and the sense data in words.
        self.amiga.writemem(at, struct.pack(">IIIIHHBBIHH", data, length, 0, at + 32, len(cdb), 0, (self.SCSIF_READ if read else 0) | self.SCSIF_AUTOSENSE, 0, at + 64, 32, 0) + bytes(2) + cdb)
        self.amiga.poke32(self.ioreqaddr + self.io_Data, at)
        self.amiga.poke32(self.ioreqaddr + self.io_Length, self.SCSICmd_Size)
        self.amiga.poke16(self.ioreqaddr + self.io_Command, self.HD_SCSICMD)
        ioerr = self.execlib.DoIO(self.ioreqaddr)
        result = self.amiga.readmem(at, self.SCSICmd_Size)
        (actual, status, sensed) = (struct.unpack(">I", result[8:12])[0], result[21], struct.unpack(">H", result[28:30])[0])
        sense = self.amiga.readmem(at + 64, 14) if status and sensed >= 14 else None
        return (ioerr, status, actual, f"sense key {sense[2] & 15:#x}, ASC {sense[12]:#04x}, ASCQ {sense[13]:#04x}" if sense else "no sense data")
    def scsicmd(self, buffer, cdb, length):
        #A reading HD_SCSICMD laid out in buffer, the data 128 bytes in. Returns io_Error, the SCSI status and the data.
        (ioerr, status, actual, sense) = self._scsicmd(buffer, cdb, buffer + 128, length, True)
        return (ioerr, status, self.amiga.readmem(buffer + 128, min(actual, length)) if actual else b"")
    def capacity(self, buffer):
        #READ CAPACITY(10): (block size, blocks), or None.
        (ioerr, status, data) = self.scsicmd(buffer, bytes([0x25] + [0] * 9), 8)
        if ioerr or status or len(data) < 8:
            return None
        (last, blocksize) = struct.unpack(">II", data)
        return (blocksize, last + 1)
    def prepare(self, buffer):
        if self.geometry:
            (self.blocksize, self.blocks) = self.geometry
        elif self.route == "scsi":
            if not (found := self.capacity(buffer)):
                raise IOError("READ CAPACITY gives no size: pass geometry=(blocksize, blocks)")
            (self.blocksize, self.blocks) = found
        else:
            #CBM's scsi.device 37 refuses TD_GETGEOMETRY and 36 answers it without filling anything in; READ CAPACITY, which both translate for IDE too, gives what they can reach.
            self.amiga.writemem(buffer, bytes(self.dg_Size))
            self.amiga.poke32(self.ioreqaddr + self.io_Data, buffer)
            self.amiga.poke32(self.ioreqaddr + self.io_Length, self.dg_Size)
            self.amiga.poke16(self.ioreqaddr + self.io_Command, self.TD_GETGEOMETRY)
            ioerr = self.execlib.DoIO(self.ioreqaddr)
            found = struct.unpack(">II", self.amiga.readmem(buffer, 8))
            if ioerr or not all(found):
                found = self.capacity(buffer)
                if not found:
                    raise IOError(f"neither TD_GETGEOMETRY (io_Error {ioerr}) nor READ CAPACITY gives the disk's size: pass geometry=(blocksize, blocks)")
            (self.blocksize, self.blocks) = found
        #64-bit commands only for a disk that needs them, so a driver older than them never sees one.
        if self.route == "device" and self.can64 is None and self.blocks * self.blocksize > 1 << 32:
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
            raise IOError(f"{'WRITE' if write else 'READ'}(10) of {count} blocks at {block}: io_Error {ioerr}, SCSI status {status}, {actual} of {count * self.blocksize} bytes, {sense}")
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
    def printrdb(self):
        iobuf = self.execlib.AllocMem(0x200, 0)
        bufsize = 0x200
        try:
            if ioerr := self.read(iobuf, 0x200, 0):
                raise IOError(f"reading the RDB block failed with io_Error {ioerr}.")
            rdbid = diskvendor = self.amiga.readmem(iobuf+self.rdb_ID, 4)
            if rdbid != b'RDSK':
                raise ValueError(f"not an RDB disk, magic {rdbid}.")
            #controllervendor = self.amiga.readmem(iobuf+self.rdb_ControllerVendor, 8)
            #controllerproduct = self.amiga.readmem(iobuf+self.rdb_ControllerProduct, 16)
            #controllerrevision = self.amiga.readmem(iobuf+self.rdb_ControllerRevision, 4)
            #print(f"vendor: {controllervendor}, product: {controllerproduct}, revision: {controllerrevision}")
            diskvendor = self.amiga.readmem(iobuf+self.rdb_DiskVendor, 8)
            diskproduct = self.amiga.readmem(iobuf+self.rdb_DiskProduct, 16)
            diskrevision = self.amiga.readmem(iobuf+self.rdb_DiskRevision, 4)
            print(f"vendor: {diskvendor}, product: {diskproduct}, revision: {diskrevision}")
            diskcyl = self.amiga.peek32(iobuf+self.rdb_Cylinders)
            cylblocks = self.amiga.peek32(iobuf+self.rdb_CylBlocks)
            blocksize = self.amiga.peek32(iobuf+self.rdb_BlockBytes)
            cylbytes = cylblocks * blocksize
            print(f"blocksize {blocksize}, cyl: {diskcyl}, blockspercyl: {cylblocks}, bytespercyl: {cylbytes}")
            nextpart = self.amiga.peek32(iobuf+self.rdb_PartitionList)
            self.execlib.FreeMem(iobuf, bufsize)
            (iobuf, bufsize) = (None, 0)
            iobuf = self.execlib.AllocMem(blocksize, 0)
            bufsize = blocksize
            while nextpart and nextpart != 0xFFFFFFFF:
                if ioerr := self.read(iobuf, blocksize, nextpart*blocksize):
                    raise IOError(f"reading partition block {nextpart} failed with io_Error {ioerr}.")
                partid = self.amiga.readmem(iobuf+self.pb_ID, 4)
                if partid != b'PART':
                    raise ValueError(f"bad partblock magic at block {nextpart}: {partid}.")
                partnamelen = self.amiga.peek8(iobuf+self.pb_DriveName)
                partname = self.amiga.readmem(iobuf+self.pb_DriveName+1, partnamelen)
                dostype =  self.amiga.readmem(iobuf+self.DOSEnvVec_DosType, 4)
                lowcyl = self.amiga.peek32(iobuf+self.DOSEnvVec_LowCyl)
                highcyl = self.amiga.peek32(iobuf+self.DOSEnvVec_HighCyl)
                bootblocks = self.amiga.peek32(iobuf+self.DOSEnvVec_BootBlocks)
                maxtransfer = self.amiga.peek32(iobuf+self.DOSEnvVec_MaxTransfer)
                #surfaces = self.amiga.peek32(iobuf+self.DOSEnvVec_Surfaces)
                #blockspertrack = self.amiga.peek32(iobuf+self.DOSEnvVec_BlocksPerTrack)
                #blockspercyl = blockspertrack*surfaces
                #print(f"CHS surfaces: {surfaces} blockspertrack: {blockspertrack} blockspercyl: {blockspercyl}")
                partoffset = lowcyl * cylbytes
                partsize = (highcyl-lowcyl+1)*cylbytes
                print(f"partblock block: {nextpart}, dostype: {dostype}, name: {partname}, Cyl {lowcyl}:{highcyl}, offset: {hex(partoffset)}, size: {hex(partsize)}, bootblocks: {bootblocks}, maxtransfer: {hex(maxtransfer)}.")
                nextpart = self.amiga.peek32(iobuf+self.pb_Next)
        finally:
            if iobuf:
                self.execlib.FreeMem(iobuf, bufsize)
        return
    def readtofile(self, start, length, step, path):
        if start + length > 1 << 32 and not self.has_64bit():
            raise ValueError()
        iobuf = self.execlib.AllocMem(step, 0)
        with open(path,"wb") as fh:
            for offset in range(start, start+length, step):
                print(f'Reading @ {hex(offset)}, {hex((offset-start)//1024)}/{hex(length//1024)} KBytes', end='\r', flush=True)
                size = min((start+length)-offset, step)
                ioerr = self.read(iobuf, size, offset)
                if ioerr:
                    raise BufferError()
                fh.write(self.amiga.readmem(iobuf, size))
        self.execlib.FreeMem(iobuf, step)
        print('')
        return
