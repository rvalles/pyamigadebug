#!/usr/bin/env python3
import atexit
import ctypes
import ctypes.util
import os
import signal
import sys
import threading
try:
    import wx
except ModuleNotFoundError:
    raise SystemExit("amigaXfer needs wxPython: pip install \"amigadebug[gui]\"") from None
import wx.adv
from .. import __version__
from .setupdialog import SetupDialog, closeleft, sessions
from .menuframe import MenuFrame
from .floppyframe import FloppyFrame
from .bootblockframe import BootblockFrame
from .dosframe import DosFrame
from .romframe import RomFrame
from .intuitionframe import IntuitionFrame
from .hddframe import HddFrame
from .softkickframe import SoftkickFrame
class AmigaXfer(wx.App):
    #The menu's exits, each with what it does to the Amiga.
    EXITS = {"exitresume": "resumed", "exitdebug": "left in its debugger", "exitreset": "reset", "exithardreset": "reset", "exitboot": "booted on", "exitbootdebug": "booted on"}
    #What the debugstrap boot block reads at address 0 for each of its ways on: the boot run through, or left for maybedebug to stop in the startup-sequence.
    STRAPANSWERS = {"exitboot": 0xFFFFFFFD, "exitbootdebug": 0xFFFFFFFF}
    def __init__(self):
        super().__init__(redirect=False)
        self.floppyframe = None
        self.bootblockframe = None
        self.dosframe = None
        self.romframe = None
        self.intuitionframe = None
        self.hddframe = None
        self.softkickframe = None
        return
    def OnInit(self):
        self.debugger = None
        self.version = __version__
        self.toolmenu = MenuFrame(self.MenuDone, self.version)
        self.setupframe = SetupDialog(self.SetupDialogDone, self.version)
        self.setupframe.Show()
        return True
    def ShowAboutDialog(self):
        info = wx.adv.AboutDialogInfo()
        info.SetName("amigaXfer")
        info.SetVersion(self.version)
        info.SetDescription("Data transfer and tools for an Amiga on the serial port.")
        info.SetCopyright("(C) 2021-2026 Roc Vallès i Domènech")
        wx.adv.AboutBox(info)
        return
    def SetupDialogDone(self, session, resetfirst, crashstrap, strap, link):
        self.setupframe.Hide()
        self.session = session
        (self.ser, self.amiga, self.execlib, self.snip) = (session.serial, session.amiga, session.execlib, session.snip)
        self.link = link
        self.resetfirst = resetfirst
        self.crashstrap = crashstrap
        self.strap = strap
        wx.CallAfter(self.menutool)
        return
    def FloppyToolDone(self):
        self.floppyframe.Hide()
        wx.CallAfter(self.menutool)
        return
    def BootblockToolDone(self):
        self.bootblockframe.Hide()
        wx.CallAfter(self.menutool)
        return
    def DosToolDone(self):
        self.dosframe.Hide()
        wx.CallAfter(self.menutool)
        return
    def RomToolDone(self):
        self.romframe.Hide()
        wx.CallAfter(self.menutool)
        return
    def IntuitionToolDone(self):
        self.intuitionframe.Hide()
        wx.CallAfter(self.menutool)
        return
    def HddToolDone(self):
        self.hddframe.Hide()
        wx.CallAfter(self.menutool)
        return
    def SoftkickToolDone(self, gone):
        self.softkickframe.Hide()
        if gone:
            #The tool's reset took the connection with it, as the menu's own does.
            print("Exit method: the Softkick Tool's reset.")
            wx.Exit()
            return
        wx.CallAfter(self.menutool)
        return
    def Adopt(self, session):
        #A tool that gave the port up for a while made its session again: the menu and every tool go on with that one.
        self.session = session
        (self.ser, self.amiga, self.execlib, self.snip) = (session.serial, session.amiga, session.execlib, session.snip)
        return
    def MenuDone(self, choice):
        self.toolmenu.Hide()
        if choice in self.EXITS:
            print(f"Exit method: {choice}.")
            try:
                #The snippets stay for the next session, CLI or GUI, to find again.
                if choice in self.STRAPANSWERS:
                    #The block reads it when its Debug() returns.
                    self.amiga.poke32(0, self.STRAPANSWERS[choice])
                if choice in ("exitresume", "exitboot", "exitbootdebug"):
                    self.session.close(resume=True, free=False)
                elif choice == "exitdebug":
                    self.session.close(resume=False, free=False)
                else:
                    if choice == "exithardreset":
                        self.execlib.invalidatesysvars()
                    #As the CLI's reboot: on exec 46 and later through ColdReboot's vector, where AmigaOS 3.2's CPU libraries turn the MMU off.
                    self.amiga.coldreboot()
                    #Only the port: the Disable dies with the ExecBase, and writing anything into a resetting machine just stalls the link.
                    self.ser.close()
            except BaseException as error:
                print(f"Exit failed: {type(error).__name__}: {error}")
                #Closed here, so the exit's atexit close does not wait the same silence out a second time with every window gone.
                self.ser.close()
                wx.MessageBox(f"The exit did not go through: the Amiga may not have been {self.EXITS[choice]}, and may need a reset by hand.\n\n{type(error).__name__}: {error}", "ERROR", wx.OK|wx.ICON_ERROR)
            wx.Exit()
        elif choice == "floppytool":
            print(f"Tool selected: {choice}.")
            wx.CallAfter(self.floppytool)
        elif choice == "bootblocktool":
            print(f"Tool selected: {choice}.")
            wx.CallAfter(self.bootblocktool)
        elif choice == "dostool":
            print(f"Tool selected: {choice}.")
            wx.CallAfter(self.dostool)
        elif choice == "romtool":
            print(f"Tool selected: {choice}.")
            wx.CallAfter(self.romtool)
        elif choice == "intuitiontool":
            print(f"Tool selected: {choice}.")
            wx.CallAfter(self.intuitiontool)
        elif choice == "hddtool":
            print(f"Tool selected: {choice}.")
            wx.CallAfter(self.hddtool)
        elif choice == "softkicktool":
            print(f"Tool selected: {choice}.")
            wx.CallAfter(self.softkicktool)
        else:
            print(f"Choice {choice} isn't implemented.")
        return
    def menutool(self):
        self.toolmenu.Show()
        print(f"Main Menu. Version: {self.version}, resetfirst: {self.resetfirst}.")
        wx.CallAfter(self.toolmenu.MenuSetup, self.execlib.is_process(), self.resetfirst, self.strap)
        return
    def floppytool(self):
        if not self.floppyframe:
            self.floppyframe = FloppyFrame()
        self.floppyframe.Show()
        wx.CallAfter(self.floppyframe.XferSetup, self.FloppyToolDone, self.ser, self.amiga, self.execlib, self.snip)
        return
    def bootblocktool(self):
        if not self.bootblockframe:
            self.bootblockframe = BootblockFrame()
        self.bootblockframe.Show()
        wx.CallAfter(self.bootblockframe.BootblockSetup, self.BootblockToolDone, self.ser, self.amiga, self.execlib, self.snip)
        return
    def dostool(self):
        if not self.dosframe:
            self.dosframe = DosFrame()
        self.dosframe.Show()
        wx.CallAfter(self.dosframe.DosSetup, self.DosToolDone, self.ser, self.amiga, self.execlib, self.snip)
        return
    def romtool(self):
        if not self.romframe:
            self.romframe = RomFrame()
        self.romframe.Show()
        wx.CallAfter(self.romframe.RomSetup, self.RomToolDone, self.ser, self.amiga, self.execlib, self.snip)
        return
    def intuitiontool(self):
        if not self.intuitionframe:
            self.intuitionframe = IntuitionFrame()
        self.intuitionframe.Show()
        wx.CallAfter(self.intuitionframe.IntuitionSetup, self.IntuitionToolDone, self.session)
        return
    def hddtool(self):
        if not self.hddframe:
            self.hddframe = HddFrame()
        self.hddframe.Show()
        wx.CallAfter(self.hddframe.HddSetup, self.HddToolDone, self.session)
        return
    def softkicktool(self):
        if not self.softkickframe:
            self.softkickframe = SoftkickFrame()
        self.softkickframe.Show()
        wx.CallAfter(self.softkickframe.SoftkickSetup, self.SoftkickToolDone, self.session, self.link, self.Adopt)
        return
    def UglyExit(self):
        wx.Exit()
        return
class Unfailing(object):
    #Drops what its stream no longer takes: a terminal that has gone fails every write, a worker's before the hangup's handler has run and the exit's close once a verb's worker has put the streams back.
    def __init__(self, under):
        self.under = under
    def write(self, text):
        try:
            self.under.write(text)
        except OSError:
            pass
        return len(text)
    def flush(self):
        try:
            self.under.flush()
        except OSError:
            pass
        return
    def __getattr__(self, name):
        return getattr(self.under, name)
#What Xlib was handed, kept for as long as the module lives: Xlib holds an address alone.
kept = []
def main():
    #A line nobody can read is not to stop a transfer or an exit's close. Before wx keeps the pair for its loop's end; a Windows program with no console has None for both.
    (sys.stdout, sys.stderr) = (stream and Unfailing(stream) for stream in (sys.stdout, sys.stderr))
    app = AmigaXfer()
    app.SetExitOnFrameDelete(False)
    silent = []
    def leave(signum, frame):
        #As the CLI's: a kill or a closed terminal leaves as the Setup's Quit does, so the exit's atexit closes the session rather than the Amiga being left held.
        if wx.App.IsMainLoopRunning():
            app.setupframe.Quit()
        #A second kill or Ctrl-C ends it at once, as a second one cuts the CLI's close short; GTK's own modal dialogs hold the first until they close.
        signal.signal(signal.SIGTERM, signal.SIG_DFL)
        signal.signal(signal.SIGINT, signal.SIG_DFL)
    def hangup(signum, frame):
        #Once, as the CLI's: a shell passes the terminal's hangup on to its jobs.
        signal.signal(signal.SIGHUP, signal.SIG_IGN)
        #What the close says has nowhere to go.
        silent.append(open(os.devnull, "w"))
        sys.stdout = sys.stderr = silent[0]
        leave(signum, frame)
    @ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p)
    def displaygone(display):
        #GTK ends the process on the spot when its X display is lost, as when an ssh -Y drops, and runs no exit function. Xlib calls this first, so the exit is made from here as a hangup's is, which such a loss comes with.
        try:
            hangup(None, None)
            #Every worker to its end, as Python's own exit waits for them, and the silence set again after them: a verb's worker puts back the streams it found.
            for thread in threading.enumerate():
                if thread is not threading.current_thread() and not thread.daemon:
                    thread.join()
            sys.stdout = sys.stderr = silent[0]
            for session in reversed(sessions):
                closeleft(session)
            #os._exit writes nothing out, and what was printed to a file or a pipe before the loss is still owed to it.
            sys.__stdout__.flush()
        finally:
            os._exit(1)
    xlib = ctypes.util.find_library("X11") if "__WXGTK__" in wx.PlatformInfo else None
    if xlib:
        swap = ctypes.CDLL(xlib).XSetIOErrorHandler
        (swap.restype, swap.argtypes) = (ctypes.c_void_p, [ctypes.c_void_p])
        kept.append(displaygone)
        #GTK's own back once every session's close has run, since Python lets go of ours after them: registered ahead of them all, so run last.
        atexit.register(swap, swap(displaygone))
    signal.signal(signal.SIGTERM, leave)
    #wx.App set Ctrl-C back to ending the process at once, which leaves the Amiga held.
    signal.signal(signal.SIGINT, leave)
    if hasattr(signal, "SIGHUP") and signal.getsignal(signal.SIGHUP) is not signal.SIG_IGN:
        signal.signal(signal.SIGHUP, hangup)
    #Python runs a handler only once it runs code of its own again, which an idle main loop never gives it.
    timer = wx.Timer(app)
    app.Bind(wx.EVT_TIMER, lambda event: None, timer)
    timer.Start(250)
    app.MainLoop()
    #The loop's end puts back the streams wx found when it started, the terminal a hangup took away among them.
    if silent:
        sys.stdout = sys.stderr = silent[0]
    #The exit is under way: a kill or Ctrl-C now ends it at once, as one during the CLI's close cuts it short.
    signal.signal(signal.SIGTERM, signal.SIG_DFL)
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    return
if __name__ == "__main__":
    main()
