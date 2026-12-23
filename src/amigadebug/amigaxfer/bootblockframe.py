import os
import wx
import threading
import struct
from ..trackdiskdevice import TrackdiskDevice
from ..resources import asmdata, asmnames, asmtext
class BootblockFrame(wx.Frame):
    tracksize = 512 * 11
    MAXDRIVES = 4
    def __init__(self):
        self.endcallback = None
        self.ser = None
        self.amiga = None
        self.execlib = None
        self.snip = None
        #CleanUp can run before BootblockSetupWorker gets anywhere, so everything it gives back has to exist first.
        self._ioreq = []
        self.trackbuffer = None
        self.wantclose = False
        self.busy = False
        self.installcolor = None
        self.drives = self.MAXDRIVES
        self.bbdesc = asmnames(".desc")
        self.bbname = [os.path.splitext(bb)[0] for bb in self.bbdesc]
        self.bbimg = [name+".dd" for name in self.bbname]
        super().__init__(None, id=wx.ID_ANY, title=u"amigaXfer Bootblock Tool", pos=wx.DefaultPosition, size=wx.Size(550, 300), style=wx.DEFAULT_FRAME_STYLE | wx.TAB_TRAVERSAL)
        self.SetSizeHints(wx.DefaultSize, wx.DefaultSize)
        self.SetBackgroundColour(wx.SystemSettings.GetColour(wx.SYS_COLOUR_3DLIGHT))
        bSizer4 = wx.BoxSizer(wx.VERTICAL)
        m_bootblockChoices = self.bbname
        self.m_bootblock = wx.Choice(self, wx.ID_ANY, wx.DefaultPosition, wx.DefaultSize, m_bootblockChoices, 0)
        self.m_bootblock.SetSelection(0)
        bSizer4.Add(self.m_bootblock, 0, wx.EXPAND | wx.TOP | wx.RIGHT | wx.LEFT, 5)
        self.m_description = wx.TextCtrl(self, wx.ID_ANY, wx.EmptyString, wx.DefaultPosition, wx.DefaultSize, wx.TE_READONLY | wx.TE_MULTILINE)
        bSizer4.Add(self.m_description, 1, wx.ALL | wx.EXPAND, 5)
        wSizer8 = wx.WrapSizer(wx.HORIZONTAL, wx.WRAPSIZER_DEFAULT_FLAGS)
        bSizer6 = wx.BoxSizer(wx.VERTICAL)
        self.m_format = wx.CheckBox(self, wx.ID_ANY, u"Format", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_format.SetForegroundColour(wx.Colour(255, 13, 0))
        self.m_format.SetToolTip(u"Formats track 0. Data will be lost.")
        bSizer6.Add(self.m_format, 0, 0, 5)
        self.m_status = wx.TextCtrl(self, wx.ID_ANY, "Init", wx.DefaultPosition, wx.DefaultSize, wx.TE_READONLY)
        self.m_status.SetFont(wx.Font(wx.NORMAL_FONT.GetPointSize(), wx.FONTFAMILY_TELETYPE, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL, False, wx.EmptyString))
        bSizer6.Add(self.m_status, 0, wx.ALIGN_CENTER_HORIZONTAL, 5)
        wSizer8.Add(bSizer6, 0, wx.ALIGN_CENTER_VERTICAL, 5)
        wSizer8.Add((0, 0), 1, wx.EXPAND, 5)
        m_driveChoices = [u"DF0", u"DF1", u"DF2", u"DF3"]
        self.m_drive = wx.RadioBox(self, wx.ID_ANY, u"Drive", wx.DefaultPosition, wx.DefaultSize, m_driveChoices, 1, wx.RA_SPECIFY_ROWS)
        self.m_drive.SetSelection(0)
        wSizer8.Add(self.m_drive, 0, wx.ALIGN_CENTER_VERTICAL, 5)
        wSizer8.Add((0, 0), 1, wx.EXPAND, 5)
        self.m_exit = wx.Button(self, wx.ID_ANY, u"Exit", wx.DefaultPosition, wx.DefaultSize, 0)
        wSizer8.Add(self.m_exit, 0, wx.ALIGN_BOTTOM | wx.BOTTOM | wx.RIGHT | wx.LEFT, 5)
        self.m_install = wx.Button(self, wx.ID_ANY, u"Install", wx.DefaultPosition, wx.DefaultSize, 0)
        wSizer8.Add(self.m_install, 0, wx.ALIGN_BOTTOM | wx.BOTTOM | wx.RIGHT | wx.LEFT, 5)
        bSizer4.Add(wSizer8, 0, wx.EXPAND | wx.TOP | wx.LEFT, 5)
        self.SetSizer(bSizer4)
        self.Enablement(False)
        self.Layout()
        self.Centre(wx.BOTH)
        self.Bind(wx.EVT_CLOSE, self.onCloseSetup)
        self.m_format.Bind(wx.EVT_CHECKBOX, self.onFormatCheckBox)
        self.m_bootblock.Bind(wx.EVT_CHOICE,self.onBootblockChoice)
        self.m_exit.Bind(wx.EVT_BUTTON, self.onExitPressed)
        self.m_install.Bind(wx.EVT_BUTTON, self.onInstallPressed)
        return
    def UpdateStatus(self, status):
        self.m_status.ChangeValue(status)
        return
    def Enablement(self, enable):
        self.m_install.Enable(enable)
        self.m_exit.Enable(enable)
        self.m_format.Enable(enable)
        self.m_bootblock.Enable(enable)
        self.m_drive.Enable(enable)
        if enable:
            for i in range(0, 4):
                self.m_drive.EnableItem(i, i < self.drives)
        return
    def onCloseSetup(self, event):
        if event.CanVeto():
            event.Veto()
        return
    def onClose(self, event):
        if event.CanVeto():
            event.Veto()
        if self.wantclose:
            return
        if self.busy:
            self.wantclose = True
            return
        #Set before the teardown, as onExitPressed does: the close is vetoed, so without it a second close request runs CleanUp again.
        self.wantclose = True
        self.UpdateStatus("UserClose")
        self.CleanUp()
        return
    def onFormatCheckBox(self, event):
        danger = self.m_format.GetValue()
        if danger:
            self.installcolor = self.m_install.GetForegroundColour()
            self.m_install.SetForegroundColour(wx.Colour(255, 0, 0))
        else:
            self.m_install.SetForegroundColour(self.installcolor)
        return
    def onBootblockChoice(self, event):
        self.UpdateDescription()
        return
    def UpdateDescription(self):
        choice = self.m_bootblock.GetSelection()
        self.m_description.ChangeValue(asmtext(self.bbdesc[choice]))
        return
    def onInstallPressed(self, event):
        self.Enablement(False)
        self.busy = True
        self.UpdateStatus("Install")
        self.Layout()
        bbsel = self.m_bootblock.GetSelection()
        bootblock = self.bbimg[bbsel]
        drive = self.m_drive.GetSelection()
        doformat = self.m_format.GetValue()
        print(f'Writing bootblock {self.bbname[bbsel]} to drive DF{drive}. Format: {doformat}.')
        blockdump = bytes()
        try:
            blockdump = asmdata(bootblock)
        except:
            print(f"Couldn't read bootblock file {bootblock}.")
        if blockdump:
            threading.Thread(target=self.InstallWorker, args=(drive, blockdump, doformat)).start()
        else:
            self.UpdateStatus("FileErr.")
            wx.CallAfter(self.InstallCleanup)
        return
    def InstallCleanup(self):
        self.busy = False
        if self.wantclose:
            self.UpdateStatus("UserClose")
            self.CleanUp()
        else:
            self.Enablement(True)
        return
    def InstallWorker(self, drive, blockdump, doformat):
        floppy = TrackdiskDevice(debugger=self.amiga, execlib=self.execlib, ioreqaddr=self.getioreq(drive))
        try:
            self._install(floppy, blockdump, doformat)
        except BaseException as error:
            #InstallCleanup is what ends an install, so without this the frame stays busy and disabled, and the motor keeps turning because only the failure paths stop it.
            print(f"\nINSTALL FAILED: {type(error).__name__}: {error}")
            wx.CallAfter(self.UpdateStatus, "InstError.")
            try:
                floppy.motoroff()
            except BaseException:
                pass
            wx.CallAfter(self.InstallCleanup)
        return
    def _install(self, floppy, blockdump, doformat):
        if len(blockdump) > 1024:
            print("Passed bootblock is above 1024 bytes. Not supported.")
            wx.CallAfter(self.InstallCleanup)
            return
        bootblock = bytearray(blockdump)
        if len(bootblock) < 1024:
            bootblock += bytes(1024 - len(bootblock))
        wx.CallAfter(self.UpdateStatus, "Clear")
        ioerr = floppy.clear()
        if ioerr:
            print(f"CLEAR IO ERROR {ioerr:02X}h.")
            wx.CallAfter(self.UpdateStatus, f"CrErr: {ioerr:02X}h")
            floppy.motoroff()
            wx.CallAfter(self.InstallCleanup)
            return
        bufaddr = self.trackbuffer
        if not doformat:
            wx.CallAfter(self.UpdateStatus, "Read")
            ioerr = floppy.read(bufaddr, 1024, 0)
            if ioerr==floppy.TDERR_DiskChanged:
                print("Couldn't read floppy. Is the floppy in the drive?")
                wx.CallAfter(self.UpdateStatus, "NoFloppy?")
                floppy.motoroff()
                wx.CallAfter(self.InstallCleanup)
                return
            elif ioerr:
                print(f"Bootblock on target couldn't be read. IO Error {ioerr:02X}h. Is this floppy formatted?")
                wx.CallAfter(self.UpdateStatus, "NoFormat?")
                floppy.motoroff()
                wx.CallAfter(self.InstallCleanup)
                return
            wx.CallAfter(self.UpdateStatus, "Recv+CRC")
            bbhdr = self.snip.verifiedreadmem(bufaddr, 12)
            if bbhdr[0:3] != b"DOS":
                print("Floppy's current bootblock lacks DOS signature. Guessing flags/root block is not supported.")
                wx.CallAfter(self.UpdateStatus, "NDOS.")
                floppy.motoroff()
                wx.CallAfter(self.InstallCleanup)
                return
            oldsum = struct.unpack(">I", bootblock[4:8])[0]
            bbnosum = bytearray(bootblock)
            bbnosum[4:8] = bytes(4)
            if oldsum == self.bootblocksum(bbnosum):
                print("New bootblock's checksum is correct. Adjusting FS flags and root block, and recalculating checksum.")
                bootblock[3] = bbhdr[3]
                bootblock[4:8] = bytes(4)
                bootblock[8:12] = bbhdr[8:12]
                bootblock[4:8] = struct.pack(">I", self.bootblocksum(bootblock))
            else:
                print("New bootblock's checksum is wrong. Treat as non-bootable.")
                if bootblock[0:3] == b"DOS":
                    print("New bootblock has DOS signature. Adjusting FS flags and root block, while skipping checksum to keep non-bootable.")
                    bootblock[3] = bbhdr[3]
                    bootblock[8:12] = bbhdr[8:12]
        wx.CallAfter(self.UpdateStatus, "Send+CRC")
        self.snip.verifiedwritemem(bufaddr, bootblock)
        if doformat:
            wx.CallAfter(self.UpdateStatus, "Format")
            ioerr = floppy.tdformat(bufaddr, self.tracksize, 0)
            if ioerr==floppy.TDERR_WriteProt:
                wx.CallAfter(self.UpdateStatus, "WriteProt?")
                print("Couldn't write to floppy. Is the floppy write-protected?")
                floppy.motoroff()
                wx.CallAfter(self.InstallCleanup)
                return
            elif ioerr==floppy.TDERR_DiskChanged:
                wx.CallAfter(self.UpdateStatus, "NoFloppy?")
                print("Couldn't write to floppy. Is the floppy in the drive?")
                floppy.motoroff()
                wx.CallAfter(self.InstallCleanup)
                return
            elif ioerr:
                print(f"Couldn't format track. IO Error {ioerr:02X}h. Is this a bad floppy?")
                wx.CallAfter(self.UpdateStatus, f"BadFloppy?")
                floppy.motoroff()
                wx.CallAfter(self.InstallCleanup)
                return
        else:
            wx.CallAfter(self.UpdateStatus, "Write")
            ioerr = floppy.write(bufaddr, 1024, 0)
            if ioerr:
                print(f"Write ioerr {ioerr}.")
            else:
                ioerr = floppy.update()
                if ioerr:
                    print(f"Update ioerr {ioerr}.")
            if ioerr==floppy.TDERR_WriteProt:
                wx.CallAfter(self.UpdateStatus, "WriteProt?")
                print("Couldn't write to floppy. Is the floppy write-protected?")
                floppy.motoroff()
                wx.CallAfter(self.InstallCleanup)
                return
            elif ioerr==floppy.TDERR_DiskChanged:
                wx.CallAfter(self.UpdateStatus, "NoFloppy?")
                print("TDERR_DiskChanged.")
                floppy.motoroff()
                wx.CallAfter(self.InstallCleanup)
                return
            elif ioerr:
                print(f"WRITE IO ERROR {ioerr:02X}h.")
                wx.CallAfter(self.UpdateStatus, f"WrErr: {ioerr:02X}h")
                floppy.motoroff()
                wx.CallAfter(self.InstallCleanup)
                return
        wx.CallAfter(self.UpdateStatus, "Clear")
        #Without it the read-back can come from trackdisk's buffer of what was just written.
        if ioerr := floppy.clear():
            print(f"The bootblock was written, but not checked: CMD_CLEAR before the read-back failed. IO Error {ioerr:02X}h.")
            wx.CallAfter(self.UpdateStatus, f"CrErr: {ioerr:02X}h")
            floppy.motoroff()
            wx.CallAfter(self.InstallCleanup)
            return
        wx.CallAfter(self.UpdateStatus, "Read")
        ioerr = floppy.read(bufaddr, 1024, 0)
        if ioerr==floppy.TDERR_DiskChanged:
            print("Couldn't read floppy. Is the floppy in the drive?")
            wx.CallAfter(self.UpdateStatus, "NoFloppy?")
            floppy.motoroff()
            wx.CallAfter(self.InstallCleanup)
            return
        elif ioerr:
            print(f"Verify read failed. IO Error {ioerr:02X}h. Is this a bad floppy?")
            wx.CallAfter(self.UpdateStatus, "BadFloppy?")
            floppy.motoroff()
            wx.CallAfter(self.InstallCleanup)
            return
        if ioerr := floppy.motoroff():
            print("Couldn't stop motor. Why?!")
        wx.CallAfter(self.UpdateStatus, "CRC")
        amigacrc = self.snip.amigakeysum(bufaddr, 1024)
        localcrc = self.snip.keysum(bootblock)
        if amigacrc != localcrc:
            print("Verify failed. CRC does not match.")
            wx.CallAfter(self.UpdateStatus, f"CRCErr.")
            wx.CallAfter(self.InstallCleanup)
            return
        wx.CallAfter(self.UpdateStatus, "Done.")
        wx.CallAfter(self.InstallCleanup)
        print("Bootblock installed.")
        return
    def bootblocksum(self, data):
        cksum = 0
        mask = (1 << 32) - 1
        for i in struct.unpack('>256I', data):
            cksum += i
            if cksum > mask:
                cksum += 1
                cksum &= mask
        cksum = (~cksum) & mask
        return cksum
    def BootblockSetup(self, endcallback, ser, amiga, execlib, snip):
        self.Bind(wx.EVT_CLOSE, self.onCloseSetup)
        self.m_status.ChangeValue(u'Setup')
        self.endcallback = endcallback
        self.ser = ser
        self.amiga = amiga
        self.execlib = execlib
        self.snip = snip
        self.wantclose = False
        #Reset per invocation and not only in __init__: app.py reuses the frame, so a setup that dies early would otherwise give back the last invocation's buffer and iorequests a second time.
        self._ioreq = []
        self.trackbuffer = None
        self.Enablement(False)
        threading.Thread(target=self.BootblockSetupWorker).start()
        return
    def BootblockSetupWorker(self):
        try:
            #A floppy session's snippet ends the call proxy, so it comes back here.
            self.amiga.start(self.snip)
            wx.CallAfter(self.UpdateStatus, "Buffer")
            self.trackbuffer = self._getbuffer(self.tracksize)
            if not self.trackbuffer:
                print("Couldn't allocate the track buffer. Aborting.")
                wx.CallAfter(self.UpdateStatus, "NoBuffer")
                wx.CallAfter(self.CleanUp)
                return
            self.drives = self._initdrives(self.MAXDRIVES)
            if self.drives == 0:
                print("Couldn't open DF0. Aborting.")
                wx.CallAfter(self.UpdateStatus, "NoDrives")
                wx.CallAfter(self.CleanUp)
                return
            wx.CallAfter(self.BootblockSetupDone)
        except BaseException as error:
            #Without this the thread dies silently, and onCloseSetup vetoes every close, so the frame cannot even be dismissed. CleanUpWorker gives back only what was reached.
            print(f"Setup failed: {type(error).__name__}: {error}")
            wx.CallAfter(self.UpdateStatus, "SetupFail")
            wx.CallAfter(self.CleanUp)
        return
    def BootblockSetupDone(self):
        wx.CallAfter(self.UpdateDescription)
        wx.CallAfter(self.UpdateStatus, "Ready.")
        wx.CallAfter(self.Enablement, True)
        self.Unbind(wx.EVT_CLOSE, handler=self.onCloseSetup)
        self.Bind(wx.EVT_CLOSE, self.onClose)
        return
    def _getbuffer(self, size):
        if self.execlib.version >= 36:
            bufaddr = self.execlib.AllocMem(size, self.execlib.MEMF_PUBLIC | self.execlib.MEMF_CLEAR)
        else:
            bufaddr = self.execlib.AllocMem(size, self.execlib.MEMF_CHIP | self.execlib.MEMF_PUBLIC | self.execlib.MEMF_CLEAR)
        if bufaddr:
            print(f'Allocated {hex(size)} bytes buffer @ {hex(bufaddr)}')
        return bufaddr
    def getioreq(self, unit):
        (ioreq, msgport) = self._ioreq[unit]
        return ioreq
    def _getioreq(self, devname, unit):
        msgport = self.execlib.createmsgport()
        if not msgport:
            print('Failed to obtain msgport.')
            return (None, None)
        ioaddr = self.execlib.createiorequest(msgport)
        if not ioaddr:
            print('Failed to obtain ioreq.')
            self.execlib.deletemsgport(msgport)
            return (None, None)
        err = self.execlib.OpenDevice(devname, unit, ioaddr, 0)
        if err:
            self.execlib.deleteiorequest(ioaddr)
            self.execlib.deletemsgport(msgport)
            return (None, None)
        return (ioaddr, msgport)
    def _initdrives(self, maxdrives):
        devname = self.snip.getaddrstr("trackdisk.device")
        self._ioreq = []
        founddrives = 0
        for unit in range(0, maxdrives):
            wx.CallAfter(self.UpdateStatus, f'Init DF{unit}:')
            (ioreq, msgport) = self._getioreq(devname, unit)
            if ioreq:
                self._ioreq.append((ioreq, msgport))
                founddrives += 1
                print(f'DF{unit} @ {hex(ioreq)}.')
            else:
                print(f'DF{unit} Not Present.')
                break
        return founddrives
    def onExitPressed(self, event):
        self.wantclose = True
        wx.CallAfter(self.UpdateStatus, "CleanUp")
        wx.CallAfter(self.CleanUp)
        return
    def CleanUp(self):
        self.Enablement(False)
        threading.Thread(target=self.CleanUpWorker).start()
        return
    def CleanUpWorker(self):
        print("CleanUp start.")
        try:
            for (ioaddr, msgport) in self._ioreq:
                if not ioaddr:
                    continue
                print(f"ioreq: {hex(ioaddr)}")
                self.execlib.CloseDevice(ioaddr)
                self.execlib.deleteiorequest(ioaddr)
                self.execlib.deletemsgport(msgport)
            if self.trackbuffer:
                self.execlib.FreeMem(self.trackbuffer, self.tracksize)
            print("CleanUp done.")
        except BaseException as error:
            print(f"CleanUp failed: {type(error).__name__}: {error}")
        finally:
            #Always, even when the machine could not be told: CleanUp has already disabled the frame, so a thread that dies here leaves the window stuck and app.py without its menu.
            wx.CallAfter(self.endcallback)
        return
