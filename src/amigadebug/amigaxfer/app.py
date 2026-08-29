#!/usr/bin/env python3
import wx
import wx.adv
from importlib.metadata import PackageNotFoundError, version
from .setupdialog import SetupDialog
from .menuframe import MenuFrame
from .floppyframe import FloppyFrame
from .bootblockframe import BootblockFrame
from .dosframe import DosFrame
from .romframe import RomFrame
def _version():
    #Running from a source tree or a cx_Freeze build there is no installed distribution to ask.
    try:
        return version("amigadebug")
    except PackageNotFoundError:
        return "unknown"
class AmigaXfer(wx.App):
    def __init__(self):
        super().__init__(redirect=False)
        self.floppyframe = None
        self.bootblockframe = None
        self.dosframe = None
        self.romframe = None
        return
    def OnInit(self):
        self.debugger = None
        self.version = _version()
        self.toolmenu = MenuFrame(self.MenuDone, self.version)
        self.setupframe = SetupDialog(self.SetupDialogDone, self.version)
        self.setupframe.Show()
        return True
    def ShowAboutDialog(self):
        info = wx.adv.AboutDialogInfo()
        info.SetName("amigaXfer")
        info.SetVersion(self.version)
        info.SetDescription("Data transfer and tools for an Amiga on the serial port.")
        info.SetCopyright("(C) 2021, 2022 Roc Vallès i Domènech")
        wx.adv.AboutBox(info)
        return
    def SetupDialogDone(self, ser, amiga, execlib, snip, resetfirst, crashstrap):
        self.setupframe.Hide()
        self.ser = ser
        self.amiga = amiga
        self.execlib = execlib
        self.snip = snip
        self.resetfirst = resetfirst
        self.crashstrap = crashstrap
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
    def MenuDone(self, choice):
        self.toolmenu.Hide()
        if choice == "exitresume":
            print(f"Exit method: {choice}.")
            print("Freeing snippets.")
            self.snip.freeall()
            print("Enable.")
            self.execlib.sessionenable()
            if self.amiga.debugger == "SAD":
                self.execlib.exitdebugloop()
            self.amiga.resume()
            wx.Exit()
        elif choice == "exitreset":
            print(f"Exit method: {choice}.")
            self.execlib.sessionforget()
            self.amiga.reboot()
            wx.Exit()
        elif choice == "exithardreset":
            print(f"Exit method: {choice}.")
            self.execlib.sessionforget()
            self.amiga.poke32(self.execlib.base+self.execlib.ColdCapture, 0)
            self.amiga.poke32(self.execlib.base+self.execlib.WarmCapture, 0xFFFFFFFF)
            self.amiga.reboot()
            wx.Exit()
        elif choice == "exitdebug":
            print(f"Exit method: {choice}.")
            print("Freeing snippets.")
            self.snip.freeall()
            print("Enable.")
            self.execlib.sessionenable()
            if self.amiga.debugger == "SAD":
                self.execlib.exitdebugloop()
            #A call clobbers the interrupted code's scratch registers, and the next session snapshots whatever is parked here.
            self.amiga.restorecontext()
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
        else:
            print(f"Choice {choice} isn't implemented.")
        return
    def menutool(self):
        self.toolmenu.Show()
        print(f"Main Menu. Version: {self.version}, resetfirst: {self.resetfirst}.")
        wx.CallAfter(self.toolmenu.MenuSetup, self.execlib.is_process(), self.resetfirst)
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
    def UglyExit(self):
        wx.Exit()
        return
def main():
    app = AmigaXfer()
    app.SetExitOnFrameDelete(False)
    app.MainLoop()
    return
if __name__ == "__main__":
    main()
