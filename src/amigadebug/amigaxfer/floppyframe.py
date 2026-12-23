import wx
import os
import time
import threading
from ..doslibrary import DosLibrary
from ..floppyxferio import FloppyXferIO
class FloppyFrame(wx.Frame):
    tracksize = 512 * 11
    MAXDRIVES = 4
    def __init__(self):
        self.endcallback = None
        self.ser = None
        self.amiga = None
        self.execlib = None
        self.snip = None
        self.abort = threading.Event()
        self.wantclose = False
        self.busy = False
        self.drives = self.MAXDRIVES
        self.dosbase = None
        self.timerperiod = 50
        self.disk2adfmaxretries = 5
        super().__init__(None, id=wx.ID_ANY, title=u"amigaXfer floppy tool", pos=wx.DefaultPosition, size=wx.Size(450, 340), style=wx.DEFAULT_FRAME_STYLE | wx.TAB_TRAVERSAL)
        self.SetSizeHints(wx.DefaultSize, wx.DefaultSize)
        self.SetBackgroundColour(wx.SystemSettings.GetColour(wx.SYS_COLOUR_3DLIGHT))
        bSizer1 = wx.BoxSizer(wx.VERTICAL)
        m_modeChoices = [u"ADF2Disk", u"Disk2ADF", u"Compare"]
        self.m_mode = wx.RadioBox(self, wx.ID_ANY, u"Mode", wx.DefaultPosition, wx.DefaultSize, m_modeChoices, 1, wx.RA_SPECIFY_ROWS)
        self.m_mode.SetSelection(0)
        self.m_mode.Bind(wx.EVT_RADIOBOX, self.onModeChange)
        bSizer1.Add(self.m_mode, 0, wx.ALL | wx.EXPAND, 5)
        wSizer7 = wx.WrapSizer(wx.HORIZONTAL, wx.WRAPSIZER_DEFAULT_FLAGS)
        m_driveChoices = [u"DF0:", u"DF1:", u"DF2:", u"DF3:"]
        self.m_drive = wx.RadioBox(self, wx.ID_ANY, u"Drive", wx.DefaultPosition, wx.DefaultSize, m_driveChoices, 1, wx.RA_SPECIFY_COLS)
        self.m_drive.SetSelection(0)
        wSizer7.Add(self.m_drive, 0, wx.ALL, 5)
        bSizer5 = wx.BoxSizer(wx.VERTICAL)
        m_verifyChoices = [u"Xfer", u"Read", u"Both"]
        self.m_verify = wx.RadioBox(self, wx.ID_ANY, u"Verify", wx.DefaultPosition, wx.DefaultSize, m_verifyChoices, 1, wx.RA_SPECIFY_ROWS)
        self.m_verify.SetSelection(1)
        bSizer5.Add(self.m_verify, 0, wx.ALL, 5)
        wSizer10 = wx.WrapSizer(wx.HORIZONTAL, wx.EXTEND_LAST_ON_EACH_LINE | wx.WRAPSIZER_DEFAULT_FLAGS)
        self.m_adfsourcemsg = wx.StaticText(self, wx.ID_ANY, u"ADF Source", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_adfsourcemsg.Wrap(-1)
        wSizer10.Add(self.m_adfsourcemsg, 0, wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_adfsource = wx.FilePickerCtrl(self, wx.ID_ANY, wx.EmptyString, u"Select an ADF image", u"Amiga Disk File (.adf)|*.adf;*.ADF", wx.DefaultPosition, wx.DefaultSize, wx.FLP_DEFAULT_STYLE)
        self.m_adfsource.SetMinSize(wx.Size(300, -1))
        wSizer10.Add(self.m_adfsource, 0, wx.ALL, 5)
        bSizer5.Add(wSizer10, 1, wx.ALL | wx.ALIGN_RIGHT, 5)
        wSizer102 = wx.WrapSizer(wx.HORIZONTAL, wx.EXTEND_LAST_ON_EACH_LINE | wx.WRAPSIZER_DEFAULT_FLAGS)
        self.m_adftargetmsg = wx.StaticText(self, wx.ID_ANY, u"ADF Target", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_adftargetmsg.Wrap(-1)
        self.m_adftargetmsg.Hide()
        wSizer102.Add(self.m_adftargetmsg, 0, wx.ALIGN_CENTER_VERTICAL, 5)
        defaulttarget = wx.EmptyString
        self.m_adftarget = wx.FilePickerCtrl(self, wx.ID_ANY, defaulttarget, u"Select target ADF filename", u"Amiga Disk File (.adf)|*.adf;*.ADF", wx.DefaultPosition, wx.DefaultSize, wx.FLP_OVERWRITE_PROMPT | wx.FLP_SAVE | wx.FLP_SMALL | wx.FLP_USE_TEXTCTRL)
        self.m_adftarget.SetMinSize(wx.Size(300, -1))
        self.m_adftarget.Hide()
        wSizer102.Add(self.m_adftarget, 0, wx.ALL, 5)
        bSizer5.Add(wSizer102, 1, wx.ALL | wx.ALIGN_RIGHT, 5)
        wSizer7.Add(bSizer5, 0, wx.ALL, 5)
        bSizer1.Add(wSizer7, 0, wx.ALL | wx.EXPAND, 5)
        self.m_progress = wx.Gauge(self, wx.ID_ANY, 100, wx.DefaultPosition, wx.DefaultSize, wx.GA_HORIZONTAL | wx.GA_SMOOTH)
        self.m_progress.SetValue(0)
        bSizer1.Add(self.m_progress, 0, wx.ALL | wx.EXPAND, 5)
        wSizer16 = wx.WrapSizer(wx.HORIZONTAL, 0)
        self.m_crcmsg = wx.StaticText(self, wx.ID_ANY, u"Last CRC", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_crcmsg.Wrap(-1)
        wSizer16.Add(self.m_crcmsg, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_crc = wx.TextCtrl(self, wx.ID_ANY, u"00000000", wx.DefaultPosition, wx.DefaultSize, wx.TE_READONLY)
        maxlen = 8
        self.m_crc.SetMaxLength(maxlen)
        self.m_crc.SetFont(wx.Font(wx.NORMAL_FONT.GetPointSize(), wx.FONTFAMILY_TELETYPE, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL, False, wx.EmptyString))
        self.m_crc.SetInitialSize(self.m_crc.GetSizeFromTextSize(self.m_crc.GetTextExtent("A" * maxlen)))
        wSizer16.Add(self.m_crc, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_exit = wx.Button(self, wx.ID_ANY, u"Exit", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_exit.Bind(wx.EVT_BUTTON, self.onExitPressed)
        wSizer16.Add(self.m_exit, 0, wx.ALL, 5)
        self.m_abort = wx.Button(self, wx.ID_ANY, u"Stop", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_abort.Hide()
        self.m_abort.Bind(wx.EVT_BUTTON, self.onAbortPressed)
        wSizer16.Add(self.m_abort, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_start = wx.Button(self, wx.ID_ANY, u"Start", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_start.Bind(wx.EVT_BUTTON, self.onStartPressed)
        wSizer16.Add(self.m_start, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        bSizer1.Add(wSizer16, 0, wx.ALIGN_RIGHT | wx.ALL, 5)
        wSizer101 = wx.WrapSizer(wx.HORIZONTAL, 0)
        #The longest status, 'Inhibit DF0:'.
        maxlen = 12
        self.m_status = wx.TextCtrl(self, wx.ID_ANY, u"Init", wx.DefaultPosition, wx.DefaultSize, wx.TE_READONLY)
        self.m_status.SetFont(wx.Font(wx.NORMAL_FONT.GetPointSize(), wx.FONTFAMILY_TELETYPE, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL, False, wx.EmptyString))
        self.m_status.SetMaxLength(maxlen)
        self.m_status.SetInitialSize(self.m_status.GetSizeFromTextSize(self.m_status.GetTextExtent("A" * maxlen)))
        wSizer101.Add(self.m_status, 0, wx.ALL, 5)
        self.m_cylmsg = wx.StaticText(self, wx.ID_ANY, u"Cylinder", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_cylmsg.Wrap(-1)
        wSizer101.Add(self.m_cylmsg, 0, wx.ALIGN_CENTER_VERTICAL | wx.ALL, 5)
        maxlen = 2
        self.m_cyl = wx.TextCtrl(self, wx.ID_ANY, u"00", wx.DefaultPosition, wx.DefaultSize, wx.TE_READONLY)
        self.m_cyl.SetMaxLength(maxlen)
        self.m_cyl.SetFont(wx.Font(wx.NORMAL_FONT.GetPointSize(), wx.FONTFAMILY_TELETYPE, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL, False, wx.EmptyString))
        self.m_cyl.SetInitialSize(self.m_cyl.GetSizeFromTextSize(self.m_cyl.GetTextExtent("A" * maxlen)))
        wSizer101.Add(self.m_cyl, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_sidemsg = wx.StaticText(self, wx.ID_ANY, u"Side", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_sidemsg.Wrap(-1)
        wSizer101.Add(self.m_sidemsg, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        maxlen = 1
        self.m_side = wx.TextCtrl(self, wx.ID_ANY, u"0", wx.DefaultPosition, wx.DefaultSize, wx.TE_READONLY)
        self.m_side.SetMaxLength(maxlen)
        self.m_side.SetFont(wx.Font(wx.NORMAL_FONT.GetPointSize(), wx.FONTFAMILY_TELETYPE, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL, False, wx.EmptyString))
        self.m_side.SetInitialSize(self.m_side.GetSizeFromTextSize(self.m_side.GetTextExtent("A" * maxlen)))
        wSizer101.Add(self.m_side, 0, wx.ALIGN_CENTER_VERTICAL | wx.ALL, 5)
        self.m_timermsg = wx.StaticText(self, wx.ID_ANY, u"Time", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_timermsg.Wrap(-1)
        wSizer101.Add(self.m_timermsg, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_timer = wx.TextCtrl(self, wx.ID_ANY, u"   0.0s", wx.DefaultPosition, wx.DefaultSize, wx.TE_READONLY)
        self.m_timer.SetFont(wx.Font(wx.NORMAL_FONT.GetPointSize(), wx.FONTFAMILY_TELETYPE, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL, False, wx.EmptyString))
        maxlen = 7
        self.m_timer.SetMaxLength(maxlen)
        self.m_timer.SetInitialSize(self.m_timer.GetSizeFromTextSize(self.m_timer.GetTextExtent("A" * maxlen)))
        wSizer101.Add(self.m_timer, 0, wx.ALL, 5)
        bSizer1.Add(wSizer101, 0, wx.EXPAND, 5)
        self.SetSizer(bSizer1)
        self.Enablement(False)
        self.Layout()
        self.Centre(wx.BOTH)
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
            self.Abort()
            self.wantclose = True
            return
        #Set before the teardown, as onExitPressed does: the close is vetoed, so without it a second close request runs CleanUp again.
        self.wantclose = True
        self.UpdateStatus("UserClose")
        self.CleanUp()
    def onTimer(self, event):
        value = time.monotonic() - self.timerbase
        self.m_timer.ChangeValue(f"{value:6.1F}s")
        return
    def onModeChange(self, event):
        #FIXME: Duplicated "verify" logic with Enablement.
        mode = self.m_mode.GetSelection()
        if mode == 0:
            self.m_adftarget.Hide()
            self.m_adftargetmsg.Hide()
            self.m_adfsource.Show()
            self.m_adfsourcemsg.Show()
            self.m_verify.Show()
            self.m_verify.Enable(True)
            self.m_verify.EnableItem(1, True)
            self.m_verify.EnableItem(2, True)
            self.m_verify.SetSelection(1)
        elif mode == 1:
            self.m_adfsource.Hide()
            self.m_adfsourcemsg.Hide()
            self.m_adftarget.Show()
            self.m_adftargetmsg.Show()
            self.m_verify.Show()
            self.m_verify.Enable(True)
            self.m_verify.EnableItem(1, False)
            self.m_verify.EnableItem(2, False)
            self.m_verify.SetSelection(0)
            self.Layout() #FIXME: Workaround for terrible behaviour
        elif mode == 2:
            self.m_adftarget.Hide()
            self.m_adftargetmsg.Hide()
            self.m_adfsource.Show()
            self.m_adfsourcemsg.Show()
            self.m_verify.Hide()
        self.Layout()
        return
    def Enablement(self, enable):
        self.m_start.Enable(enable)
        self.m_exit.Enable(enable)
        self.m_abort.Enable(enable)
        self.m_mode.Enable(enable)
        self.m_adftarget.Enable(enable)
        self.m_adftargetmsg.Enable(enable)
        self.m_adfsource.Enable(enable)
        self.m_adfsourcemsg.Enable(enable)
        mode = self.m_mode.GetSelection()
        self.m_verify.Enable(enable)
        if enable and mode == 1:
            self.m_verify.EnableItem(1, False)
            self.m_verify.EnableItem(2, False)
        self.m_drive.Enable(enable)
        if enable:
            for i in range(0, 4):
                self.m_drive.EnableItem(i, i < self.drives)
        return
    def UpdateStatus(self, status):
        self.m_status.ChangeValue(status)
        return
    def UpdateProgressValue(self, value):
        self.m_progress.SetValue(value)
        return
    def UpdateProgressRange(self, value):
        self.m_progress.SetRange(value)
        return
    def UpdateProgressPulse(self):
        self.m_progress.Pulse()
        return
    def UpdateProgressDone(self):
        maxval = self.m_progress.GetRange()
        self.m_progress.SetValue(maxval)
        return
    def UpdateTrack(self, cyl, side, status):
        self.m_status.ChangeValue(status)
        self.m_cyl.ChangeValue(f'{cyl:02}')
        self.m_side.ChangeValue(str(side))
        return
    def UpdateCrc(self, crc):
        self.m_crc.ChangeValue(f'{crc:08x}')
        return
    def XferSetup(self, endcallback, ser, amiga, execlib, snip):
        self.Bind(wx.EVT_CLOSE, self.onCloseSetup)
        self.endcallback = endcallback
        self.ser = ser
        self.amiga = amiga
        self.execlib = execlib
        self.snip = snip
        self.wantclose = False
        #CleanUp can run before XferSetupWorker gets anywhere, so everything it gives back has to exist first.
        self.fxio = None
        self.trackbuffer = None
        self._ioreq = []
        self.dosbase = None
        self.dosnames = []
        #The drives whose filesystem took the Inhibit: only these are used, and only these released.
        self.inhibited = []
        #Whether each handler can be asked about its disk at the end: only once the CRC routine that reads the buffer back is set.
        self.settles = False
        self.timer = wx.Timer(self)
        self.Bind(wx.EVT_TIMER, self.onTimer, self.timer)
        self.Enablement(False)
        self.m_status.ChangeValue(u'Setup')
        threading.Thread(target=self.XferSetupWorker).start()
        return
    def XferSetupWorker(self):
        try:
            #A floppy session's snippet ends the call proxy, so it comes back here.
            self.amiga.start(self.snip)
            wx.CallAfter(self.UpdateProgressValue, 0)
            #Opening dos.library and placing the drive names are host work and have to precede the snippet, which owns the wire from the moment it runs. The packets themselves do not, and one through the snippet costs 0.06s against the 40s the host needed on 1.3.
            wx.CallAfter(self.UpdateStatus, "DOSOpen")
            if self.execlib.is_process():
                dosname = self.snip.getaddrstr("dos.library")
                self.dosbase = self.execlib.OldOpenLibrary(dosname)
            else:
                print("DOSInhibit skipped, as ThisTask is not a Process.")
                self.dosbase = None
            if self.dosbase:
                self.doslib = DosLibrary(debugger=self.amiga, base=self.dosbase, execlib=self.execlib)
                #The snippet's packets go through DeviceProc, and a name DOS cannot find is asked for in a requester nobody at a park can answer; -1 makes it answer the error instead.
                self.process = self.amiga.peek32(self.execlib.base + self.execlib.CurTask)
                self.windowptr = self.amiga.peek32(self.process + self.doslib.pr_WindowPtr)
                self.amiga.poke32(self.process + self.doslib.pr_WindowPtr, 0xFFFFFFFF)
                self.dosnames = [self.snip.getaddrstr(f"DF{drive}:") for drive in range(0, self.MAXDRIVES)]
            wx.CallAfter(self.UpdateStatus, "Call")
            self.fxio = FloppyXferIO(self.snip) #from here, floppyxfer is running exclusively.
            wx.CallAfter(self.UpdateStatus, "Buffer")
            self.trackbuffer = self.fxio.allocbuf(self.tracksize, self._bufferflags())
            if not self.trackbuffer:
                print("Couldn't allocate the track buffer. Aborting.")
                wx.CallAfter(self.UpdateStatus, "NoDrives")
                wx.CallAfter(self.CleanUp)
                return
            #The transfer test first: settling a drive reads the buffer back through the CRC routine it checks.
            wx.CallAfter(self.UpdateStatus, "Test")
            testdata = b"123456789"
            self.fxio.setlength(len(testdata))
            self.fxio.setusr(self.snip.amigacrc)
            self.fxio.sendbuffer(testdata)
            amigacrc = self.fxio.callusr()
            wx.CallAfter(self.UpdateCrc, amigacrc)
            if amigacrc != self.snip.keysum(testdata):
                print("CRC Test Failed.")
                wx.CallAfter(self.UpdateStatus, "TestFail")
                wx.CallAfter(self.CleanUp)
                return
            print("CRC Test Successful.")
            self.settles = True
            self.fxio.setlength(self.tracksize)
            self.drives = self._initdrives(self.MAXDRIVES)
            #AFTER the drives are known, never before: this loop used to find the end by inhibiting until one failed, which asks DOS about a drive that is not there, and on 1.3 DeviceProc for such a name never returns.
            #_initdrives already answers the same question with an opendev that fails cleanly.
            for drive in range(0, self.drives if self.dosbase else 0):
                wx.CallAfter(self.UpdateStatus, f"Inhibit DF{drive}:")
                #Settled first: a handler still reading a disk something else gave back would keep the old disk's books.
                self.fxio.settle(self.dosbase, self.dosnames[drive], self.trackbuffer)
                #A filesystem refuses an Inhibit while writes wait in its buffers, so it is told to write them first; 1.3's answers a flush FALSE and does it all the same.
                self.fxio.dospacket(self.dosbase, self.dosnames[drive], self.doslib.ACTION_FLUSH, 0)
                if self.fxio.dospacket(self.dosbase, self.dosnames[drive], self.doslib.ACTION_INHIBIT, self.doslib.DOSTRUE):
                    self.inhibited.append(drive)
                else:
                    print(f"DF{drive}:'s filesystem would not be inhibited, so it may still be using the disk: the drive will not be used.")
            if self.drives == 0:
                print("Couldn't open DF0. Aborting.")
                wx.CallAfter(self.UpdateStatus, "NoDrives")
                wx.CallAfter(self.CleanUp)
                return
            wx.CallAfter(self.XferSetupDone)
        except BaseException as error:
            #Without this the thread dies silently: the drives stay inhibited, the snippet keeps owning the wire, and onCloseSetup vetoes every close, so the frame cannot even be dismissed.
            #CleanUpWorker gives back only what was reached, which is what the guards in XferSetup are there for.
            print(f"Setup failed: {type(error).__name__}: {error}")
            wx.CallAfter(self.UpdateStatus, "SetupFail")
            wx.CallAfter(self.CleanUp)
        return
    def XferSetupDone(self):
        wx.CallAfter(self.UpdateStatus, "Ready.")
        wx.CallAfter(self.Enablement, True)
        self.Unbind(wx.EVT_CLOSE, handler=self.onCloseSetup)
        self.Bind(wx.EVT_CLOSE, self.onClose)
        return
    def _bufferflags(self):
        #Only trackdisk's own decoded reads land here, so chip is needed only where every buffer must be.
        if self.execlib.version >= 36:
            return self.execlib.MEMF_PUBLIC
        return self.execlib.MEMF_CHIP | self.execlib.MEMF_PUBLIC
    def getdev(self, unit):
        return self._ioreq[unit]
    def _initdrives(self, maxdrives):
        #The snippet holds one device at a time, so each open is parked as a handle and put back when that drive is next used.
        self._ioreq = []
        founddrives = 0
        for unit in range(0, maxdrives):
            wx.CallAfter(self.UpdateStatus, f'Init DF{unit}:')
            self.fxio.setunit(unit)
            if (err := self.fxio.opendev()):
                print(f'DF{unit} Not Present: {self.fxio.openerror(err, unit)}')
                break
            self._ioreq.append(self.fxio.getdev())
            founddrives += 1
            print(f'DF{unit} @ {hex(self._ioreq[-1][0])}.')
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
        failed = []
        def step(what, call):
            #Each by itself: one that fails skips neither the Inhibits' release nor the snippet's exit.
            try:
                call()
            except BaseException as error:
                failed.append(what)
                print(f"CleanUp failed at {what}: {type(error).__name__}: {error}")
        def closedev(ioreq, port):
            self.fxio.setdev(ioreq, port)
            self.fxio.closedev()
        def closedos():
            #Put back what was there rather than cleared: the field belongs to whatever process the session borrowed.
            self.amiga.poke32(self.process + self.doslib.pr_WindowPtr, self.windowptr)
            self.execlib.CloseLibrary(self.dosbase)
        try:
            if self.fxio is not None:
                for (unit, (ioreq, port)) in enumerate(self._ioreq):
                    step(f"DF{unit}:'s close", lambda: closedev(ioreq, port))
                #Before exit(), since these go through the snippet, and before the buffer goes, since each handler's answer is read back through it.
                for drive in self.inhibited:
                    wx.CallAfter(self.UpdateStatus, f"Release DF{drive}:")
                    step(f"DF{drive}:'s release", lambda: self.fxio.release(self.dosbase, self.dosnames[drive], self.trackbuffer if self.settles else None))
                if self.trackbuffer:
                    step("the buffer's release", lambda: self.fxio.freebuf(self.tracksize))
                step("the snippet's exit", self.fxio.exit)
            if self.dosbase:
                step("dos.library's close", closedos)
            print(f"CleanUp done, {len(failed)} of its steps failed." if failed else "CleanUp done.")
        finally:
            #Always, even when the machine could not be told: CleanUp has already disabled the frame, so a thread that dies here leaves the window stuck and app.py without its menu.
            wx.CallAfter(self.endcallback)
        return
    def onStartPressed(self, event):
        drive = self.m_drive.GetSelection()
        if self.dosbase and drive not in self.inhibited:
            #Its filesystem may be reading or writing the disk, and a transfer under it would leave the two disagreeing about what the disk holds.
            self.UpdateStatus("NoInhibit")
            wx.MessageBox(f"DF{drive}:'s filesystem would not be inhibited, so it may still be using the disk.\n\nNothing was read or written. It is asked once, when the floppy tool starts: exit the tool and enter it again to ask once more.", "ERROR", wx.OK|wx.ICON_ERROR)
            return
        self.Enablement(False)
        self.abort.clear()
        self.busy = True
        self.m_abort.Enable(True)
        self.m_start.Hide()
        self.m_abort.Show()
        self.UpdateStatus("Start")
        #The run before may have left it full, and a refusal moves nothing.
        self.UpdateProgressValue(0)
        self.Layout()
        mode = self.m_mode.GetSelection()
        verify = self.m_verify.GetSelection() + 1
        self.timerbase = time.monotonic()
        self.timer.Start(self.timerperiod)
        if mode == 0: #Adf2Disk
            adf = self.m_adfsource.GetPath()
            wx.CallAfter(self.Adf2Disk, drive, adf, verify)
        elif mode == 1: #Disk2Adf
            adf = self.m_adftarget.GetPath()
            wx.CallAfter(self.Disk2Adf, drive, adf)
        elif mode == 2: #Compare
            adf = self.m_adfsource.GetPath()
            wx.CallAfter(self.CompareDiskAdf, drive, adf)
        return
    def Stop(self):
        self.busy = False
        self.timer.Stop()
        self.m_abort.Hide()
        self.Enablement(True)
        self.m_start.Show()
        self.Layout()
        if self.wantclose:
            self.UpdateStatus("UserClose")
            self.CleanUp()
        return
    def onAbortPressed(self, event):
        self.Abort()
        return
    def Abort(self):
        self.m_abort.Enable(False)
        self.abort.set()
        return
    def ReadAdf(self, adf):
        #A whole disk's image, or None with the reason in the log.
        if not adf:
            print("No ADF selected.")
            return None
        try:
            with open(adf, "rb") as fh:
                diskdump = fh.read()
        except OSError as error:
            print(f"ADF not read: {error}")
            return None
        if len(diskdump) != self.tracksize * 160:
            print(f"{adf} is {len(diskdump)} bytes, where a disk's image is {self.tracksize * 160}.")
            return None
        return diskdump
    def Adf2Disk(self, drive, adf, verify):
        diskdump = self.ReadAdf(adf)
        if diskdump is None:
            self.UpdateStatus("ADF Error.")
            self.Stop()
            return
        print(f'Adf2Disk verify:{verify}, drive#{drive}, file:{adf} start.')
        threading.Thread(target=self.Adf2DiskWorker, args=(drive, diskdump, verify)).start()
    #Verify 1:CRCxfer/2:CRCread/3:Both. The CLI's 0, which checks nothing, is not offered: a write here is always checked somewhere.
    def XferFailed(self, e):
        #Every fxio call can raise now that the link is bounded, and a worker thread dying on one would leave the GUI mid-run with no way back.
        print(f"\nTRANSFER FAILED: {type(e).__name__}: {e}")
        wx.CallAfter(self.UpdateStatus, "XferError.")
        try:
            self.fxio.motoroff()
        except BaseException:
            pass
        wx.CallAfter(self.Stop)
        return
    def Adf2DiskWorker(self, drive, diskdump, verify):
        try:
            self._adf2disk(drive, diskdump, verify)
        except BaseException as e:
            self.XferFailed(e)
        return
    def _adf2disk(self, drive, diskdump, verify):
        wx.CallAfter(self.UpdateProgressRange, 159)
        self.fxio.setdev(*self.getdev(drive))
        for track in range(0, 160):
            wx.CallAfter(self.UpdateProgressValue, track)
            cyl = track // 2
            side = track % 2
            print(f'Writing   Cyl:{cyl:02} Side:{side}', end='\r', flush=True)
            wx.CallAfter(self.UpdateTrack, cyl, side, "Xfer")
            startpos = track * self.tracksize
            endpos = startpos + self.tracksize
            trackdump = diskdump[startpos:endpos]
            self.fxio.settrack(track)
            if verify % 2:
                wx.CallAfter(self.UpdateStatus, "CRC")
            self.fxio.sendbuffer(trackdump, verify=verify % 2)
            if verify % 2:
                wx.CallAfter(self.UpdateCrc, self.fxio.lastcrc)
            if self.abort.is_set():
                wx.CallAfter(self.UpdateStatus, "UserStop.")
                print("\nUser stopped.")
                self.fxio.motoroff()
                wx.CallAfter(self.Stop)
                return
            wx.CallAfter(self.UpdateStatus, "Write")
            ioerr = self.fxio.trackformat()
            if ioerr == self.fxio.TDERR_WriteProt:
                wx.CallAfter(self.UpdateStatus, "WriteProt?")
                print("\nTDERR_WriteProt.")
                self.fxio.motoroff()
                wx.CallAfter(self.Stop)
                return
            elif ioerr == self.fxio.TDERR_DiskChanged:
                wx.CallAfter(self.UpdateStatus, "NoFloppy?")
                print("\nTDERR_DiskChanged.")
                self.fxio.motoroff()
                wx.CallAfter(self.Stop)
                return
            elif ioerr:
                wx.CallAfter(self.UpdateStatus, f"FmErr: {ioerr:02X}h")
                self.fxio.motoroff()
                wx.CallAfter(self.Stop)
                print(f"\nFORMAT IO ERROR {ioerr:02X}h.")
                return
        if verify & 2:
            for track in range(0, 160):
                wx.CallAfter(self.UpdateProgressValue, 159-track)
                cyl = track // 2
                side = track % 2
                print(f'Verifying Cyl:{cyl:02} Side:{side}', end='\r', flush=True)
                wx.CallAfter(self.UpdateTrack, cyl, side, "Read")
                startpos = track * self.tracksize
                endpos = startpos + self.tracksize
                trackdump = diskdump[startpos:endpos]
                if self.abort.is_set():
                    wx.CallAfter(self.UpdateStatus, "UserStop.")
                    print("\nUser stopped.")
                    self.fxio.motoroff()
                    wx.CallAfter(self.Stop)
                    return
                self.fxio.settrack(track)
                ioerr = self.fxio.trackread()
                if ioerr:
                    wx.CallAfter(self.UpdateStatus, f"RdErr: {ioerr:02X}h")
                    print(f'\nVerify IO ERROR {ioerr:02X}h.')
                    self.fxio.motoroff()
                    wx.CallAfter(self.Stop)
                    return
                wx.CallAfter(self.UpdateStatus, "CRC")
                amigacrc = self.fxio.callusr()
                wx.CallAfter(self.UpdateCrc, amigacrc)
                if amigacrc != self.snip.keysum(trackdump):
                    wx.CallAfter(self.UpdateStatus, "CRC Error.")
                    #Read alone leaves the line as likely as the disk; Both checks the transfer too, which leaves the disk.
                    print('\nVerify CRC ERROR: ' + ("every track was checked as it crossed the line, so the disk did not keep what was written: suspect bad media." if verify & 1 else "the transfer itself was not checked: Both checks it as well and sends a damaged track again before writing it, so a read-back that still fails is the media's."))
                    self.fxio.motoroff()
                    wx.CallAfter(self.Stop)
                    return
        wx.CallAfter(self.UpdateTrack, 0, 0, "Seek")
        self.fxio.settrack(0)
        self.fxio.seek()
        print("Done     ")
        self.fxio.motoroff()
        wx.CallAfter(self.UpdateStatus, "Done.")
        wx.CallAfter(self.Stop)
        return
    def CompareDiskAdf(self, drive, adf):
        diskdump = self.ReadAdf(adf)
        if diskdump is None:
            self.UpdateStatus("ADF Error.")
            self.Stop()
            return
        print(f'CompareDiskAdf drive#{drive}, file:{adf} start.')
        threading.Thread(target=self.CompareDiskAdfWorker, args=(drive, diskdump)).start()
    def CompareDiskAdfWorker(self, drive, diskdump):
        try:
            self._comparediskadf(drive, diskdump)
        except BaseException as e:
            self.XferFailed(e)
        return
    def _comparediskadf(self, drive, diskdump):
        wx.CallAfter(self.UpdateProgressRange, 159)
        self.fxio.setdev(*self.getdev(drive))
        for track in range(0, 160):
            wx.CallAfter(self.UpdateProgressValue, track)
            cyl = track // 2
            side = track % 2
            print(f'Comparing Cyl:{cyl:02} Side:{side}', end='\r', flush=True)
            wx.CallAfter(self.UpdateTrack, cyl, side, "Read")
            startpos = track * self.tracksize
            endpos = startpos + self.tracksize
            trackdump = diskdump[startpos:endpos]
            if self.abort.is_set():
                wx.CallAfter(self.UpdateStatus, "UserStop.")
                print("\nUser stopped.")
                self.fxio.motoroff()
                wx.CallAfter(self.Stop)
                return
            self.fxio.settrack(track)
            ioerr = self.fxio.trackread()
            if ioerr == self.fxio.TDERR_DiskChanged:
                wx.CallAfter(self.UpdateStatus, "NoFloppy?")
                print("\nTDERR_DiskChanged.")
                self.fxio.motoroff()
                wx.CallAfter(self.Stop)
                return
            elif ioerr:
                wx.CallAfter(self.UpdateStatus, f"RdErr: {ioerr:02X}h")
                print(f'\nRead IO ERROR {ioerr:02X}h.')
                self.fxio.motoroff()
                wx.CallAfter(self.Stop)
                return
            wx.CallAfter(self.UpdateStatus, "CRC")
            amigacrc = self.fxio.callusr()
            wx.CallAfter(self.UpdateCrc, amigacrc)
            if amigacrc != self.snip.keysum(trackdump):
                wx.CallAfter(self.UpdateStatus, "Differs.")
                print('\nCRC DIFFERS.')
                self.fxio.motoroff()
                wx.CallAfter(self.Stop)
                return
        wx.CallAfter(self.UpdateTrack, 0, 0, "Seek")
        self.fxio.settrack(0)
        self.fxio.seek()
        print("Done     ")
        self.fxio.motoroff()
        wx.CallAfter(self.UpdateStatus, "Match.")
        wx.CallAfter(self.Stop)
        return
    def Disk2Adf(self, drive, adf):
        if not adf:
            wx.CallAfter(self.UpdateStatus, "File?")
            print("No target file selected.")
            wx.CallAfter(self.Stop)
            return
        #FIXME: Ugly test. No better way?
        if os.path.exists(adf):
            if os.path.isfile(adf):
                if not os.access(adf, os.W_OK):
                    wx.CallAfter(self.UpdateStatus, "FilePerm?")
                    print("Target is not writable.")
                    wx.CallAfter(self.Stop)
                    return
            else:
                wx.CallAfter(self.UpdateStatus, "FileNot?")
                print("Target is not a file.")
                wx.CallAfter(self.Stop)
                return
        else:
            adfdir = os.path.dirname(os.path.abspath(adf))
            if os.path.exists(adfdir):
                if not os.access(adfdir, os.W_OK):
                    wx.CallAfter(self.UpdateStatus, "DirPerm?")
                    print("Target directory is not writable.")
                    wx.CallAfter(self.Stop)
                    return
            else:
                wx.CallAfter(self.UpdateStatus, "FileDir?")
                print("Target directory does not exist.")
                wx.CallAfter(self.Stop)
                return
        print(f'Disk2Adf drive#{drive}, file:{adf} start.')
        threading.Thread(target=self.Disk2AdfWorker, args=(drive, adf)).start()
        return
    def Disk2AdfWorker(self, drive, adf):
        try:
            self._disk2adf(drive, adf)
        except BaseException as e:
            self.XferFailed(e)
        return
    def _disk2adf(self, drive, adf):
        wx.CallAfter(self.UpdateProgressRange, 159)
        diskdump = bytearray()
        self.fxio.setdev(*self.getdev(drive))
        for track in range(0, 160):
            wx.CallAfter(self.UpdateProgressValue, track)
            cyl = track // 2
            side = track % 2
            if self.abort.is_set():
                wx.CallAfter(self.UpdateStatus, "UserStop.")
                print("\nUser stopped.")
                self.fxio.motoroff()
                wx.CallAfter(self.Stop)
                return
            print(f'Reading   Cyl:{cyl:02} Side:{side}', end='\r', flush=True)
            wx.CallAfter(self.UpdateTrack, cyl, side, "Read")
            self.fxio.settrack(track)
            retry = 0
            while ioerr := self.fxio.trackread():
                if ioerr == self.fxio.TDERR_DiskChanged:
                    wx.CallAfter(self.UpdateStatus, "NoFloppy?")
                    print("\nTDERR_DiskChanged.")
                    self.fxio.motoroff()
                    wx.CallAfter(self.Stop)
                    return
                else:
                    wx.CallAfter(self.UpdateStatus, f"{ioerr:02X}h Try#{retry}")
                    print(f'Read IO ERROR {ioerr:02X}h @ Cyl:{cyl:02} Side:{side}')
                    retry += 1
                    if retry > self.disk2adfmaxretries:
                        wx.CallAfter(self.UpdateStatus, f"RdErr: {ioerr:02X}h")
                        print("Track retry limit exceeded. Giving up.")
                        self.fxio.motoroff()
                        wx.CallAfter(self.Stop)
                        return
                    print(f'retry {retry} of {self.disk2adfmaxretries}...')
            if self.abort.is_set():
                wx.CallAfter(self.UpdateStatus, "UserStop.")
                print("\nUser stopped.")
                self.fxio.motoroff()
                wx.CallAfter(self.Stop)
                return
            wx.CallAfter(self.UpdateTrack, cyl, side, "Xfer")
            trackdump = self.fxio.recvbuffer()
            wx.CallAfter(self.UpdateCrc, self.fxio.lastcrc)
            diskdump += trackdump
        wx.CallAfter(self.UpdateTrack, 0, 0, "Seek")
        self.fxio.settrack(0)
        self.fxio.seek()
        print("Done     ")
        self.fxio.motoroff()
        if self.abort.is_set():
            wx.CallAfter(self.UpdateStatus, "UserStop.")
            print("\nUser stopped.")
            wx.CallAfter(self.Stop)
            return
        wx.CallAfter(self.UpdateStatus, "Saving")
        print(f'Saving as "{adf}".')
        try:
            with open(adf, "wb") as fh:
                fh.write(diskdump)
            print("ADF Saved.")
            wx.CallAfter(self.UpdateStatus, "Done.")
        except:
            print("Error writing adf file.")
            wx.CallAfter(self.UpdateStatus, "FileError.")
        wx.CallAfter(self.Stop)
        return
