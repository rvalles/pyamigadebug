#A hard disk on the running Amiga for the host: the OS's driver by its own commands or HD_SCSICMD, or Gayle's port by ours; its RDB read and written; a partition or the whole disk exported, DOS kept off it.
import hashlib, json, os, re, struct, sys, time
from .blockdevice import BlockDevice, reaches
from .blockpack import packedsize
from .bootshell import BootList
from .debugger import DebuggerCallError, DebuggerLinkError
from .doslibrary import DosLibrary
from .dosutils import DosUtils
from .gayleide import GayleIDE, gayleid
from .executils import ExecUtils
from .rdb import LOCATIONLIMIT, RDB, dostypename, handlerversion, size
from .scsidevice import SCSIDevice
from .stublayout import KICKMASK
#Each buffer: the scratch BlockDevice needs, and the one data passes through to and from the host.
BUFFERSIZE = 64 * 512
#The SCSICmd, its command block and its sense data, for the HD_SCSICMD route.
CMDBUFFERSIZE = 128
#The 64-bit and SCSI commands NSD's query may list, by name; show counts the rest.
NAMED = {24: "TD_READ64", 25: "TD_WRITE64", 28: "HD_SCSICMD", 0xc000: "NSCMD_TD_READ64", 0xc001: "NSCMD_TD_WRITE64"}
def _startup(amiga, execlib, dosutil, devnode):
    #A DeviceNode's exec device, unit and environment vector from its startup message, or None for a handler whose Startup is a number or a string instead.
    bptr = lambda value: value << 2 if 0 < value < 1 << 30 and execlib.TypeOfMem(value << 2) else 0
    fssm = bptr(amiga.peek32(devnode + dosutil.doslib.dn_Startup))
    if not fssm:
        return None
    (unit, device, environ) = struct.unpack(">3I", amiga.readmem(fssm, 12))
    if not bptr(device) or not bptr(environ):
        return None
    longs = amiga.peek32(environ << 2) + 1
    if not 11 <= longs <= 64:
        return None
    return (dosutil.bstr(device).rstrip("\0"), unit, struct.unpack(f">{longs}I", amiga.readmem(environ << 2, longs * 4)))
def _bounds(env):
    #A vector's partition as (first byte, end byte, DosType or None).
    cylinder = env[3] * env[5] * env[1] * 4
    return (env[9] * cylinder, (env[10] + 1) * cylinder, env[16] if env[0] >= 16 else None)
def _devicelist(dosutil, doslist):
    #DOS's device list, walked for the first to ask and kept in doslist for the rest: a walk is about ten reads an entry.
    if not doslist:
        doslist += dosutil.devicelist()[0]
    return doslist
def disks(machine, doslist=None):
    #Every partition AmigaOS knows, from memory alone, so no command reaches a drive: expansion's boot nodes, there at a park too, and with dos.library running DOS's devices and their volumes. machine is anything with amiga, execlib and snip, a session or a Disk; doslist is _devicelist()'s.
    (amiga, execlib, snip) = (machine.amiga, machine.execlib, machine.snip)
    versions = {execlib.nodeheaderwithname(header)[5].decode("latin-1"): f"{amiga.peek16(node + 20)}.{amiga.peek16(node + 22)}" for (node, header) in execlib.nodeheaders(execlib.base + execlib.DeviceList)}
    (found, bydevnode) = ({}, {})
    def put(device, unit, name, env, devnode):
        (first, end, dostype) = _bounds(env)
        part = {"name": name, "first": first, "end": end, "dostype": dostype, "bootpri": None, "boot": False, "dos": False, "port": 0, "volume": None, "inhibited": False, "devnode": devnode}
        found.setdefault((device, unit), {"version": versions.get(device), "partitions": []})["partitions"].append(part)
        bydevnode[devnode] = part
        return part
    for entry in BootList(amiga, execlib).nodes():
        if entry["device"] is not None and len(entry["env"]) >= 11:
            part = put(entry["device"], entry["unit"], entry["name"], entry["env"], entry["devnode"])
            #The node's own priority, which the strap boots by: a partition not marked bootable gets -128 whatever its BootPri.
            (part["boot"], part["bootpri"]) = (True, entry["pri"])
    dosbase = execlib.OldOpenLibrary(snip.getaddrstr("dos.library"))
    if dosbase:
        try:
            dosutil = DosUtils(debugger=amiga, execlib=execlib, doslib=DosLibrary(debugger=amiga, base=dosbase, execlib=execlib), snippets=snip)
            entries = _devicelist(dosutil, [] if doslist is None else doslist)
            volumes = {entry["task"]: entry["name"] for entry in entries if entry["type"] == dosutil.doslib.DLT_VOLUME and entry["task"]}
            for entry in entries:
                if entry["type"] != dosutil.doslib.DLT_DEVICE or not (startup := _startup(amiga, execlib, dosutil, entry["node"])):
                    continue
                part = bydevnode.get(entry["node"]) or put(startup[0], startup[1], entry["name"], startup[2], entry["node"])
                (part["dos"], part["port"], part["volume"]) = (True, entry["task"], volumes.get(entry["task"]))
        finally:
            execlib.CloseLibrary(dosbase)
    for disk in found.values():
        disk["partitions"].sort(key=lambda part: part["first"])
    return found
#The module an A3000's or A4000's kickstart names itself by, from 37.175 on; 39.106 for the A4000 says A1000.
BONUSES = ("A3000 bonus", "A3000 Bonus", "A4000 bonus", "A4000 Bonus", "A1000 Bonus")
def gayleport(machine):
    #(whether Gayle's IDE port is there to drive, why). On an A3000 or A4000 $DE1000 is other hardware's, so there the ID register is left unasked.
    for name in BONUSES:
        if machine.execlib.FindResident(machine.snip.getaddrstr(name)):
            return (False, f"the kickstart has the module {name}, an A3000's or A4000's, which has no Gayle: its ID register is not asked")
    value = gayleid(machine.amiga)
    return (value & 0xf0 == 0xd0, f"Gayle's ID register reads ${value:02X}")
#A volume still validating gets VALIDROUNDS looks VALIDTICKS apart before a reset, 10s as C:softkick gives it.
VALIDROUNDS = 20
VALIDTICKS = 25
def _diskports(amiga, execlib, dosutil):
    #A disk filesystem as C:softkick takes one: a DOS device whose handler runs and whose startup is a FileSysStartupMsg in memory, its environment in memory or in the running kickstart.
    doslib = dosutil.doslib
    inmemory = lambda bptr: 0 < bptr < 1 << 30 and execlib.TypeOfMem(bptr << 2)
    #1.x's DOS keeps DF1 to DF3's environment inside its kickstart, where TypeOfMem finds no MemHeader: exec's own name marks that 512K wherever it runs.
    kick = amiga.peek32(execlib.base + execlib.ln_Name) & KICKMASK
    inkick = lambda bptr: 0 < bptr < 1 << 30 and (bptr << 2) & KICKMASK == kick
    ports = []
    for entry in dosutil.devicelist()[0]:
        startup = amiga.peek32(entry["node"] + doslib.dn_Startup) if entry["type"] == doslib.DLT_DEVICE and entry["task"] else 0
        if inmemory(startup) and (fssm := struct.unpack(">2I", amiga.readmem((startup << 2) + 4, 8)))[0] and (inkick(fssm[1]) or inmemory(fssm[1])):
            ports.append((entry["name"], entry["task"]))
    return ports
def beforereset(machine, dry=False):
    #Before a reset made under DOS, as C:softkick's settle: each disk filesystem writes out its buffers, and one whose volume is validating gets 10s first, as a reset would start it over. Answers the names still validating.
    (amiga, execlib, snip) = (machine.amiga, machine.execlib, machine.snip)
    #Not before the strap has started DOS, as at a bootblock's Debug(): nothing is mounted then.
    dosbase = execlib.OldOpenLibrary(snip.getaddrstr("dos.library"))
    if not dosbase:
        return []
    try:
        dosutil = DosUtils(debugger=amiga, execlib=execlib, doslib=DosLibrary(debugger=amiga, base=dosbase, execlib=execlib), snippets=snip)
        doslib = dosutil.doslib
        ports = _diskports(amiga, execlib, dosutil)
        if not ports:
            return []
        if not execlib.is_process():
            print("ThisTask is not a Process, so no filesystem was asked to write out its buffers before the reset.", file=sys.stderr)
            return []
        (msgport, info) = (execlib.createmsgport(), execlib.AllocMem(doslib.id_sizeof, execlib.MEMF_PUBLIC | execlib.MEMF_CLEAR))
        try:
            #A filesystem holds a flush while its volume validates, so each round asks first and flushes only those it finds settled.
            (flushed, said) = ([], set())
            for round in range(VALIDROUNDS):
                validating = []
                for (name, port) in ports:
                    if name in flushed:
                        continue
                    (state, kind, volume) = struct.unpack(">I12xII", amiga.readmem(info + doslib.id_DiskState, 24)) if dosutil.sendpacket(msgport, port, doslib.ACTION_DISK_INFO, info >> 2) else (0, 0, 0)
                    #Only a DOS disk validates: 3.2.2's handler answers ID_VALIDATING for good of a disk that is none, typed by its own first long.
                    #And only a volume: 1.3's handler answers ID_VALIDATING for good of an FFS floppy, a DOS disk by its first long, and gives it no volume node.
                    if state == doslib.ID_VALIDATING and kind >> 8 == doslib.ID_DOS_DISK >> 8 and volume:
                        validating.append(name)
                        if name not in said:
                            print(f"  {name}: is validating now, so a real run would first wait up to 10s for it to finish, as a reset would start it over" if dry else f"  waiting for {name}: to finish validating, as a reset would start it over")
                            said.add(name)
                        continue
                    #A dry run asks each filesystem how its volume stands, once, and flushes none.
                    if not dry:
                        dosutil.sendpacket(msgport, port, doslib.ACTION_FLUSH, 0)
                    flushed.append(name)
                if not validating or round == VALIDROUNDS - 1 or dry:
                    break
                doslib.Delay(VALIDTICKS)
            if dry:
                print(f"  disk filesystems a real run would ask to write out their buffers before the reset: {', '.join(name + ':' for name in flushed) or 'none'}")
                return []
            for name in validating:
                print(f"{name}: is still validating after 10s")
            print(f"  disk filesystems that wrote out their buffers: {', '.join(name + ':' for name in flushed) or 'none'}")
            return validating
        finally:
            execlib.FreeMem(info, doslib.id_sizeof)
            execlib.deletemsgport(msgport)
    finally:
        execlib.CloseLibrary(dosbase)
def shutdisks(machine, release=()):
    #Just before a reset, as C:softkick's shut and THOR's LoadModule: each disk filesystem writes out what came since beforereset() and is inhibited, in turn, so nothing reaches its disk before the reset. Answers the ports that took the Inhibit.
    #release: those ports' Inhibits lifted instead, where the reset never came.
    (amiga, execlib, snip) = (machine.amiga, machine.execlib, machine.snip)
    dosbase = execlib.OldOpenLibrary(snip.getaddrstr("dos.library"))
    if not dosbase:
        return []
    try:
        if not execlib.is_process():
            return []
        dosutil = DosUtils(debugger=amiga, execlib=execlib, doslib=DosLibrary(debugger=amiga, base=dosbase, execlib=execlib), snippets=snip)
        doslib = dosutil.doslib
        msgport = execlib.createmsgport()
        try:
            for port in release:
                dosutil.sendpacket(msgport, port, doslib.ACTION_INHIBIT, doslib.DOSFALSE)
            shut = []
            for (name, port) in ([] if release else _diskports(amiga, execlib, dosutil)):
                dosutil.sendpacket(msgport, port, doslib.ACTION_FLUSH, 0)
                if dosutil.sendpacket(msgport, port, doslib.ACTION_INHIBIT, doslib.DOSTRUE):
                    shut.append(port)
            return shut
        finally:
            execlib.deletemsgport(msgport)
    finally:
        execlib.CloseLibrary(dosbase)
def fsentries(amiga, execlib, snip):
    #FileSystem.resource's entries as (DosType, version, seglist or 0); the ROM's own end after their PatchFlags, so a SegList is read only where PatchFlags has its bit.
    res = execlib.OpenResource(snip.getaddrstr("FileSystem.resource"))
    (found, node) = ([], amiga.peek32(res + 18) if res else 0)
    while node and amiga.peek32(node):
        (dostype, version, flags) = struct.unpack(">III", amiga.readmem(node + 14, 12))
        found.append((dostype, version, amiga.peek32(node + 54) if flags & 0x80 else 0))
        node = amiga.peek32(node)
    return found
def segversion(amiga, seglist):
    #A loaded handler's (version, name) from the $VER: string in its code, or (None, b"") where it has none.
    seg = seglist << 2
    for _ in range(64):
        length = amiga.peek32(seg - 4) if seg else 0
        if not 8 < length < 1 << 20:
            break
        (version, name) = handlerversion(amiga.readmem(seg + 4, length - 8))
        if version is not None:
            return (version, name)
        seg = amiga.peek32(seg) << 2
    return (None, b"")
def stalenodes(nodes, table, blocksize):
    #What AmigaOS holds that the table does not say, a line a partition: a node whose blocks or DosType differ from its PART's, a node with no PART of its name, and a PART with no node, which the next boot makes unless it is NOMOUNT.
    (out, parts) = ([], {part.name.lower(): part for part in table.partitions if part.count})
    for node in nodes:
        part = parts.get(node["name"].lower())
        if part is None:
            out.append(f"{node['name']}: AmigaOS has it, the table has no partition of that name")
            continue
        (first, end) = (part.first * blocksize, (part.first + part.count) * blocksize)
        dostype = part.env.get("DosType")
        if (node["first"], node["end"]) != (first, end):
            out.append(f"{node['name']}: AmigaOS has bytes {node['first']:#x} to {node['end']:#x}, the table {first:#x} to {end:#x}")
        elif node["dostype"] is not None and dostype is not None and node["dostype"] != dostype:
            out.append(f"{node['name']}: AmigaOS has DosType {dostypename(node['dostype'])}, the table {dostypename(dostype)}")
    names = {node["name"].lower() for node in nodes}
    out += [f"{part.name}: in the table, AmigaOS has no node for it yet" for part in parts.values() if part.name.lower() not in names and not part.nomount]
    return out
class BlockReader(object):
    #A readblock for RDB through a BlockDevice: run blocks at a time into the caller's Amiga buffer, fetched to the host packed in stream (room for packedsize() of a run), the last run kept. Runs start at multiples of run, so a list walked backwards stays in one.
    def __init__(self, bd, snippets, buffer, run, stream):
        (self.bd, self.snippets, self.buffer, self.run, self.stream, self.gayle, self.chs, self.fullsize) = (bd, snippets, buffer, run, stream, bd.backend.gayle, bd.backend.chs, bd.backend.fullsize)
        self.forget()
        return
    def forget(self):
        (self.first, self.data) = (0, b"")
        return
    def __call__(self, block):
        size = self.bd.blocksize
        if not self.first <= block < self.first + len(self.data) // size:
            first = block - block % self.run
            count = min(self.run, self.bd.blocks - first)
            self.bd.read(self.buffer, count * size, first * size)
            (self.first, self.data) = (first, self.snippets.packedreadmem(self.buffer, count * size, self.stream))
        return self.data[(block - self.first) * size:(block - self.first + 1) * size]
class Mounted(object):
    #DOS's devices on one disk while dos.library runs, for whatever moves blocks under them: found by their startup messages, and inhibited meanwhile.
    def __init__(self, snippets, execlib, dosdevice, stuck=None, leftover=(), doslist=None):
        #dosdevice: (exec device name, unit) as DOS's mounts of the disk name it, which is what tells them from another disk's.
        #stuck: the caller's set, which takes each name whose Inhibit a lift did not take back.
        #leftover: the names a dropped link may have left inhibited.
        #doslist: _devicelist()'s.
        (self.snippets, self.execlib, self.dosdevice, self.leftover, self.dosutil, self.inhibited, self.ports) = (snippets, execlib, dosdevice, leftover, None, [], {})
        self.stuck = set() if stuck is None else stuck
        self.doslist = [] if doslist is None else doslist
        return
    def _opendos(self, what):
        (snip, execlib) = (self.snippets, self.execlib)
        #Not open before the strap has started DOS, as at a bootblock's Debug(): nothing is mounted then.
        dosbase = execlib.OldOpenLibrary(snip.getaddrstr("dos.library"))
        if not dosbase:
            return False
        doslib = DosLibrary(debugger=snip.amiga, base=dosbase, execlib=execlib)
        self.dosutil = DosUtils(debugger=snip.amiga, execlib=execlib, doslib=doslib, snippets=snip)
        if self.dosdevice is None:
            raise ValueError(f"dos.library is running: dosdevice=(exec device, unit) must say how DOS's mounts name this disk, for those on {what} to be inhibited")
        return True
    def _mounts(self):
        #(name, unit, first byte, end byte) of each of DOS's devices on this disk's exec device, any unit of it. By their startup messages, not by a PART's name: a second DH0 is mounted under another.
        (amiga, doslib, found) = (self.dosutil.amiga, self.dosutil.doslib, [])
        for entry in _devicelist(self.dosutil, self.doslist):
            if entry["type"] != doslib.DLT_DEVICE:
                continue
            #A handler's Startup may be a number or a string instead, so only a BPTR into memory exec knows is followed.
            fssm = self._bptr(amiga.peek32(entry["node"] + doslib.dn_Startup))
            if not fssm:
                continue
            (unit, device, environ) = struct.unpack(">3I", amiga.readmem(fssm, 12))
            if not self._bptr(device) or not self._bptr(environ) or self.dosutil.bstr(device).rstrip("\0") != self.dosdevice[0]:
                continue
            env = struct.unpack(">11I", amiga.readmem(environ << 2, 44))
            cylinder = env[3] * env[5] * env[1] * 4
            if env[0] >= 10:
                found.append((entry["name"], unit, env[9] * cylinder, (env[10] + 1) * cylinder))
        return found
    def _bptr(self, value):
        return value << 2 if 0 < value < 1 << 30 and self.execlib.TypeOfMem(value << 2) else 0
    def _inhibit(self, names, what):
        if names and not self.execlib.is_process():
            raise DebuggerCallError(f"DOS has {', '.join(names)} mounted on {what}, and only a Process can inhibit a filesystem: refused, as moving blocks under a running one is not safe")
        doslib = self.dosutil.doslib
        for name in names:
            #By the device's own handler port, never its name: see DosUtils.inhibitport().
            if not (port := self._port(name)):
                #A device whose handler will not start has no filesystem to stop, as a partition under a DosType nothing serves. Said aloud all the same.
                print(f"NOTE: DOS's {name}:, mounted on {what}, has no filesystem running and none would start for it, so there is nothing to inhibit.", file=sys.stderr)
                continue
            #One still standing is taken over, not doubled: the filesystem never runs between the two, and 1.3's FFS keeps no count of them.
            if name in self.leftover and self.dosutil.inhibited(port):
                print(f"NOTE: DOS's {name}: was left inhibited by a dropped link, and is let go when this ends.", file=sys.stderr)
            else:
                (answer, error) = self.dosutil.inhibitport(port, doslib.DOSTRUE)
                if not answer:
                    raise IOError(f"DOS's {name}:, mounted on {what}, would not be inhibited: error {error}" + (f" ({doslib.ERRORWORDS[error]})" if error in doslib.ERRORWORDS else ""))
            self.inhibited.append(name)
            self.ports[name] = port
        return
    def _port(self, name):
        #The handler's port as the device's node has it now; a handler not running yet is started by DeviceProc, as an Inhibit by name would start it.
        doslib = self.dosutil.doslib
        entry = next(entry for entry in _devicelist(self.dosutil, self.doslist) if entry["type"] == doslib.DLT_DEVICE and entry["name"] == name)
        port = lambda: self.dosutil.amiga.peek32(entry["node"] + doslib.dol_Task)
        if not port():
            doslib.DeviceProc(self.snippets.getaddrstr(f"{name}:"))
        entry["task"] = port()
        return entry["task"]
    def _release(self):
        #Lifts the Inhibits by the ports they went to, each filesystem reading its disk again; wanted whatever became of the rest.
        #Stuck until answered, so a link that dies here leaves the rest named.
        self.stuck.update(self.inhibited)
        while self.inhibited:
            name = self.inhibited.pop()
            (answer, error) = self.dosutil.inhibitport(self.ports.pop(name), self.dosutil.doslib.DOSFALSE)
            if answer:
                self.stuck.discard(name)
            else:
                words = self.dosutil.doslib.ERRORWORDS.get(error)
                print(f"WARNING: DOS's {name}: did not take back its Inhibit (error {error}{f', {words}' if words else ''}): its filesystem stays stopped.", file=sys.stderr)
        if self.dosutil:
            self.execlib.CloseLibrary(self.dosutil.doslib.base)
            self.dosutil = None
        return
class Port(Mounted):
    #Every one of DOS's devices on an exec device, either unit, inhibited from hold() to close(): before our own driver's first command on a port the OS's shares, which may have stopped mid-request.
    def hold(self):
        if self._opendos("the port"):
            self._inhibit([name for (name, unit, low, high) in self._mounts()], "the port")
        return
    def close(self):
        self._release()
        return
class PartitionDevice(Mounted):
    #One partition as a BlockDevice backend over its disk's own: block n is the disk's first + n, as the filesystem on it numbers them, in requests the PART and the driver both allow. While dos.library runs, every DOS device mounted on those blocks is inhibited from prepare() to close(); not with held, which says a Port holds them already.
    def __init__(self, **kwargs):
        for key in ("disk", "partition"):
            if not key in kwargs:
                raise ValueError(f"PartitionDevice needs {key}")
        (self.disk, self.held) = (kwargs["disk"], kwargs.get("held", False))
        Mounted.__init__(self, self.disk.snippets, self.disk.execlib, kwargs.get("dosdevice"), kwargs.get("stuck"), kwargs.get("leftover", ()), kwargs.get("doslist"))
        self.partition = kwargs["partition"]
        (part, inner) = (self.partition, self.disk.backend)
        if part.count is None or part.first + part.count > self.disk.blocks:
            raise ValueError(f"partition {part.name} has no place on the device's {self.disk.blocks} blocks")
        (self.first, self.blocks, self.blocksize, self.gayle, self.chs, self.fullsize) = (part.first, part.count, self.disk.blocksize, inner.gayle, inner.chs, True)
        self.fsblocksize = part.env["SizeBlock"] * 4 * part.env["SectorPerBlock"]
        (self.maxblocks, self.mask, self.complaints) = (inner.maxblocks, inner.mask, [])
        #A zero counts as not set: AmigaOS's filesystems read one literally, a block a request for MaxTransfer and no caller's buffer for Mask.
        if "MaxTransfer" in part.env:
            if part.env["MaxTransfer"] // self.blocksize:
                self.maxblocks = min(self.maxblocks, part.env["MaxTransfer"] // self.blocksize)
            else:
                self._complain(f"MaxTransfer {part.env['MaxTransfer']}, less than one block: taken as not set, so the driver's own {self.maxblocks} blocks a request")
        if "Mask" in part.env:
            if part.env["Mask"]:
                self.mask &= part.env["Mask"]
            else:
                self._complain(f"Mask 0: taken as not set, so the driver's own {self.mask:#010x}")
        return
    def _complain(self, what):
        self.complaints.append(f"partition {self.partition.name}'s PART has {what}")
        print(f"WARNING: {self.complaints[-1]}.", file=sys.stderr)
        return
    def prepare(self, buffer):
        what = f"partition {self.partition.name}"
        if not self.held and self._opendos("the partition"):
            (start, end) = (self.first * self.blocksize, (self.first + self.blocks) * self.blocksize)
            self._inhibit([name for (name, unit, low, high) in self._mounts() if unit == self.dosdevice[1] and low < end and start < high], what)
        return
    def close(self):
        self._release()
        return
    def readblocks(self, addr, count, block):
        return self.disk.backend.readblocks(addr, count, self.first + block)
    def writeblocks(self, addr, count, block):
        return self.disk.backend.writeblocks(addr, count, self.first + block)
    def flush(self):
        return self.disk.backend.flush()
class DiskDevice(Mounted):
    #The whole disk as a backend over its own BlockDevice: while dos.library runs, every DOS device mounted on its unit is inhibited from prepare() to close(); not with held, which says a Port holds them already.
    def __init__(self, **kwargs):
        if not "disk" in kwargs:
            raise ValueError("DiskDevice needs disk")
        (self.disk, self.held) = (kwargs["disk"], kwargs.get("held", False))
        Mounted.__init__(self, self.disk.snippets, self.disk.execlib, kwargs.get("dosdevice"), kwargs.get("stuck"), kwargs.get("leftover", ()), kwargs.get("doslist"))
        inner = self.disk.backend
        (self.blocks, self.blocksize, self.gayle, self.chs, self.fullsize, self.maxblocks, self.mask) = (self.disk.blocks, self.disk.blocksize, inner.gayle, inner.chs, inner.fullsize, inner.maxblocks, inner.mask)
        return
    def prepare(self, buffer):
        if not self.held and self._opendos("the disk"):
            self._inhibit([name for (name, unit, low, high) in self._mounts() if unit == self.dosdevice[1]], "the disk")
        return
    def close(self):
        self._release()
        return
    def readblocks(self, addr, count, block):
        return self.disk.backend.readblocks(addr, count, block)
    def writeblocks(self, addr, count, block):
        return self.disk.backend.writeblocks(addr, count, block)
    def flush(self):
        return self.disk.backend.flush()
def _put(reader, plan, extents, dosdevice, stuck=None, held=(), doslist=None):
    #Writes plan's (block, bytes) in order through reader's disk, each read back. While dos.library runs, DOS's devices on the disk are inhibited for it, and one whose blocks are not among extents, the partitions the disk is about to have, is a refusal: its filesystem would go on writing where the table no longer puts it.
    (bd, dos) = (reader.bd, Mounted(reader.bd.snippets, reader.bd.execlib, dosdevice, stuck, doslist=doslist))
    try:
        if dos._opendos("the disk"):
            #Our own driver beside a running one shares the port with it, the other unit's requests included.
            direct = not hasattr(bd.backend, "ioreqaddr")
            mounts = [mount for mount in dos._mounts() if direct or mount[1] == dosdevice[1]]
            stranded = [name for (name, unit, low, high) in mounts if unit == dosdevice[1] and (low, high) not in extents]
            if stranded:
                raise ValueError(f"DOS has {', '.join(stranded)} mounted on blocks the table to be written gives to no partition as they are: write it before DOS has started, or with them unmounted")
            #Not one the caller holds already: its handler says BUSY all along, which an Inhibit and its lift each wait out.
            dos._inhibit([mount[0] for mount in mounts if mount[0] not in held], "the disk")
        for (block, data) in plan:
            reader.snippets.verifiedwritemem(reader.buffer, data)
            bd.writeblocks(reader.buffer, 1, block)
    finally:
        dos._release()
        reader.forget()
    return [block for (block, data) in plan]
def commit(table, backup, dosdevice=None, force=False, about=None, stuck=None, held=(), doslist=None):
    #An edited table onto the disk it was read from through a BlockReader. Refused with a problem in it, unless force has it written all the same. Before any write the disk's blocks from 0 to the last one either table uses go to the host file backup, which restore() puts back. Returns the blocks written.
    #What reading the table found counts as much as check()'s problems: a broken chain's blocks look free to _free().
    problems = table.faults + table.check()[0]
    if problems and not force:
        raise ValueError("a table with these in it is not written without force: " + "; ".join(problems))
    for problem in problems:
        print(f"WARNING: forced, the table is written with this in it: {problem}.", file=sys.stderr)
    (reader, size) = (table.read, table.blocksize)
    reader.forget()
    plan = table.changes()
    if not plan:
        return []
    before = RDB(reader, table.blocks, size)
    top = max(list(before.inuse) + list(table.inuse) + [table.rdsk.highrdskblock])
    with open(backup, "wb") as saved:
        saved.write(b"".join(reader(n) for n in range(top + 1)))
        saved.flush()
        os.fsync(saved.fileno())
    #The way back on the disk, its sidecar too where about is given, before the first block of the new table goes out.
    if about is not None:
        sidecar(backup, dict(about, first=0, last=top))
    else:
        syncdir(backup)
    written = _put(reader, plan, {(part.first * size, (part.first + part.count) * size) for part in table.partitions if part.count}, dosdevice, stuck, held, doslist)
    left = [block for (block, data) in table.changes()]
    if left:
        raise IOError(f"written, and blocks {left} do not read back as the table has them")
    return written
def restoreplan(reader, image):
    #A backup image's table, and the blocks to write: the image's that the disk holds otherwise, the highest first so the RDSK comes last; then zeros, where the image has zeros and past the image where the disk's table now reaches, once nothing on the disk leads to them.
    (size, count) = (reader.bd.blocksize, len(image) // reader.bd.blocksize)
    old = RDB(lambda n: image[n * size:(n + 1) * size].ljust(size, b"\0"), reader.bd.blocks, size)
    now = RDB(reader, reader.bd.blocks, size)
    (empty, plan, clear) = (bytes(size), [], [])
    for n in reversed(range(count)):
        data = image[n * size:(n + 1) * size]
        if reader(n) != data:
            (clear if data == empty else plan).append((n, data))
    past = [(n, empty) for n in sorted(set(now.inuse) - set(old.inuse)) if n >= count and reader(n) != empty]
    return (old, plan + sorted(clear) + past)
def restore(reader, backup, dosdevice=None, stuck=None, held=(), doslist=None):
    #A commit's backup back onto the disk, in restoreplan()'s order. Returns the blocks written.
    reader.forget()
    (old, plan) = restoreplan(reader, open(backup, "rb").read())
    size = reader.bd.blocksize
    return _put(reader, plan, {(part.first * size, (part.first + part.count) * size) for part in old.partitions if part.count}, dosdevice, stuck, held, doslist)
def sidecar(path, about):
    #The JSON beside a backup or an image: about, with the image's SHA-256; never over an existing one. On the disk with its directory before it returns, as the restore point for a write that follows.
    digest = sha256(path)
    with open(path + ".json", "x") as out:
        json.dump(dict(about, sha256=digest), out, indent=1, sort_keys=True)
        out.flush()
        os.fsync(out.fileno())
    syncdir(path)
    return path + ".json"
def syncdir(path):
    #The directory a file was made in, so its name survives a power cut too; Windows opens no directory for that.
    if sys.platform != "win32":
        fd = os.open(os.path.dirname(os.path.abspath(path)), os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
class Disk(object):
    def __init__(self, session, device="scsi.device", unit=0, gayle=False, route="device", mode64=None, verifyreads=False, probe=True, statefile=None):
        #statefile: the state file of the read or write to come, for the Inhibits it names where an earlier run left one.
        (self.amiga, self.execlib, self.snip) = (session.amiga, session.execlib, session.snip)
        (self.device, self.unit, self.gayle, self.route, self.mode64, self.verifyreads, self.probe) = (device, unit, gayle, route, mode64, verifyreads, probe)
        (self.buffers, self.port, self.io, self.opened, self.table, self.hold, self.handlers, self.stuck, self.leftover, self.statefile, self.doslist) = ([], None, None, False, None, None, {}, set(), leftinhibited(statefile, device, unit), None, [])
        try:
            #The scratch is also where a chunk is packed for the line, between BlockDevice's own uses of it.
            (self.scratch, self.data) = (self._alloc(packedsize(BUFFERSIZE)), self._alloc(BUFFERSIZE))
            if gayle:
                #Our own driver shares Gayle's port with the OS's: DOS's devices through that one, on either unit, are inhibited before our first command and until close().
                self.hold = Port(self.snip, self.execlib, (device, unit), self.stuck, self.leftover, self.doslist)
                self.hold.hold()
                backend = GayleIDE(debugger=self.amiga, snippets=self.snip).device(unit)
            else:
                self.port = self.execlib.createmsgport()
                self.io = self.execlib.createiorequest(self.port)
                if err := self.execlib.OpenDevice(self.snip.getaddrstr(device), unit, self.io, 0):
                    raise IOError(f"{device} unit {unit} did not open: error {err}")
                self.opened = True
                backend = SCSIDevice(debugger=self.amiga, execlib=self.execlib, ioreqaddr=self.io, route=route, cmdbuffer=self._alloc(CMDBUFFERSIZE) if route == "scsi" else None, mode64=mode64, probe=probe)
            self.bd = BlockDevice(backend=backend, snippets=self.snip, execlib=self.execlib, scratch=self.scratch, scratchsize=BUFFERSIZE, verifyreads=verifyreads)
        except BaseException:
            self.close()
            raise
        return
    def __enter__(self):
        return self
    def __exit__(self, *exc):
        self.close()
        #A filesystem left stopped fails the command: said last, and not over an error already on its way out.
        if self.stuck and not exc[0]:
            raise IOError(f"DOS's {', '.join(name + ':' for name in sorted(self.stuck))} {'is' if len(self.stuck) == 1 else 'are'} still inhibited: the lift was refused")
        return False
    def _alloc(self, length, kind=0):
        addr = self.execlib.AllocMem(length, self.execlib.MEMF_PUBLIC | kind)
        if not addr:
            raise MemoryError(f"no {length} bytes on the Amiga for a buffer")
        self.buffers.append((addr, length))
        return addr
    def describe(self):
        (bd, backend) = (self.bd, self.bd.backend)
        extent = f"{bd.blocks} blocks of {bd.blocksize} bytes ({size(bd.blocks, bd.blocksize)})"
        if self.gayle:
            return f"Gayle's IDE port, unit {self.unit}: {backend.model}, {extent}, through our own driver" + (f", DOS's {', '.join(name + ':' for name in self.hold.inhibited)} inhibited meanwhile" if self.hold.inhibited else "")
        library = self.amiga.peek32(self.io + 0x14)
        version = f"{self.amiga.peek16(library + 20)}.{self.amiga.peek16(library + 22)}"
        if self.route == "scsi":
            how = "HD_SCSICMD's READ(10) and WRITE(10)"
        else:
            how = {"td64": "its own commands, TD64 past 4 GB", "nsd": "its own commands, NSD past 4 GB", False: "its own commands, with neither TD64 nor NSD, so within the first 4 GB", None: "its own commands, the disk being within 4 GB" if bd.blocks * bd.blocksize <= 1 << 32 else "its own commands, neither TD64 nor NSD asked about"}[backend.can64]
        reach = "" if backend.fullsize else ", as far as the driver says it reaches"
        return f"{self.device} {version} unit {self.unit}: {extent}{reach}, through {how}"
    def commands(self):
        #What the disk answers, whatever the route: on Gayle our own code's addressing, from IDENTIFY; through a driver, NSD's query, which is made to be asked, TD64 where NSD does not say and --mode64 did not, and HD_SCSICMD by INQUIRY and READ CAPACITY.
        backend = self.bd.backend
        if self.gayle:
            return {"chs": True, "lba28": backend.lba, "lba48": backend.lba48}
        nsd = backend.nsdcommands(self.data)
        td64 = backend.TD_READ64 in nsd if nsd is not None else backend.has_td64() if self.mode64 is None else None
        return {"nsd": nsd, "td64": td64, "inquiry": backend.inquiry(self.data), "capacity": backend.capacity(self.data)}
    def reach(self, commands=None):
        #The byte each way stops at, within the disk: Gayle by IDENTIFY's addressing, the device route at 4 GiB without TD64 or NSD, the scsi route at READ(10)'s 32-bit block numbers. commands stands in where prepare() did not ask about 64-bit commands.
        (bd, backend) = (self.bd, self.bd.backend)
        disk = bd.blocks * bd.blocksize
        if self.gayle:
            return {"gayle": disk}
        can64 = backend.can64 or bool(commands and (commands["td64"] or commands["nsd"] and backend.NSCMD_TD_READ64 in commands["nsd"]))
        return {"device": disk if can64 else min(disk, 1 << 32), "scsi": min(disk, (1 << 32) * bd.blocksize)}
    def checkreach(self, end, what):
        #Before anything moves: end, a byte offset into the disk, within what the way chosen reaches, else refused, naming the way that would reach it.
        reach = self.reach()
        way = "gayle" if self.gayle else self.route
        if end <= reach[way]:
            return
        if way == "device" and end > 1 << 32 and self.bd.backend.can64 is None and not self.probe:
            raise IOError(f"{what} ends {end:#x} bytes into the disk, past 4 GB, and --no-probe leaves {self.device} unasked whether it has TD64 or NSD: --mode64 names the one it has")
        if way == "device" and end > 1 << 32 and not self.bd.backend.can64:
            raise IOError(f"{what} ends {end:#x} bytes into the disk, past 4 GB, and {self.device} has neither TD64 nor NSD to reach that: --route scsi reaches it through HD_SCSICMD")
        others = [f"--route {other}" for other in ("device", "scsi") if other != way and end <= reach.get(other, 0)]
        raise IOError(f"{what} ends {end:#x} bytes into the disk, past the {reach[way]:#x} {'our Gayle code' if self.gayle else f'the {way} route'} reaches" + (f": {' or '.join(others)} reaches it" if others else ""))
    def identity(self, commands=None):
        #What the disk says of itself, with no command sent: IDENTIFY's words on Gayle, what prepare() found through a driver, and INQUIRY's answer from commands where given.
        backend = self.bd.backend
        if self.gayle:
            return {"model": backend.model, "serial": backend.serial, "firmware": backend.firmware, "chs": backend.geometry, "lba28": backend.lba28blocks if backend.lba else None, "lba48": backend.lba48blocks if backend.lba48 else None}
        return {"interface": backend.interface, "chs": backend.chs, "inquiry": commands and commands["inquiry"]}
    def held(self):
        #The names --gayle's hold keeps inhibited until close().
        return self.hold.inhibited if self.hold else []
    def nodes(self):
        #This disk's partitions as AmigaOS holds them, from disks(), each DOS device whose handler answers ACTION_DISK_INFO with BUSY marked inhibited: an Inhibit a dropped link left behind looks so. Those this command's own hold inhibited are left unasked.
        found = disks(self, self.doslist).get((self.device, self.unit), {"partitions": []})["partitions"]
        held = self.held()
        asked = [part for part in found if part["port"] and part["name"] not in held]
        if asked:
            dosbase = self.execlib.OldOpenLibrary(self.snip.getaddrstr("dos.library"))
            dosutil = DosUtils(debugger=self.amiga, execlib=self.execlib, doslib=DosLibrary(debugger=self.amiga, base=dosbase, execlib=self.execlib), snippets=self.snip)
            (reply, info) = (self.execlib.createmsgport(), self.execlib.AllocMem(dosutil.doslib.id_sizeof, self.execlib.MEMF_PUBLIC | self.execlib.MEMF_CLEAR))
            try:
                for part in asked:
                    self.amiga.poke32(info + dosutil.doslib.id_DiskType, 0)
                    dosutil.sendpacket(reply, part["port"], dosutil.doslib.ACTION_DISK_INFO, info >> 2)
                    part["inhibited"] = self.amiga.peek32(info + dosutil.doslib.id_DiskType) == dosutil.doslib.ID_BUSY
            finally:
                self.execlib.FreeMem(info, dosutil.doslib.id_sizeof)
                self.execlib.deletemsgport(reply)
                self.execlib.CloseLibrary(dosbase)
        for part in found:
            part["held"] = part["name"] in held
        return found
    def about(self, command=None):
        #What a sidecar says of this disk, for restore to tell it from another.
        inquiry = None if self.gayle or not self.probe else self.bd.backend.inquiry(self.data)
        return {"describe": self.describe(), "device": self.device, "unit": self.unit, "gayle": self.gayle, "route": self.route, "probe": self.probe, "blocks": self.bd.blocks, "blocksize": self.bd.blocksize, "identity": self.identity({"inquiry": inquiry}), "exec": self.execlib.version, "time": time.strftime("%Y-%m-%dT%H:%M:%S"), "command": command}
    def backupname(self):
        return f"rdb-{'gayle' if self.gayle else self.device}-{self.unit}-{time.strftime('%Y%m%d-%H%M%S')}.img"
    def backup(self, path=None, top=None, command=None):
        #The RDB's blocks, 0 to the highest the table uses or top, into path or a name of its own, with the sidecar; never over an existing file. Returns the path.
        table = self.rdb()
        if top is None:
            top = max(list(table.inuse) + [table.rdsk.highrdskblock]) if table.rdsk else LOCATIONLIMIT - 1
        path = path or self.backupname()
        reader = table.read
        reader.forget()
        data = b"".join(reader(n) for n in range(top + 1))
        with open(path, "xb") as saved:
            saved.write(data)
            saved.flush()
            os.fsync(saved.fileno())
        sidecar(path, dict(self.about(command), first=0, last=top))
        return path
    def commit(self, table, force=False, backup=None, command=None):
        #commit() with this disk's DOS device, its backup at backup or a name of its own that no file has yet, with the sidecar. Returns (backup, blocks written).
        path = backup or self.backupname()
        if os.path.exists(path) or os.path.exists(path + ".json"):
            raise IOError(f"{path} exists, and a backup never goes over another: --backup names another")
        return (path, commit(table, path, (self.device, self.unit), force, self.about(command), self.stuck, self.held(), self.doslist))
    def restoreplan(self, path):
        #What restoring a backup would do: (the image's table, the blocks to write, what refuses it unless forced).
        image = open(path, "rb").read()
        refusals = []
        try:
            with open(path + ".json") as f:
                found = json.load(f) or {}
        except FileNotFoundError:
            refusals.append("it has no sidecar, so nothing says which disk it is of")
        else:
            if hashlib.sha256(image).hexdigest() != found.get("sha256"):
                refusals.append("its SHA-256 is not the one its sidecar holds: the file is damaged or another")
            if found.get("blocksize") != self.bd.blocksize:
                refusals.append(f"its blocks are of {found.get('blocksize')} bytes, this disk's of {self.bd.blocksize}")
            if bool(found.get("gayle")) != self.gayle:
                refusals.append(f"it was made {'without' if self.gayle else 'with'} --gayle, which names a disk differently, so nothing says it is of this one")
            else:
                here = json.loads(json.dumps(self.about()["identity"]))
                if not self.gayle and not (self.probe and found.get("probe", True)):
                    refusals.append("a driver's disk goes unasked for its identity under --no-probe, so nothing tells this one from the backup's")
                elif found.get("identity") != here:
                    refusals.append(f"its disk was {found.get('identity')}, this one is {here}")
                elif found.get("route") == self.route and found.get("blocks") != self.bd.blocks:
                    refusals.append(f"its disk had {found.get('blocks')} blocks, this one {self.bd.blocks}")
        reader = self.rdb().read
        reader.forget()
        (old, plan) = restoreplan(reader, image)
        problems = old.faults + old.check()[0]
        if problems:
            refusals.append("the table in it has problems: " + "; ".join(problems))
        return (old, plan, refusals)
    def restore(self, path, force=False, backup=None, command=None):
        #A backup written back, after the checks restoreplan() makes, refused unless force, and after a backup of what the disk holds now, at backup or a name of its own that no file has yet. Returns (that backup, blocks written).
        if backup and (os.path.exists(backup) or os.path.exists(backup + ".json")):
            raise IOError(f"{backup} exists, and a backup never goes over another: --backup names another")
        (old, plan, refusals) = self.restoreplan(path)
        if refusals and not force:
            raise ValueError("not restored: " + "; ".join(refusals) + "; --force restores it all the same")
        for refusal in refusals:
            print(f"WARNING: forced, restored all the same: {refusal}.", file=sys.stderr)
        table = self.rdb()
        top = max(os.path.getsize(path) // self.bd.blocksize - 1, max(list(table.inuse) + [table.rdsk.highrdskblock]) if table.rdsk else LOCATIONLIMIT - 1)
        saved = self.backup(backup, top=top, command=command)
        return (saved, restore(table.read, path, (self.device, self.unit), self.stuck, self.held(), self.doslist))
    def rebootnote(self, table, nodes):
        #After a table write: AmigaOS reads the table only at its boot, so whatever it holds now that the table no longer says, a line each. nodes: nodes() from before the write, which moves none of them.
        dosbase = self.execlib.OldOpenLibrary(self.snip.getaddrstr("dos.library"))
        if dosbase:
            self.execlib.CloseLibrary(dosbase)
        note = "AmigaOS reads the table only at boot: reboot (amigadebug reboot); " + ("DOS keeps the old partitions until then" if dosbase else "booting on from this park mounts the OLD layout")
        return [note] + [f"  {line}" for line in stalenodes(nodes, table, self.bd.blocksize)]
    def rdb(self):
        if self.table is None:
            self.table = RDB(BlockReader(self.bd, self.snip, self.data, BUFFERSIZE // self.bd.blocksize, self.scratch), self.bd.blocks, self.bd.blocksize)
        return self.table
    def export(self, partition=None, whole=False, end=None):
        #end: the byte inside the export an operation stops at, for the reach check, which is the whole export's without it.
        #DOS's mounts of this disk are found by the exec device and unit they name: the OS driver's, also where ours drives Gayle's port; at a park there are none.
        dosdevice = (self.device, self.unit)
        if whole:
            (name, inner) = ("disk", DiskDevice(disk=self.bd, dosdevice=dosdevice, held=self.gayle, stuck=self.stuck, leftover=self.leftover, doslist=self.doslist))
            first = 0
        else:
            table = self.rdb()
            found = [p for p in table.partitions if p.name.lower() == partition.lower()]
            if not found:
                raise IOError(f"the RDB has no partition {partition}: it has {', '.join(p.name for p in table.partitions) or 'none'}" + ("" if table.rdsk else f" ({'; '.join(table.problems)})"))
            inner = PartitionDevice(disk=self.bd, partition=found[0], dosdevice=dosdevice, held=self.gayle, stuck=self.stuck, leftover=self.leftover, doslist=self.doslist)
            (name, first) = (found[0].name, inner.first)
        #Refused here, before the first transfer, rather than half way through by SCSIDevice.
        self.checkreach(first * self.bd.blocksize + (inner.blocks * self.bd.blocksize if end is None else end), "the disk" if whole else name if end is None else f"the range of {name}")
        (scratch, data) = (self.scratch, self.data)
        try:
            #A 24-bit controller's Mask leaves out fast memory above 16 MB, where ours may lie, but never chip memory.
            if not all(reaches(inner.mask, addr, BUFFERSIZE) for addr in (scratch, data)):
                (scratch, data) = (self._alloc(packedsize(BUFFERSIZE), self.execlib.MEMF_CHIP), self._alloc(BUFFERSIZE, self.execlib.MEMF_CHIP))
            bd = BlockDevice(backend=inner, snippets=self.snip, execlib=self.execlib, scratch=scratch, scratchsize=BUFFERSIZE, verifyreads=self.verifyreads)
        except BaseException:
            inner.close()
            raise
        export = Export(inner, bd, name, self.snip, data, BUFFERSIZE, scratch)
        export.inhibited += self.held()
        #Every one still standing was taken over on the way here.
        self.leftover = []
        return export
    def formatplan(self, part, volume=None):
        #How a partition would be formatted, as (way, its DOS device or None, what refuses it unless forced or None): "handler", by dos.library 37's Format(), its own handler writing the volume; "ndos" under 1.3, the placeholder FFS 34.85 needs to start, 1.3's own Format then making the volume. Refused outright where neither can be.
        node = next((p for p in self.nodes() if p["dos"] and p["name"].lower() == part.name.lower()), None)
        if self.execlib.version < 36:
            return ("ndos", node, self.formatrisk(part, node))
        if self.gayle:
            raise ValueError(f"from 2.0 on a partition is formatted by its own handler, through {self.device}: leave --gayle out")
        dosbase = self.execlib.OldOpenLibrary(self.snip.getaddrstr("dos.library"))
        if not dosbase:
            raise ValueError(f"no handler runs at a park, and from 2.0 on a partition is formatted by its own: boot on, then format {part.name} through DOS")
        version = self.amiga.peek16(dosbase + 20)
        self.execlib.CloseLibrary(dosbase)
        if version < 37:
            raise ValueError(f"dos.library {version}'s Format() takes the volume name as it stands where a BSTR is wanted: 37 is the first that formats")
        if not node:
            raise ValueError(f"DOS has no device for {part.name}: a partition new in the table reaches DOS only after a reboot")
        (first, end) = (part.first * self.bd.blocksize, (part.first + part.count) * self.bd.blocksize)
        if (node["first"], node["end"]) != (first, end):
            raise ValueError(f"DOS's {node['name']}: is bytes {node['first']:#x} to {node['end']:#x} of the disk, the table's {first:#x} to {end:#x}: DOS takes the table's only after a reboot")
        if not volume:
            raise ValueError(f"from 2.0 on, a volume name is needed to format {part.name}")
        return ("handler", node, self.formatrisk(part, node))
    def formatrisk(self, part, node):
        found = self.risks(part, node)
        return self.riskline(part, found) if found else None
    def fsentries(self):
        if "resource" not in self.handlers:
            self.handlers["resource"] = fsentries(self.amiga, self.execlib, self.snip)
        return self.handlers["resource"]
    def romfs(self):
        #The ROM's filesystem, (version, how): what serves a DOS device naming no code of its own, by its resident's ID string, as "fs 40.1 (15.2.93)".
        if "rom" not in self.handlers:
            versions = [int(found.group(1)) << 16 | int(found.group(2)) if (found := re.search(rb"(\d+)\.(\d+)", r["idstring"] or b"")) else r["version"] << 16 for r in ExecUtils(debugger=self.amiga, execlib=self.execlib, snippets=self.snip).residents() if r["name"] == b"filesystem"]
            self.handlers["rom"] = (max(versions, default=None), "the ROM's")
        return self.handlers["rom"]
    def handler(self, node):
        #The handler a DOS device runs, (version, how): FileSystem.resource's entry for its own seglist, else the $VER: in that seglist's code, else the ROM's filesystem; a MountList's FileSystem shows only by its seglist. None for one named but not loaded yet.
        seglist = self.amiga.peek32(node["devnode"] + DosLibrary.dn_SegList)
        if seglist:
            versions = [version for (dostype, version, segs) in self.fsentries() if segs == seglist]
            if versions:
                return (max(versions), "FileSystem.resource's for its seglist")
            if seglist not in self.handlers:
                self.handlers[seglist] = segversion(self.amiga, seglist)
            (version, name) = self.handlers[seglist]
            if version is not None:
                return (version, f"{name.decode('latin-1')} in its own seglist")
        elif self.amiga.peek32(node["devnode"] + DosLibrary.dol_Handler):
            return (None, "its handler named but not loaded yet")
        return self.romfs()
    def servedby(self, part, node, table=None):
        #(version, how) of the FFS serving a partition: its DOS device's own where it has one, else what a boot gives it, the newest of FileSystem.resource's for its DosType, the RDB's own and the ROM's filesystem.
        if node:
            return self.handler(node)
        dostype = part.env.get("DosType")
        found = [(version, "FileSystem.resource's") for (kind, version, segs) in self.fsentries() if kind == dostype]
        found += [(fs.version, "the RDB's") for fs in (table.filesystems if table else []) if fs.dostype == dostype]
        if (rom := self.romfs())[0] is not None:
            found.append(rom)
        return max(found, key=lambda entry: entry[0]) if found else (None, "")
    def risks(self, part, node, table=None):
        #What makes a partition unsafe for its handler, (known, why, kind), known False where the driver or the handler went unasked. Past 4 GB a handler or driver without 64-bit offsets writes at 4 GB lower: in fs-uae 3.1's FFS put a root into another partition so, and DOS then showed the volume as sound. Commodore's FFS, before 43, is not made for partitions over 2 GB either.
        bs = self.bd.blocksize
        (big, far) = (part.count * bs > 1 << 31, (part.first + part.count) * bs > 1 << 32)
        dostype = node["dostype"] if node else part.env.get("DosType")
        ffs = dostype is not None and dostype & -8 == 0x444f5300
        if not far and not (big and ffs):
            return []
        if self.execlib.version < 36:
            return [(True, "1.3's handlers keep to 32-bit offsets, and its FFS to 2 GB", "1.3")]
        (found, backend) = ([], self.bd.backend)
        if far:
            if self.gayle:
                found.append((False, f"with --gayle {self.device} is not asked whether it has TD64 or NSD", "gayle"))
            elif backend.can64 is None and not self.probe:
                found.append((False, f"--no-probe leaves {self.device} unasked whether it has TD64 or NSD", "noprobe"))
            elif not (backend.can64 if backend.can64 is not None else backend.detect64(self.data)):
                found.append((True, f"{self.device} has neither TD64 nor NSD", "driver"))
        if ffs:
            (version, how) = self.servedby(part, node, table)
            if version is None:
                if far:
                    found.append((False, f"nothing tells which FFS serves {dostypename(dostype)}" + (f": {how}" if how else ""), "unknownffs"))
            elif version < 43 << 16:
                found.append((True, f"its FFS is Commodore's {version >> 16}.{version & 0xffff}, {how}, not made for partitions over 2 GB or past 4 GB", "cbm"))
            elif version < 45 << 16 and far:
                found.append((True, f"its FFS, {version >> 16}.{version & 0xffff}, {how}, is not known to reach past 4 GB, 45 (3.9's) being the first that does here", "ffs43"))
        return found
    def riskline(self, part, found):
        bs = self.bd.blocksize
        end = (part.first + part.count) * bs
        where = [f"{size(part.count, bs)}, over 2 GB" if part.count * bs > 1 << 31 else "", f"ends {end:#x} bytes into the disk, past 4 GB" if end > 1 << 32 else ""]
        return f"{part.name}: {' and '.join(word for word in where if word)}; " + "; ".join(why for (known, why, kind) in found) + (": past 4 GB what it writes would land 4 GB lower, over whatever lies there" if end > 1 << 32 else "")
    def dangers(self, table, nodes=None):
        #The known risks alone, (key, line) a partition: a driver or handler left unasked is format's to refuse, not something to shout about. The key is its place, DosType and the kinds of its risks, not its name nor how its FFS was found, which a rename changes for a mounted one, so an edit tells the dangers it makes from those already there.
        mounted = {node["name"].lower(): node for node in (self.nodes() if nodes is None else nodes) if node["dos"]}
        out = []
        for part in [p for p in table.partitions if p.count]:
            if (known := [finding for finding in self.risks(part, mounted.get(part.name.lower()), table) if finding[0]]):
                out.append(((part.first, part.count, part.env.get("DosType"), tuple(sorted(kind for (k, why, kind) in known))), self.riskline(part, known)))
        return out
    def format(self, part, volume=None, dostype=None, force=False):
        #formatplan()'s way: the NDOS placeholder written into the partition's first block, or its DOS device inhibited by its handler's port, Format() asked of it, and the Inhibit lifted. Returns what was done, a line each.
        (way, node, problem) = self.formatplan(part, volume)
        if problem and not force:
            raise ValueError(f"{problem}: --force formats it all the same")
        if problem:
            print(f"WARNING: forced, formatted all the same: {problem}.", file=sys.stderr)
        if way == "ndos":
            export = self.export(partition=part.name, end=self.bd.blocksize)
            try:
                export.write(0, b"NDOS" + bytes(self.bd.blocksize - 4))
            finally:
                export.close()
            return [f"{part.name}: NDOS written into its first block, so FFS 34.85 starts on it; 1.3's own Format makes the volume"]
        dostype = dostype if dostype is not None else part.env.get("DosType", node["dostype"])
        mounted = Mounted(self.snip, self.execlib, (self.device, self.unit), self.stuck, doslist=self.doslist)
        try:
            mounted._opendos(part.name)
            if node["name"] not in self.held():
                mounted._inhibit([node["name"]], part.name)
            doslib = mounted.dosutil.doslib
            if not doslib.Format(self.snip.getaddrstr(f"{node['name']}:"), self.snip.getaddrstr(volume), dostype):
                error = doslib.IoErr()
                raise IOError(f"{node['name']}:'s handler would not format it: error {error}" + (f" ({doslib.ERRORWORDS[error]})" if error in doslib.ERRORWORDS else ""))
        finally:
            mounted._release()
        return [f"{node['name']}: formatted by its own handler as {dostypename(dostype)}, volume {volume}"]
    def span(self, partition=None, whole=False):
        #(name, first block on the disk, blocks) of what export() would give, from the table, nothing opened or inhibited.
        if whole:
            return ("disk", 0, self.bd.blocks)
        found = [p for p in self.rdb().partitions if p.name.lower() == partition.lower() and p.count]
        if not found:
            raise IOError(f"the RDB has no partition {partition}: it has {', '.join(p.name for p in self.rdb().partitions) or 'none'}")
        return (found[0].name, found[0].first, found[0].count)
    def close(self):
        if self.opened:
            self.execlib.CloseDevice(self.io)
            self.opened = False
        if self.io:
            self.execlib.deleteiorequest(self.io)
            self.io = None
        if self.port:
            self.execlib.deletemsgport(self.port)
            self.port = None
        while self.buffers:
            (addr, length) = self.buffers.pop()
            self.execlib.FreeMem(addr, length)
        if self.hold:
            self.hold.close()
            self.hold = None
        if self.statefile and os.path.exists(self.statefile):
            released(self.statefile, self.stuck.union(self.leftover))
        return
STATUSES = "?*/-+"
class BlockMap(object):
    #An image's blocks as GNU ddrescue's mapfile keeps them: runs of (first, count, status), status ? not tried, * failed and not split, / failed and not retried, - bad, + done.
    def __init__(self, count, runs=None):
        self.runs = [list(run) for run in runs] if runs else [[0, count, "?"]]
        self.count = count
    def set(self, first, count, status):
        out = []
        for (start, length, was) in self.runs:
            end = start + length
            if end <= first or start >= first + count:
                out.append([start, length, was])
                continue
            if start < first:
                out.append([start, first - start, was])
            if end > first + count:
                out.append([first + count, end - first - count, was])
        out.append([first, count, status])
        out.sort()
        merged = []
        for run in out:
            if merged and merged[-1][2] == run[2] and merged[-1][0] + merged[-1][1] == run[0]:
                merged[-1][1] += run[1]
            else:
                merged.append(run)
        self.runs = merged
    def of(self, status):
        return [(start, length) for (start, length, was) in self.runs if was == status]
    def counts(self):
        return {status: sum(length for (start, length) in self.of(status)) for status in STATUSES}
def sha256(path):
    #A file's SHA-256 a megabyte at a time: an image may be a disk's worth.
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        while (data := f.read(1 << 20)):
            digest.update(data)
    return digest.hexdigest()
def leftinhibited(statefile, device, unit):
    #The Inhibits an earlier run on this disk names in its state file, none without one.
    if not statefile or not os.path.exists(statefile):
        return []
    with open(statefile) as f:
        was = json.load(f)
    return was.get("inhibited", []) if (was.get("device"), was.get("unit")) == (device, unit) else []
def samerun(was, state, *more):
    #Whether the run a state file holds was of this one's disk, place and file.
    mine = json.loads(json.dumps({key: state[key] for key in ("device", "unit", "identity", "blocksize", "export", "start", "first", "count") + more}))
    return {key: was.get(key) for key in mine} == mine
def released(statefile, stuck=()):
    #After a Disk's last lift: the state names the Inhibits still held, none unless a lift was refused or the run ended before its export. A dropped link never gets here, so the next run finds them all named.
    with open(statefile) as f:
        state = json.load(f)
    #A finished write's goes, or the same command would find nothing left to write.
    if state.get("done") == state["count"] and not stuck:
        os.remove(statefile)
        return
    state["inhibited"] = sorted(stuck)
    _checkpoint(statefile, state)
def _checkpoint(path, state):
    #Written beside, synced, then renamed over: a crash or a power cut leaves the old sidecar or the new one, never half of one.
    with open(path + ".tmp", "w") as out:
        json.dump(state, out, indent=1, sort_keys=True)
        out.flush()
        os.fsync(out.fileno())
    os.replace(path + ".tmp", path)
def readstate(disk, path, name, start, first, count, command=None):
    #A read's state, made before its export: new, or gone on with from the path.json an unfinished run of the same left. start: the export's first block on the disk.
    sidecar = path + ".json"
    state = dict(disk.about(command), export=name, start=start, first=first, count=count)
    if os.path.exists(sidecar):
        with open(sidecar) as f:
            was = json.load(f)
        if not samerun(was, state) or not os.path.exists(path) or os.path.getsize(path) != count * state["blocksize"]:
            raise ValueError(f"{sidecar} is of another read, or its image is gone or cut short: another DESTINATION is the way")
        #One that died after its last block still has its Inhibits to lift.
        if "sha256" in was and not was["inhibited"]:
            raise ValueError(f"{path} was read to its end on {was['time'].replace('T', ' ')}" + (f", {was['counts']['-']} of its blocks bad" if was["counts"]["-"] else "") + ": another DESTINATION reads it again")
        state.update(map=was["map"], counts=was["counts"])
    disk.statefile = sidecar
    return state
def readimage(export, path, state, retries=0, checkpoint=30, progress=None):
    #After GNU ddrescue: chunks copied, a failed one marked and passed, failed chunks split block by block, failed blocks retried; path.json holds the map at every checkpoint, so the same read again goes on from it.
    (size, sidecar, first, count) = (export.bd.blocksize, path + ".json", state["first"], state["count"])
    blocks = BlockMap(count, state.get("map"))
    if "map" not in state:
        with open(path, "xb") as image:
            image.truncate(count * size)
    state["inhibited"] = list(export.inhibited)
    last = [time.time()]
    def save(force=False):
        if force or time.time() - last[0] >= checkpoint:
            #The image on the disk before the map that counts its blocks done; fsync is the file's, whichever handle asks, and Windows wants one that may write.
            with open(path, "r+b") as image:
                os.fsync(image.fileno())
            state.update(map=blocks.runs, counts=blocks.counts())
            _checkpoint(sidecar, state)
            last[0] = time.time()
            if progress:
                progress(blocks)
    def attempt(image, start, length):
        try:
            data = export.read((first + start) * size, length * size)
        except DebuggerLinkError:
            raise
        except IOError:
            return False
        #Zeros are left as holes, but not over what a run cut off before its checkpoint wrote there.
        image.seek(start * size)
        if any(data) or any(image.read(length * size)):
            image.seek(start * size)
            image.write(data)
            #Out of the buffer before the map counts it done: a host killed outright loses what the buffer holds.
            image.flush()
        return True
    try:
        with open(path, "r+b") as image:
            chunk = BUFFERSIZE // size
            for (start, length) in blocks.of("?"):
                for at in range(start, start + length, chunk):
                    n = min(chunk, start + length - at)
                    blocks.set(at, n, "+" if attempt(image, at, n) else "*")
                    save()
            save(True)
            for (start, length) in blocks.of("*"):
                for at in range(start, start + length):
                    blocks.set(at, 1, "+" if attempt(image, at, 1) else "/")
                    save()
            save(True)
            for (start, length) in blocks.of("/"):
                for at in range(start, start + length):
                    blocks.set(at, 1, "+" if any(attempt(image, at, 1) for _ in range(retries)) else "-")
                    save()
        if not blocks.of("?") + blocks.of("*") + blocks.of("/"):
            state["sha256"] = sha256(path)
    finally:
        save(True)
    return blocks
def writestate(disk, source, name, start, first, count, command=None):
    #A write's state, made before its export: new, or gone on with from the source.write.json an unfinished run of the same left. start: the export's first block on the disk.
    statefile = source + ".write.json"
    state = dict(disk.about(command), export=name, start=start, first=first, count=count, source=os.path.basename(source), sha256=sha256(source), done=0)
    if os.path.exists(statefile):
        with open(statefile) as f:
            was = json.load(f)
        if not samerun(was, state, "sha256"):
            raise ValueError(f"{statefile} is of another write, or {source} changed since: move it aside to start afresh")
        #One that died after its last block starts over.
        state["done"] = was["done"] % count
    disk.statefile = statefile
    return state
def writeimage(export, source, state, retries=0, checkpoint=30, progress=None):
    #Each chunk read back; one that will not write or read back after retries stops it there, as writing past a bad block would scatter the data. source.write.json holds how far it got, so the same write again goes on from there.
    (size, statefile, first, count, done) = (export.bd.blocksize, source + ".write.json", state["first"], state["count"], state["done"])
    state["inhibited"] = list(export.inhibited)
    last = time.time()
    try:
        with open(source, "rb") as f:
            chunk = BUFFERSIZE // size
            for at in range(done, count, chunk):
                n = min(chunk, count - at)
                f.seek(at * size)
                data = f.read(n * size)
                if len(data) != n * size:
                    raise IOError(f"{source} got shorter while it was written: stopped there, {at} of {count} blocks written")
                #The chunk after this one, for a packer that works ahead of the line.
                export.snip.packahead(f.read(min(chunk, count - at - n) * size))
                for attempt in range(retries + 1):
                    try:
                        export.write((first + at) * size, data)
                        break
                    except DebuggerLinkError:
                        raise
                    except IOError as error:
                        if attempt == retries:
                            raise IOError(f"blocks {first + at} to {first + at + n - 1} of {export.name} would not write or read back ({error}): stopped there, {at} of {count} blocks written") from None
                done = at + n
                if time.time() - last >= checkpoint:
                    state["done"] = done
                    _checkpoint(statefile, state)
                    last = time.time()
                    if progress:
                        progress(done, count)
    finally:
        state["done"] = done
        _checkpoint(statefile, state)
    return done
class Export(object):
    #One partition or the whole disk for the host: any byte range read or written through the data buffer a chunk at a time, packed in stream (room for packedsize(buffersize)), DOS kept off it until close().
    def __init__(self, inner, bd, name, snippets, buffer, buffersize, stream):
        (self.inner, self.bd, self.name, self.snip, self.buffer, self.buffersize, self.stream) = (inner, bd, name, snippets, buffer, buffersize, stream)
        self.size = bd.blocks * bd.blocksize
        self.inhibited = list(inner.inhibited)
        return
    def read(self, offset, length):
        out = bytearray()
        while length:
            n = min(length, self.buffersize)
            self.bd.read(self.buffer, n, offset)
            out += self.snip.packedreadmem(self.buffer, n, self.stream)
            (offset, length) = (offset + n, length - n)
        return bytes(out)
    def write(self, offset, data):
        for at in range(0, len(data), self.buffersize):
            chunk = data[at:at + self.buffersize]
            self.snip.packedwritemem(self.buffer, chunk, self.stream)
            self.bd.write(self.buffer, len(chunk), offset + at)
        return
    def flush(self):
        self.bd.backend.flush()
        return
    def close(self):
        self.inner.close()
        return
