import atexit
import os
import time
import threading
import serial
import serial.tools.list_ports
import wx
from ..romwack import RomWack
from ..sad import SAD
from ..execlibrary import ExecLibrary
from ..executils import ExecUtils
from ..snippets import AmigaSnippets
from ..resources import asmpresent, asmtext
from ..serialrate import rateforserper, serperforrate, usablerate
class SetupDialog(wx.Frame):
    #Targets behind the Xfer Baudrate choice, in its order; each serper is derived from the machine's own clock.
    XFERRATES = [9600, 19200, 38400, 57600, 115200, 512000]
    #9600 keeps the ROM's own SERPER: RawIOInit forces 372 on every entry.
    ROMSERPER = 372
    def __init__(self, endcallback, version):
        self.endcallback = endcallback
        self.version = version
        #ConnectFailed reads it, and a failure handler that raises is worse than the failure.
        self.ser = None
        self.syncabort = threading.Event()
        super().__init__(None, id=wx.ID_ANY, title=f"amigaXfer {version} Setup", pos=wx.DefaultPosition, size=wx.Size(512, 225), style=wx.DEFAULT_FRAME_STYLE | wx.TAB_TRAVERSAL)
        self.SetSizeHints(wx.DefaultSize, wx.DefaultSize)
        self.SetBackgroundColour(wx.SystemSettings.GetColour(wx.SYS_COLOUR_3DLIGHT))
        bSizer1 = wx.BoxSizer(wx.VERTICAL)
        gbSizer1 = wx.GridBagSizer(0, 0)
        gbSizer1.SetFlexibleDirection(wx.BOTH)
        gbSizer1.SetNonFlexibleGrowMode(wx.FLEX_GROWMODE_SPECIFIED)
        self.m_portmsg = wx.StaticText(self, wx.ID_ANY, u"Port", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_portmsg.Wrap(-1)
        gbSizer1.Add(self.m_portmsg, wx.GBPosition(0, 0), wx.GBSpan(1, 1), wx.ALL | wx.ALIGN_CENTER_VERTICAL | wx.ALIGN_RIGHT, 5)
        m_portChoices = [port for (port,desc,hwid) in serial.tools.list_ports.comports()]
        m_portChoices.reverse()
        self.m_port = wx.ComboBox(self, wx.ID_ANY, wx.EmptyString, wx.DefaultPosition, wx.DefaultSize, m_portChoices, 0)
        self.m_port.SetSelection(0)
        gbSizer1.Add(self.m_port, wx.GBPosition(0, 1), wx.GBSpan(1, 1), wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_baudratemsg = wx.StaticText(self, wx.ID_ANY, u"Xfer Baudrate", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_baudratemsg.Wrap(-1)
        gbSizer1.Add(self.m_baudratemsg, wx.GBPosition(1, 0), wx.GBSpan(1, 1), wx.ALL | wx.ALIGN_CENTER_VERTICAL | wx.ALIGN_RIGHT, 5)
        #256k is gone: serper 13 lands 9% from anything a standard-rates-only port offers, and nothing between 115200 and 512k does better.
        m_baudrateChoices = [u"9600", u"19200", u"38400", u"57600", u"115200", u"512k"]
        self.m_baudrate = wx.Choice(self, wx.ID_ANY, wx.DefaultPosition, wx.DefaultSize, m_baudrateChoices, 0)
        self.m_baudrate.SetSelection(4)
        gbSizer1.Add(self.m_baudrate, wx.GBPosition(1, 1), wx.GBSpan(1, 1), wx.ALL, 5)
        bSizer1.Add(gbSizer1, 0, wx.EXPAND, 5)
        m_debuggerChoices = [u"RomWack (exec v37-)", u"SAD (exec v39+)"]
        self.m_debugger = wx.RadioBox(self, wx.ID_ANY, u"Debugger", wx.DefaultPosition, wx.DefaultSize, m_debuggerChoices, 1, wx.RA_SPECIFY_ROWS)
        self.m_debugger.SetSelection(0)
        bSizer1.Add(self.m_debugger, 0, wx.ALL | wx.EXPAND, 5)
        wSizer1 = wx.WrapSizer(wx.HORIZONTAL, wx.WRAPSIZER_DEFAULT_FLAGS)
        self.m_crashstrap = wx.CheckBox(self, wx.ID_ANY, u"CrashStrap", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_crashstrap.SetToolTip(u"Refer to bootstrap doc")
        self.m_crashstrap.Bind(wx.EVT_CHECKBOX, self.onCheckBox)
        wSizer1.Add(self.m_crashstrap, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_resetfirst = wx.CheckBox(self, wx.ID_ANY, u"ResetFirst", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_resetfirst.SetToolTip(u"Reboots for cleaner env")
        self.m_resetfirst.Bind(wx.EVT_CHECKBOX, self.onCheckBox)
        wSizer1.Add(self.m_resetfirst, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_paranoid = wx.CheckBox(self, wx.ID_ANY, u"Paranoid", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_paranoid.SetToolTip(u"AmigaSnippets verifyuse (slow)")
        wSizer1.Add(self.m_paranoid, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_debug = wx.CheckBox(self, wx.ID_ANY, u"Debug", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_debug.SetToolTip(u"Extra debug text")
        wSizer1.Add(self.m_debug, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_logwindow = wx.CheckBox(self, wx.ID_ANY, u"LogWindow", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_logwindow.SetToolTip(u"Redirect log to a window")
        self.m_logwindow.SetValue(True)
        wSizer1.Add(self.m_logwindow, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        bSizer1.Add(wSizer1, 1, wx.EXPAND, 5)
        wSizer14 = wx.WrapSizer(wx.HORIZONTAL, wx.WRAPSIZER_DEFAULT_FLAGS)
        self.m_quit = wx.Button(self, wx.ID_ANY, u"Quit", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_quit.Bind(wx.EVT_BUTTON, self.onQuitPressed)
        wSizer14.Add(self.m_quit, 0, wx.ALL|wx.ALIGN_CENTER_VERTICAL|wx.ALIGN_CENTER_HORIZONTAL, 5)
        self.m_about = wx.Button(self, wx.ID_ANY, u"About", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_about.Bind(wx.EVT_BUTTON, self.onAbout)
        wSizer14.Add(self.m_about, 0, wx.ALL|wx.ALIGN_CENTER_VERTICAL|wx.ALIGN_CENTER_HORIZONTAL, 5)
        self.m_connect = wx.Button(self, wx.ID_ANY, u"Connect", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_connect.Bind(wx.EVT_BUTTON, self.DebuggerConnect)
        wSizer14.Add(self.m_connect, 0, wx.ALL|wx.ALIGN_CENTER_VERTICAL|wx.ALIGN_CENTER_HORIZONTAL, 5)
        bSizer1.Add(wSizer14, 0, wx.ALIGN_RIGHT, 5)
        self.SetSizer(bSizer1)
        self.Layout()
        self.Fit()
        self.Centre(wx.BOTH)
        self.Bind(wx.EVT_CLOSE, self.onClose)
        return
    def onCheckBox(self, event):
        self.Enablement(True)
        return
    def onClose(self, event):
        if event.CanVeto():
            event.Veto()
        self.Quit()
        return
    def onQuitPressed(self, event):
        self.Quit()
        return
    def Quit(self):
        self.syncabort.set()
        wx.Exit()
        return
    def onAbout(self, event):
        app = wx.GetApp()
        app.ShowAboutDialog()
        return
    def ConnectFailed(self, text):
        #Cancel reaches the workers as a failed sync, since that wait is deliberately unbounded and the button is its only bound. The app is on its way out, so it wants no error box.
        if self.syncabort.is_set():
            return
        #The port is the workers' from the moment it opens, so a failure has to give it back: Enablement(True) offers a retry, and an exclusive open would refuse one.
        print(f"\nCONNECT FAILED: {text}")
        if self.ser is not None:
            try:
                self.ser.close()
            except BaseException:
                pass
            self.ser = None
        wx.CallAfter(self.DebuggerConnectFail, f"Could not reach the debugger.\n\n{text}")
        return
    def DebuggerConnectFail(self, text=None):
        if text is None:
            text = "Serial port could not be opened.\n\nWrong serial port or incompatible baudrate\n\nNote the standard PC serial port is limited to 115200. For higher speeds, use USB-serial adapters."
        wx.MessageBox(text, "ERROR", wx.OK|wx.ICON_ERROR)
        self.Enablement(True)
        return
    def Enablement(self, enable):
        crashstrap = self.m_crashstrap.GetValue()
        self.m_debugger.Enable(enable)
        self.m_paranoid.Enable(enable)
        self.m_debug.Enable(enable)
        self.m_crashstrap.Enable(enable)
        self.m_logwindow.Enable(enable)
        self.m_connect.Enable(enable)
        self.m_about.Enable(enable)
        self.m_port.Enable(enable)
        self.m_portmsg.Enable(enable)
        if crashstrap:
            self.m_resetfirst.Enable(False)
        else:
            self.m_resetfirst.Enable(enable)
        if not crashstrap:
            self.m_baudrate.Enable(enable)
            self.m_baudratemsg.Enable(enable)
        else:
            self.m_baudrate.Enable(False)
            self.m_baudratemsg.Enable(False)
        return
    def DebuggerConnect(self, event): #Using name "Connect" would painfully override wx.
        self.Enablement(False)
        serialdev = self.m_port.GetValue()
        baudrate = self.m_baudrate.GetSelection()
        debugger = self.m_debugger.GetSelection()
        paranoid = self.m_paranoid.GetValue()
        debug = self.m_debug.GetValue()
        logwindow = self.m_logwindow.GetValue()
        crashstrap = self.m_crashstrap.GetValue()
        resetfirst = self.m_resetfirst.GetValue()
        if crashstrap:
            resetfirst = True
        if logwindow:
            wx.GetApp().RedirectStdio()
        print(f'AmigaXfer version {self.version}.')
        missing = False
        for asmfile in asmtext("nativeobjs.list").split():
            if not asmpresent(asmfile):
                missing = True
                print(f"Object file {asmfile} is missing.")
        if missing:
            wx.MessageBox("Some m68k object files are missing.\n\nBuild missing objects or copy them from matching Windows binary release archive.\n\namigaXfer might work partially or not at all until resolved.", "ERROR", wx.OK|wx.ICON_ERROR)
        print(f'port {serialdev}, baud {baudrate}, debugger {debugger}, paranoid {paranoid}, debug {debug}, resetfirst {resetfirst}, crashstrap {crashstrap}')
        if crashstrap:
            print("*** CrashStrap mode: Refer to bootstrapping documentation.")
            print("Overriding settings for safety. Serial will run at 9600.")
            baudrate = 0
            #debug = True
            paranoid = False
            try:
                ser = serial.serial_for_url(serialdev, baudrate=9600, timeout=None, exclusive=True)
            except:
                print("Serial device could not be opened.")
                wx.CallAfter(self.DebuggerConnectFail)
                return
        else:
            try:
                #The link itself runs at the debugger's own rate; the transfer rate is settled later, where an unreachable one falls back instead of failing the connect.
                ser = serial.serial_for_url(serialdev, baudrate=9600, timeout=None, exclusive=True)
            except:
                print(f"Serial device {serialdev} could not be opened.")
                wx.CallAfter(self.DebuggerConnectFail)
                return
        print("Serial device opened.")
        self.ser = ser
        if resetfirst:
            threading.Thread(target=self.ResetFirstWorker, args=(baudrate, debugger, paranoid, debug, resetfirst, crashstrap)).start()
        else:
            threading.Thread(target=self.DebuggerConnectWorker, args=(baudrate, debugger, paranoid, debug, resetfirst, crashstrap)).start()
        return
    def DebuggerConnectWorker(self, baudrate, debugger, paranoid, debug, resetfirst, crashstrap):
        try:
            self._connect(baudrate, debugger, paranoid, debug, resetfirst, crashstrap)
        except BaseException as error:
            self.ConnectFailed(f"{type(error).__name__}: {error}")
        return
    def _connect(self, baudrate, debugger, paranoid, debug, resetfirst, crashstrap):
        if resetfirst:
            print('Syncing with debugger.')
        else:
            print('Syncing with debugger. Please have Amiga enter debugger now. Refer to README for help.')
        if debugger==0:
            self.debugger = RomWack(syncabort=self.syncabort, serial=self.ser, Debug=debug)
        elif debugger==1:
            self.debugger = SAD(syncabort=self.syncabort, serial=self.ser, Debug=debug)
        amiga = self.debugger
        if amiga.debugger == "SAD":
            print(f'In SAD debugger. Bugged: {amiga.sadbug}. Entry: {amiga.entry}.')
        else:
            print(f"In {amiga.debugger} debugger.")
        execlib = ExecLibrary(amiga)
        self.execlib = execlib
        print(f'Exec v{execlib.version}.{execlib.revision}. Base at {hex(execlib.base)}.')
        execlib.sessiondisable() #romwack/sad unreliable at wire speed if interrupts on, on 000/010 7MHz.
        atexit.register(execlib.sessionenable)
        print("Disable.")
        if amiga.debugger == "SAD":
            execlib.enterdebugloop()
        clkpal = execlib.is_pal()
        target = self.XFERRATES[baudrate]
        serper = self.ROMSERPER if target == 9600 else serperforrate(target, clkpal)
        baudrate = usablerate(self.ser, rateforserper(serper, clkpal))
        readmemserper=serper
        writememserper=serper
        readmembaudrate=baudrate
        writemembaudrate=baudrate
        print(f'clkpal: {clkpal}, SERPER: {serper}, baud: {baudrate}')
        print(f'AmigaSnippets initialization start.')
        snip = AmigaSnippets(
            debugger=amiga,
            serial=self.ser,
            execlib=execlib,
            allocmem=execlib.AllocMem,
            verifyupload=True,
            verifyuse=paranoid,
            debug=debug,
            serper=serper,
            baudrate=baudrate,
            readmemserper=readmemserper,
            readmembaudrate=readmembaudrate,
            writememserper=writememserper,
            writemembaudrate=writemembaudrate)
        if snip.reusing:
            print("Reusing snippets.")
        else:
            print("Bootstrapped snippets.")
        self.snip = snip
        wx.CallAfter(self.endcallback, self.ser, self.debugger, self.execlib, self.snip, resetfirst, crashstrap)
        return
    def ResetFirstWorker(self, baudrate, debugger, paranoid, debug, resetfirst, crashstrap):
        try:
            self._resetfirst(baudrate, debugger, paranoid, debug, resetfirst, crashstrap)
        except BaseException as error:
            self.ConnectFailed(f"{type(error).__name__}: {error}")
        return
    def _resetfirst(self, baudrate, debugger, paranoid, debug, resetfirst, crashstrap):
        ser = self.ser
        if crashstrap:
            print("Waiting for Amiga to enter unrecoverable alert routine (the blink + reboot + guru sort).")
            while not ser.in_waiting:
                if self.syncabort.is_set():
                    return
                ser.write(b'\x7F')
                time.sleep(0.3)
            print("Amiga is alive. Attempting debugger entry.")
        else:
            print('Syncing with debugger. Please have Amiga enter debugger now. Refer to README for help.')
        if debugger==0:
            amiga = RomWack(syncabort=self.syncabort, serial=self.ser, Debug=debug)
        elif debugger==1:
            amiga = SAD(syncabort=self.syncabort, serial=self.ser, Debug=debug)
        if amiga.debugger == "SAD":
            print(f'In SAD debugger. Bugged: {amiga.sadbug}. Entry: {amiga.entry}.')
        else:
            print(f"In {amiga.debugger} debugger.")
        print("Obtaining exec.library base and probing.")
        execlib = ExecLibrary(amiga)
        print(f'Exec v{execlib.version}.{execlib.revision}. Base at {hex(execlib.base)}.')
        print("Setting up CoolCapture.")
        amiga.poke32(execlib.base+execlib.CoolCapture, execlib.base+execlib.LVODebug)
        print("Updating sysvars checksum.")
        execlib.sysvarschksum()
        print("Clearing 'HELP' guru flag.")
        amiga.poke32(0, 0) #clear 'HELP' guru flag.
        print("Rebooting Amiga.")
        amiga.reboot()
        print("Waiting for debugger to show up.")
        if debugger==0:
            amiga = RomWack(syncabort=self.syncabort, serial=self.ser, Debug=debug)
        elif debugger==1:
            amiga = SAD(syncabort=self.syncabort, serial=self.ser, Debug=debug)
        if amiga.debugger == "SAD":
            print(f'In SAD debugger. Bugged: {amiga.sadbug}. Entry: {amiga.entry}.')
        else:
            print(f"In {amiga.debugger} debugger.")
        oldbase = execlib.base
        #Every libcall below goes through the debugger the ExecLibrary was built on, and that one's entry context died with the reboot.
        execlib = ExecLibrary(amiga)
        if execlib.base != oldbase:
            self.ConnectFailed(f"ExecBase moved from {oldbase:#x} to {execlib.base:#x}: the reboot rebuilt exec, so this entry is not our CoolCapture.")
            return
        executil = ExecUtils(debugger=amiga, execlib=execlib)
        try:
            if execlib.version < 36:
                print("Patching table of residents to disable strap.")
                executil.removeresident("strap")
            else:
                print("Preparing resident module structure with init pointing to Debug().")
                #Allocate chip just to ensure addr MSB is not set, as that has special meaning in resident table.
                debugromtag = execlib.AllocMem(execlib.rt_sizeof, execlib.MEMF_CLEAR|execlib.MEMF_CHIP)
                amiga.poke16(debugromtag+execlib.rt_MatchWord, execlib.RTC_MATCHWORD)
                amiga.poke32(debugromtag+execlib.rt_MatchTag, debugromtag)
                amiga.poke8(debugromtag+execlib.rt_Flags, 1)
                amiga.poke8(debugromtag+execlib.rt_Version, execlib.version) #not actually needed as far as I can tell, but polite.
                amiga.poke32(debugromtag+execlib.rt_Init, amiga.execdebug)
                print("Patching table of residents to replace strap with the prepared resident module.")
                executil.replaceresident("strap", debugromtag)
        except LookupError as error:
            self.ConnectFailed(f"{error} Amiga left halted.")
            return
        print("Releasing Amiga.")
        if execlib.version < 36:
            print("If all went well, without strap, Amiga will call Debug() after resident initialization.")
        else:
            print("If all went well, in place of strap, Amiga will call Debug() during resident initialization.")
        amiga.resume()
        self.DebuggerConnectWorker(baudrate, debugger, paranoid, debug, resetfirst, crashstrap)
        return
