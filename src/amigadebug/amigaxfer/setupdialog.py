import atexit
import json
import os
import re
import sys
import threading
import serial.tools.list_ports
import wx
from ..crashstrap import DELCHAR, armcoolcapture, disablestrap, waitforentry
from ..debugentry import strappark
from ..debugger import DebuggerLinkError
from ..resources import asmpresent, asmtext
from ..serialrate import serperforrate
from ..session import Session
#USB serial bridges by vendor and product ID, each under the name its family shares; a product text that names the very chip says more.
BRIDGES = {(0x0403, 0x6001): "FT232", (0x0403, 0x6010): "FT2232", (0x0403, 0x6011): "FT4232", (0x0403, 0x6014): "FT232H", (0x0403, 0x6015): "FT-X", (0x10C4, 0xEA60): "CP210x", (0x10C4, 0xEA70): "CP2105", (0x10C4, 0xEA71): "CP2108", (0x1A86, 0x7523): "CH340", (0x1A86, 0x5523): "CH341", (0x1A86, 0x55D4): "CH9102", (0x067B, 0x2303): "PL2303"}
#Chips good for the 512k choice: FTDI's, and the CP210x family but for the CP2101. Windows names most of that family only as CP210x.
FASTCHIPS = re.compile(r"FT|CP210(?!1)")
def chipname(port):
    #The chip behind a port: by its USB IDs, and by what its text names where a family shares them. None for a port that is no known bridge.
    family = BRIDGES.get((port.vid, port.pid))
    if family is None:
        return None
    named = re.search(family[:2] + r"\d{3,4}[A-Z]{0,2}\b", port.product or port.description or "")
    return named.group(0) if named else family
def portlabel(port, chip):
    #The device with what the system says of it: the product rather than the description where there is one (Linux's description says it twice), the chip where that text does not name it, then the adapter's own serial number.
    what = port.product or port.description
    #Windows ends its description with the device's name again.
    what = "" if not what or what in ("n/a", port.name) else re.sub(r"\s*\(COM\d+\)$", "", what)
    if chip and chip not in what:
        what = f"{chip}: {what}" if what else chip
    if port.serial_number:
        what = f"{what}, s/n {port.serial_number}" if what else f"s/n {port.serial_number}"
    return f"{port.device} - {what}" if what else port.device
def portrows(ports):
    #(label, device, chip, what finds the adapter again) for each port, the likeliest first: known bridges, other USB devices, what the system identifies at all, then the bare names; each group in the order of its numbers.
    rows = []
    for port in ports:
        chip = chipname(port)
        rank = 0 if chip else 1 if port.vid is not None else 2 if port.hwid not in (None, "n/a") else 3
        order = [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", port.device)]
        rows.append((rank, order, portlabel(port, chip), port.device, chip, {"device": port.device, "vid": port.vid, "pid": port.pid, "serial": port.serial_number}))
    return [row[2:] for row in sorted(rows, key=lambda row: row[:2])]
def findport(saved, identities):
    #Where the adapter last connected through is now: by its USB IDs and serial number, as a device's name moves, its old name deciding among several. What had no IDs, a typed URL among it, stands as it was. None for an adapter that is gone.
    if saved.get("vid") is None:
        return saved["device"]
    found = [device for (device, identity) in identities.items() if (identity["vid"], identity["pid"], identity["serial"]) == (saved["vid"], saved.get("pid"), saved.get("serial"))]
    return saved["device"] if saved["device"] in found else found[0] if found else None
def settingsfile():
    #Each platform's own place for a program's settings.
    if sys.platform == "win32":
        return os.path.join(os.environ["APPDATA"], "amigaXfer", "settings.json")
    if sys.platform == "darwin":
        return os.path.expanduser("~/Library/Application Support/amigaXfer/settings.json")
    return os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "amigaxfer", "settings.json")
def loadsettings():
    #Nothing where there is no file, or one that does not read as settings.
    try:
        with open(settingsfile()) as source:
            settings = json.load(source)
    except (OSError, ValueError):
        return {}
    return settings if isinstance(settings, dict) else {}
def savesettings(settings):
    path = settingsfile()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    #Whole or not at all: a file cut short would read as no settings.
    with open(f"{path}.new", "w") as out:
        json.dump(settings, out, indent=1)
    os.replace(f"{path}.new", path)
    return
def closeleft(session):
    #Every exit closes the port with the session, or with the reboot that ends it; what is still open is left as it was found, halted at its debugger or, where Wake took it, running.
    if session.serial.is_open:
        session.close(free=False)
    return
#Every session an exit owes that close, oldest first: Python's own exit runs it for each, and so must the exit after a lost display, which GTK makes with no exit function run.
sessions = []
def closeatexit(session):
    sessions.append(session)
    atexit.register(closeleft, session)
    return
def closefailed():
    #A Connect that failed with its session up still holds the port. Left to the next one, since over a dead link the close takes over a minute, which the error message would wait for.
    for session in sessions:
        if session.serial.is_open:
            print("Closing the failed connection.")
        try:
            closeleft(session)
        except Exception as error:
            print(f"It did not close cleanly: {error}")
        finally:
            session.serial.close()
    return
class SetupDialog(wx.Frame):
    #Targets behind the Xfer Baudrate choice, in its order; each serper is derived from the machine's own clock.
    XFERRATES = [9600, 19200, 38400, 57600, 115200, 512000]
    #9600 keeps the ROM's own SERPER: RawIOInit forces 372 on every entry.
    ROMSERPER = 372
    #The Debugger choice's backends, in its order.
    DEBUGGERS = ["romwack", "sad"]
    #What a failed connect says of the other choice, in the same order.
    OTHERS = ["RomWack was the debugger chosen. Kickstart 3.0 and 3.1 have SAD instead.", "SAD was the debugger chosen. Kickstart 1.x, 2.x, 3.1.4 and 3.2 have RomWack instead."]
    #What it says of the Wake box, unticked and ticked.
    WAKES = ["Wake was not ticked. An Amiga that is running is at no debugger's prompt: where setrbf has been run on it, Wake takes it over.", "Wake was ticked. A running Amiga answers it only where setrbf has been run on it since its last reset."]
    #What it says of a rate the session warns of, in the session's words.
    FAST = "In some video modes, serial above 115200 might be unreliable."
    def __init__(self, endcallback, version):
        self.endcallback = endcallback
        self.version = version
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
        saved = loadsettings()
        #Each port's device by what the box shows for it, and each device's chip and what finds its adapter again.
        (self.ports, self.chips, self.identities) = ({}, {}, {})
        for (label, device, chip, identity) in portrows(serial.tools.list_ports.comports()):
            (self.ports[label], self.chips[device], self.identities[device]) = (device, chip, identity)
        self.m_port = wx.ComboBox(self, wx.ID_ANY, wx.EmptyString, wx.DefaultPosition, wx.DefaultSize, list(self.ports), 0)
        #The port last connected through, as it is found now, and the rate it was connected at.
        lastport = saved.get("port")
        self.lastport = findport(lastport, self.identities) if isinstance(lastport, dict) and isinstance(lastport.get("device"), str) else None
        self.lastrate = self.XFERRATES.index(saved["rate"]) if saved.get("rate") in self.XFERRATES else None
        #As the CLI's --serial default, then the port last connected through, then the likeliest adapter; a URL is taken as typed.
        if os.environ.get("AMIGADEBUG_SERIAL"):
            self.m_port.SetValue(os.environ["AMIGADEBUG_SERIAL"])
        elif self.lastport:
            self.m_port.SetValue(next((label for (label, device) in self.ports.items() if device == self.lastport), self.lastport))
        elif self.ports:
            self.m_port.SetSelection(0)
        gbSizer1.Add(self.m_port, wx.GBPosition(0, 1), wx.GBSpan(1, 1), wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_baudratemsg = wx.StaticText(self, wx.ID_ANY, u"Xfer Baudrate", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_baudratemsg.Wrap(-1)
        gbSizer1.Add(self.m_baudratemsg, wx.GBPosition(1, 0), wx.GBSpan(1, 1), wx.ALL | wx.ALIGN_CENTER_VERTICAL | wx.ALIGN_RIGHT, 5)
        #256k is gone: serper 13 lands 9% from anything a standard-rates-only port offers, and nothing between 115200 and 512k does better.
        m_baudrateChoices = [u"9600", u"19200", u"38400", u"57600", u"115200", u"512k"]
        #Each choice's SERPER and rate for the session, in the box's order.
        self.rates = [(self.ROMSERPER, None if rate == 9600 else rate) for rate in self.XFERRATES]
        #As the CLI's --serper default, in a choice of its own.
        envserper = os.environ.get("AMIGADEBUG_SERPER")
        if envserper is not None:
            if envserper.isdigit() and int(envserper) <= 0xFFFF:
                self.rates.append((int(envserper), None))
                m_baudrateChoices.append(f"SERPER {int(envserper)} ($AMIGADEBUG_SERPER)")
            else:
                wx.MessageBox(f"$AMIGADEBUG_SERPER is {envserper!r}, which is no SERPER value (0 to 65535), so the rate box has no choice for it.", "amigaXfer", wx.OK | wx.ICON_WARNING)
        self.m_baudrate = wx.Choice(self, wx.ID_ANY, wx.DefaultPosition, wx.DefaultSize, m_baudrateChoices, 0)
        #The environment's choice stands whatever the port; any other follows the port until one is picked by hand.
        self.ratepicked = len(self.rates) > len(self.XFERRATES)
        self.m_baudrate.SetSelection(len(self.rates) - 1 if self.ratepicked else self.PortRate())
        self.m_baudrate.Bind(wx.EVT_CHOICE, self.onRate)
        self.m_port.Bind(wx.EVT_COMBOBOX, self.onPort)
        self.m_port.Bind(wx.EVT_TEXT, self.onPort)
        gbSizer1.Add(self.m_baudrate, wx.GBPosition(1, 1), wx.GBSpan(1, 1), wx.ALL, 5)
        bSizer1.Add(gbSizer1, 0, wx.EXPAND, 5)
        m_debuggerChoices = [u"RomWack (Kickstart 1.x, 2.x, 3.1.4, 3.2)", u"SAD (Kickstart 3.0, 3.1)"]
        self.m_debugger = wx.RadioBox(self, wx.ID_ANY, u"Debugger", wx.DefaultPosition, wx.DefaultSize, m_debuggerChoices, 1, wx.RA_SPECIFY_ROWS)
        self.m_debugger.SetSelection(self.DEBUGGERS.index(saved["debugger"]) if saved.get("debugger") in self.DEBUGGERS else 0)
        bSizer1.Add(self.m_debugger, 0, wx.ALL | wx.EXPAND, 5)
        wSizer1 = wx.WrapSizer(wx.HORIZONTAL, wx.WRAPSIZER_DEFAULT_FLAGS)
        self.m_crashstrap = wx.CheckBox(self, wx.ID_ANY, u"CrashStrap", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_crashstrap.SetToolTip(u"Takes over an Amiga with no bootable disk as it crashes (see the README)")
        self.m_crashstrap.Bind(wx.EVT_CHECKBOX, self.onCheckBox)
        wSizer1.Add(self.m_crashstrap, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_resetfirst = wx.CheckBox(self, wx.ID_ANY, u"ResetFirst", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_resetfirst.SetToolTip(u"Reboots for cleaner env")
        self.m_resetfirst.Bind(wx.EVT_CHECKBOX, self.onCheckBox)
        wSizer1.Add(self.m_resetfirst, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_wake = wx.CheckBox(self, wx.ID_ANY, u"Wake", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_wake.SetToolTip(u"Takes over a running Amiga through setrbf, where that has been run on it")
        self.m_wake.SetValue(saved.get("wake") is True)
        wSizer1.Add(self.m_wake, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        bSizer1.Add(wSizer1, 0, wx.EXPAND, 5)
        #The ways in on a row of their own, what a session is made with on the next.
        wSizer2 = wx.WrapSizer(wx.HORIZONTAL, wx.WRAPSIZER_DEFAULT_FLAGS)
        self.m_paranoid = wx.CheckBox(self, wx.ID_ANY, u"Paranoid", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_paranoid.SetToolTip(u"Checks each routine on the Amiga before every run (slow)")
        self.m_paranoid.SetValue(saved.get("paranoid") is True)
        wSizer2.Add(self.m_paranoid, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_debug = wx.CheckBox(self, wx.ID_ANY, u"Debug", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_debug.SetToolTip(u"Extra debug text")
        self.m_debug.SetValue(saved.get("debug") is True)
        wSizer2.Add(self.m_debug, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_logwindow = wx.CheckBox(self, wx.ID_ANY, u"LogWindow", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_logwindow.SetToolTip(u"Redirect log to a window")
        self.m_logwindow.SetValue(saved.get("logwindow") is not False)
        wSizer2.Add(self.m_logwindow, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_setclock = wx.CheckBox(self, wx.ID_ANY, u"SetClock", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_setclock.SetToolTip(u"Sets the Amiga's system time from this computer's")
        self.m_setclock.SetValue(saved.get("setclock") is not False)
        wSizer2.Add(self.m_setclock, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        bSizer1.Add(wSizer2, 1, wx.EXPAND, 5)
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
    def Adapter(self):
        #The listed device behind what the port box holds: an item's own, or the one a typed path leads to, as /dev/serial/by-id's names do. None for anything else typed.
        value = self.m_port.GetValue()
        device = self.ports.get(value, value)
        return next((each for each in (device, os.path.realpath(device)) if each in self.chips), None)
    def PortRate(self):
        #The rate last connected at through this port, else 512k on a chip good for it, else 115200.
        adapter = self.Adapter()
        if self.lastrate is not None and (adapter or self.m_port.GetValue()) == self.lastport:
            return self.lastrate
        return self.XFERRATES.index(512000 if FASTCHIPS.match(self.chips.get(adapter) or "") else 115200)
    def onPort(self, event):
        if not self.ratepicked:
            self.m_baudrate.SetSelection(self.PortRate())
        return
    def onRate(self, event):
        self.ratepicked = True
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
    def Failed(self, error, debugger, wake, baudrate):
        text = f"{type(error).__name__}: {error}"
        #A link error is the debugger not answering as the chosen one would, which the other choice is the likeliest cure for, and the Wake box the next.
        if isinstance(error, DebuggerLinkError):
            text += f"\n\n{self.OTHERS[debugger]}\n\n{self.WAKES[wake]}"
            (serper, rate) = self.rates[baudrate]
            if (serper if rate is None else serperforrate(rate, True)) < serperforrate(115200, True):
                text += f"\n\n{self.FAST}"
        self.ConnectFailed(text)
        return
    def ConnectFailed(self, text):
        #Cancel reaches the workers as a failed sync, since that wait is deliberately unbounded and the button is its only bound. The app is on its way out, so it wants no error box.
        if self.syncabort.is_set():
            return
        print(f"\nCONNECT FAILED: {text}")
        wx.CallAfter(self.DebuggerConnectFail, f"Could not reach the debugger.\n\n{text}")
        return
    def DebuggerConnectFail(self, text):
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
        self.m_setclock.Enable(enable)
        #CrashStrap and ResetFirst each begin with a reset of their own.
        self.m_wake.Enable(enable and not crashstrap and not self.m_resetfirst.GetValue())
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
        serialdev = self.ports.get(self.m_port.GetValue(), self.m_port.GetValue())
        baudrate = self.m_baudrate.GetSelection()
        debugger = self.m_debugger.GetSelection()
        paranoid = self.m_paranoid.GetValue()
        debug = self.m_debug.GetValue()
        logwindow = self.m_logwindow.GetValue()
        setclock = self.m_setclock.GetValue()
        wake = self.m_wake.GetValue()
        #What a connect that succeeds remembers: the dialog as it stands, less CrashStrap and ResetFirst, and less a rate the environment gave.
        adapter = self.Adapter()
        self.remember = {"port": self.identities[adapter] if adapter else {"device": serialdev}, "rate": self.XFERRATES[baudrate] if baudrate < len(self.XFERRATES) else None, "debugger": self.DEBUGGERS[debugger], "paranoid": paranoid, "debug": debug, "logwindow": logwindow, "setclock": setclock, "wake": wake}
        crashstrap = self.m_crashstrap.GetValue()
        resetfirst = self.m_resetfirst.GetValue()
        if crashstrap:
            resetfirst = True
        wake = wake and not resetfirst
        #Once: every call makes another window, and a failed connect comes back here.
        if logwindow and not wx.GetApp().stdioWin:
            wx.GetApp().RedirectStdio()
        print(f'AmigaXfer version {self.version}.')
        missing = False
        for asmfile in asmtext("nativeobjs.list").split():
            if not asmpresent(asmfile):
                missing = True
                print(f"Object file {asmfile} is missing.")
        if missing:
            wx.MessageBox("Some m68k object files are missing.\n\nBuild missing objects or copy them from matching Windows binary release archive.\n\namigaXfer might work partially or not at all until resolved.", "ERROR", wx.OK|wx.ICON_ERROR)
        print(f'port {serialdev}, baud {baudrate}, debugger {debugger}, paranoid {paranoid}, debug {debug}, resetfirst {resetfirst}, crashstrap {crashstrap}, setclock {setclock}, wake {wake}')
        if crashstrap:
            print("*** CrashStrap mode: Refer to bootstrapping documentation.")
            print("Overriding settings for safety. Serial will run at 9600.")
            baudrate = 0
            #debug = True
            paranoid = False
        if resetfirst:
            threading.Thread(target=self.ResetFirstWorker, args=(serialdev, baudrate, debugger, paranoid, debug, resetfirst, crashstrap, setclock)).start()
        else:
            threading.Thread(target=self.DebuggerConnectWorker, args=(serialdev, baudrate, debugger, paranoid, debug, resetfirst, crashstrap, setclock, wake)).start()
        return
    def DebuggerConnectWorker(self, port, baudrate, debugger, paranoid, debug, resetfirst, crashstrap, setclock, wake):
        try:
            closefailed()
            self._connect(port, baudrate, debugger, paranoid, debug, resetfirst, crashstrap, setclock, wake)
        except BaseException as error:
            self.Failed(error, debugger, wake, baudrate)
        return
    def _report(self, session):
        amiga = session.amiga
        if session.proxy and amiga.woken and amiga.live:
            #Asking the stand-in for a debugger's own facts would send the machine to one.
            print("Woken through setrbf into the call proxy: no debugger is attached.")
        elif amiga.debugger == "SAD":
            print(f'In SAD debugger. Bugged: {amiga.sadbug}. Entry: {amiga.entry}.')
        else:
            print(f"In {amiga.debugger} debugger.")
        print(f'Exec v{session.execlib.version}.{session.execlib.revision}. Base at {hex(session.execlib.base)}.')
        return
    def _connect(self, port, baudrate, debugger, paranoid, debug, resetfirst, crashstrap, setclock, wake):
        if resetfirst:
            print('Syncing with debugger.')
        elif wake:
            print("Waking the Amiga through setrbf.")
        else:
            print('Syncing with debugger. Please have Amiga enter debugger now. Refer to README for help.')
        (serper, rate) = self.rates[baudrate]
        Session.fastwarned = False
        session = Session(port, debugger=self.DEBUGGERS[debugger], debug=debug, paranoid=paranoid, proxy=True, verbose=True, syncabort=self.syncabort, serper=serper, rate=rate, wake=wake)
        #At once rather than when the menu takes over, so a Quit on the way still leaves the machine as it was found, Enabled and out of the proxy.
        closeatexit(session)
        try:
            savesettings(self.remember)
        except OSError as error:
            print(f"Settings not saved: {error}")
        self._report(session)
        if setclock:
            #A clock that will not be set is no reason to give the connection up.
            try:
                got = session.hosttime()
                print(f"System time set to this computer's: {got}." if got else "System time left alone: this session sets none.")
            except (Exception, SystemExit) as error:
                print(f"System time could not be set: {error}")
        print("Reusing snippets." if session.snip.reusing else "Bootstrapped snippets.")
        print("Call proxy running.")
        #Asked here, where a link that fails is reported: the entry stays the same for as long as the session does.
        #A woken session is in setrbf's Process, with no debugger's entry to judge.
        strap = not (session.amiga.woken and session.amiga.live) and strappark(session)
        if strap:
            print("Parked in the debugstrap boot block's Debug().")
        #What a tool needs to make this session again after giving the port up.
        link = {"port": port, "debugger": self.DEBUGGERS[debugger], "debug": debug, "paranoid": paranoid, "serper": serper, "rate": rate}
        wx.CallAfter(self.endcallback, session, resetfirst, crashstrap, strap, link)
        return
    def ResetFirstWorker(self, port, baudrate, debugger, paranoid, debug, resetfirst, crashstrap, setclock):
        try:
            closefailed()
            self._resetfirst(port, baudrate, debugger, paranoid, debug, resetfirst, crashstrap, setclock)
        except BaseException as error:
            self.Failed(error, debugger, False, baudrate)
        return
    def _resetfirst(self, port, baudrate, debugger, paranoid, debug, resetfirst, crashstrap, setclock):
        name = self.DEBUGGERS[debugger]
        if crashstrap:
            print("Waiting for Amiga to enter unrecoverable alert routine (the blink + reboot + guru sort).")
            #DEL rather than the backend's wake byte, which a bootblock entry wants: the alert's blink loop answers nothing else.
            if not waitforentry(port, None, name, poke=True, char=DELCHAR, abort=self.syncabort):
                return
            print("Amiga is alive. Attempting debugger entry.")
        else:
            print('Syncing with debugger. Please have Amiga enter debugger now. Refer to README for help.')
        session = Session(port, debugger=name, debug=debug, snippets=False, syncabort=self.syncabort)
        rebooted = False
        try:
            self._report(session)
            execbase = session.amiga.execbase
            print("Setting up CoolCapture, updating the sysvars checksum and clearing the guru flag.")
            armcoolcapture(session)
            print("Rebooting Amiga.")
            session.amiga.reboot()
            rebooted = True
        finally:
            #Only the port after the reboot: writing a context back into a resetting machine just stalls the link.
            if rebooted:
                session.serial.close()
            else:
                session.close(resume=False)
        print("Waiting for debugger to show up.")
        session = Session(port, debugger=name, debug=debug, snippets=False, syncabort=self.syncabort)
        (resume, failed) = (False, None)
        try:
            self._report(session)
            (amiga, execlib) = (session.amiga, session.execlib)
            if amiga.execbase != execbase:
                failed = f"ExecBase moved from {execbase:#x} to {amiga.execbase:#x}: the reboot rebuilt exec, so this entry is not our CoolCapture."
            elif (cool := amiga.peek32(execlib.base + execlib.CoolCapture)) != amiga.execdebug:
                failed = f"CoolCapture holds {cool:#x} rather than {amiga.execdebug:#x}, so something else answered."
            else:
                if execlib.version < 36:
                    print("Patching table of residents to disable strap.")
                else:
                    print("Patching table of residents to replace strap with a resident module whose init is Debug().")
                disablestrap(session)
                print("Releasing Amiga.")
                if execlib.version < 36:
                    print("If all went well, without strap, Amiga will call Debug() after resident initialization.")
                else:
                    print("If all went well, in place of strap, Amiga will call Debug() during resident initialization.")
                resume = True
        finally:
            session.close(resume=resume)
        #Reported once the port is given back, since the report offers a retry.
        if failed:
            self.ConnectFailed(f"{failed} Amiga left halted.")
            return
        self._connect(port, baudrate, debugger, paranoid, debug, resetfirst, crashstrap, setclock, False)
        return
