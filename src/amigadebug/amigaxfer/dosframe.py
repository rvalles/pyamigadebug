import wx
import os
import re
import time
import threading
from ..doslibrary import DosLibrary
from ..dosutils import DosUtils, norequesters
def amigaparent(path):
    #The directory a path's last part lies in; None for a volume's own root, which lies in the volume list.
    (volume, colon, rest) = path.partition(":")
    return volume + ":" + rest.rpartition("/")[0] if rest else None
def picklocal(parent, message, path):
    #A local file asked for by a dialog that opens where path points: the file picked, or None.
    (where, name) = (path, "") if os.path.isdir(path) else os.path.split(path)
    with wx.FileDialog(parent, message, where, style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST) as dialog:
        if name:
            #Set once the dialog is made, and whole: wxWidgets 3.4.0's constructor hands GTK a freed buffer as an open dialog's file, and its SetPath doubles a relative path's directory.
            dialog.SetPath(os.path.abspath(path))
        return dialog.GetPath() if dialog.ShowModal() == wx.ID_OK else None
class AmigaPicker(wx.Dialog):
    #A directory of the Amiga's to pick a path from. Not modal: whoever opens it stays disabled until done(path) is called, with None for no choice.
    def __init__(self, parent, dosutil, path, done):
        (self.dosutil, self.done, self.where, self.rows, self.busy, self.wantclose) = (dosutil, done, None, [], False, False)
        super().__init__(parent, id=wx.ID_ANY, title=u"amigaXfer Amiga Path", pos=wx.DefaultPosition, size=wx.DefaultSize, style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
        font = wx.Font(wx.NORMAL_FONT.GetPointSize(), wx.FONTFAMILY_TELETYPE, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL, False, wx.EmptyString)
        sizer = wx.BoxSizer(wx.VERTICAL)
        self.m_where = wx.TextCtrl(self, wx.ID_ANY, wx.EmptyString, wx.DefaultPosition, wx.DefaultSize, wx.TE_READONLY)
        self.m_where.SetFont(font)
        sizer.Add(self.m_where, 0, wx.ALL | wx.EXPAND, 5)
        self.m_list = wx.ListBox(self, wx.ID_ANY, wx.DefaultPosition, wx.DefaultSize, [], wx.LB_SINGLE)
        self.m_list.SetFont(font)
        (width, height) = self.m_list.GetTextExtent("A" * 60)
        self.m_list.SetMinSize(wx.Size(width, height * 18))
        sizer.Add(self.m_list, 1, wx.ALL | wx.EXPAND, 5)
        buttons = wx.BoxSizer(wx.HORIZONTAL)
        self.m_parent = wx.Button(self, wx.ID_ANY, u"Parent", wx.DefaultPosition, wx.DefaultSize, 0)
        buttons.Add(self.m_parent, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_root = wx.Button(self, wx.ID_ANY, u"Root", wx.DefaultPosition, wx.DefaultSize, 0)
        buttons.Add(self.m_root, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_volumes = wx.Button(self, wx.ID_ANY, u"Volumes", wx.DefaultPosition, wx.DefaultSize, 0)
        buttons.Add(self.m_volumes, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_status = wx.TextCtrl(self, wx.ID_ANY, u"Init", wx.DefaultPosition, wx.DefaultSize, wx.TE_READONLY)
        self.m_status.SetFont(font)
        self.m_status.SetInitialSize(self.m_status.GetSizeFromTextSize(self.m_status.GetTextExtent("A" * 9)))
        buttons.Add(self.m_status, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        buttons.Add((0, 0), 1, wx.EXPAND, 5)
        self.m_select = wx.Button(self, wx.ID_ANY, u"Select", wx.DefaultPosition, wx.DefaultSize, 0)
        buttons.Add(self.m_select, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_cancel = wx.Button(self, wx.ID_CANCEL, u"Cancel", wx.DefaultPosition, wx.DefaultSize, 0)
        buttons.Add(self.m_cancel, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        sizer.Add(buttons, 0, wx.EXPAND, 5)
        self.SetSizer(sizer)
        self.Layout()
        self.Fit()
        self.CentreOnParent(wx.BOTH)
        self.m_list.Bind(wx.EVT_LISTBOX_DCLICK, self.onEntryActivated)
        self.m_parent.Bind(wx.EVT_BUTTON, self.onParentPressed)
        self.m_root.Bind(wx.EVT_BUTTON, self.onRootPressed)
        self.m_volumes.Bind(wx.EVT_BUTTON, self.onVolumesPressed)
        self.m_select.Bind(wx.EVT_BUTTON, self.onSelectPressed)
        self.m_cancel.Bind(wx.EVT_BUTTON, self.onCancelPressed)
        self.Bind(wx.EVT_CLOSE, self.onClose)
        path = path.strip().rstrip("/")
        self.Go(path if ":" in path else None)
        return
    def UpdateStatus(self, status):
        self.m_status.ChangeValue(status)
        return
    def Enablement(self, enable):
        self.m_list.Enable(enable)
        self.m_parent.Enable(enable and self.where is not None)
        self.m_root.Enable(enable and self.where is not None and not self.where.endswith(":"))
        self.m_volumes.Enable(enable)
        self.m_select.Enable(enable)
        return
    def Go(self, where, pick=None):
        #where None is the volume list. Read on a thread, as every exchange with the Amiga is here.
        self.busy = True
        self.Enablement(False)
        self.UpdateStatus("Reading")
        threading.Thread(target=self.ReadWorker, args=(where, pick)).start()
        return
    def ReadWorker(self, where, pick):
        try:
            if where is None:
                rows = self.VolumeRows()
            else:
                (itself, entries) = self.dosutil.listdir(where)
                if itself["type"] <= 0 and amigaparent(where) is not None:
                    #A file's name shows the directory it lies in, with the file picked.
                    (where, pick) = (amigaparent(where), itself["name"])
                    (itself, entries) = self.dosutil.listdir(where)
                rows = [(entry["name"], "Dir" if entry["type"] > 0 else str(entry["size"]), where + entry["name"] if where.endswith(":") else f"{where}/{entry['name']}", entry["type"] > 0) for entry in sorted(entries, key=lambda entry: (entry["type"] <= 0, entry["name"].upper()))]
            wx.CallAfter(self.ReadDone, where, rows, pick)
        except BaseException as error:
            wx.CallAfter(self.ReadFailed, where, error)
        return
    def VolumeRows(self):
        #Volumes, each with the device it is in, then assigns. A device alone is left out: naming one whose handler never ran would start it.
        doslib = self.dosutil.doslib
        (entries, looped) = self.dosutil.devicelist()
        if looped:
            print("The device list points back into itself, so it is damaged and this is only what was reachable.")
        entries.sort(key=lambda entry: entry["name"].upper())
        devices = {entry["task"]: entry["name"] for entry in entries if entry["type"] == doslib.DLT_DEVICE and entry["task"]}
        rows = [(f"{entry['name']}:", f"volume in {devices[entry['task']]}:" if entry["task"] in devices else "volume" if entry["task"] else "volume, in no drive") for entry in entries if entry["type"] == doslib.DLT_VOLUME]
        rows += [(f"{entry['name']}:", f"assign to {entry['detail']}" if entry["detail"] else "assign") for entry in entries if entry["type"] in (doslib.DLT_DIRECTORY, doslib.DLT_LATE, doslib.DLT_NONBINDING)]
        return [(name, info, name, True) for (name, info) in rows]
    def ReadDone(self, where, rows, pick):
        self.busy = False
        if self.wantclose:
            self.Finish(None)
            return
        (self.where, self.rows) = (where, rows)
        self.m_where.ChangeValue("Volumes" if where is None else where)
        width = min(max([len(name) for (name, info, path, isdir) in rows] + [8]), 40)
        self.m_list.Set([f"{name:<{width}}  {info:>9}" if where is not None else f"{name:<{width}}  {info}" for (name, info, path, isdir) in rows])
        picked = [index for (index, row) in enumerate(rows) if row[0] == pick]
        if picked:
            self.m_list.SetSelection(picked[0])
        self.UpdateStatus("Ready.")
        self.Enablement(True)
        return
    def ReadFailed(self, where, error):
        self.busy = False
        print(f"Could not list {'the volumes' if where is None else where}: {type(error).__name__}: {error}")
        if self.wantclose:
            self.Finish(None)
            return
        if where is not None and self.where is None and not self.rows:
            #The path the picker was opened on names nothing that lists: the volumes are where to look for one that does.
            self.Go(None)
            return
        self.UpdateStatus("ListErr.")
        self.Enablement(True)
        return
    def onEntryActivated(self, event):
        index = self.m_list.GetSelection()
        if self.busy or index == wx.NOT_FOUND:
            return
        (name, info, path, isdir) = self.rows[index]
        if isdir:
            self.Go(path)
        else:
            self.Finish(path)
        return
    def onParentPressed(self, event):
        self.Go(amigaparent(self.where), self.where.rpartition("/")[2] if "/" in self.where else self.where.partition(":")[2] or self.where)
        return
    def onRootPressed(self, event):
        self.Go(self.where.partition(":")[0] + ":")
        return
    def onVolumesPressed(self, event):
        self.Go(None)
        return
    def onSelectPressed(self, event):
        index = self.m_list.GetSelection()
        path = self.where if index == wx.NOT_FOUND else self.rows[index][2]
        if path is None:
            self.UpdateStatus("Pick?")
            return
        self.Finish(path)
        return
    def onCancelPressed(self, event):
        self.Cancel()
        return
    def onClose(self, event):
        if event.CanVeto():
            event.Veto()
        self.Cancel()
        return
    def Cancel(self):
        if self.busy:
            #A listing cannot be left half way: the window goes when its answer comes.
            self.wantclose = True
            self.m_cancel.Enable(False)
            self.UpdateStatus("Closing")
            return
        self.Finish(None)
        return
    def Finish(self, path):
        self.Hide()
        self.done(path)
        self.Destroy()
        return
class DosFrame(wx.Frame):
    def __init__(self):
        self.endcallback = None
        self.ser = None
        self.amiga = None
        self.execlib = None
        self.doslib = None
        self.snip = None
        self.abort = threading.Event()
        self.wantclose = False
        self.busy = False
        self.bufaddr = None
        self.picker = None
        #The volumes a transfer touched, flushed as the tool ends: at a park a handler's own timers do not run, so nothing else stops a drive it left spinning.
        self.volumes = set()
        self.delay = 0
        self.delaydisk = 200
        self.timerperiod = 50
        super().__init__(None, id=wx.ID_ANY, title=u"amigaXfer DOS Tool", pos=wx.DefaultPosition, size=wx.Size(600, 300), style=wx.DEFAULT_FRAME_STYLE | wx.TAB_TRAVERSAL)
        self.SetSizeHints(wx.DefaultSize, wx.DefaultSize)
        self.SetBackgroundColour(wx.SystemSettings.GetColour(wx.SYS_COLOUR_3DLIGHT))
        bSizer7 = wx.BoxSizer(wx.VERTICAL)
        self.m_amigapathmsg = wx.StaticText(self, wx.ID_ANY, u"Amiga path", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_amigapathmsg.Wrap(-1)
        bSizer7.Add(self.m_amigapathmsg, 0, wx.ALL, 5)
        bSizer8 = wx.BoxSizer(wx.HORIZONTAL)
        self.m_amigapath = wx.TextCtrl(self, wx.ID_ANY, u"RAM:", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_amigapath.SetFont(wx.Font(wx.NORMAL_FONT.GetPointSize(), wx.FONTFAMILY_TELETYPE, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL, False, wx.EmptyString))
        bSizer8.Add(self.m_amigapath, 1, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_browse = wx.Button(self, wx.ID_ANY, u"Browse", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_browse.SetToolTip(u"Picks the path from the Amiga's volumes and directories")
        bSizer8.Add(self.m_browse, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        bSizer7.Add(bSizer8, 0, wx.EXPAND, 5)
        wSizer9 = wx.WrapSizer(wx.HORIZONTAL, wx.WRAPSIZER_DEFAULT_FLAGS)
        self.m_fromamiga = wx.Button(self, wx.ID_DOWN, wx.EmptyString, wx.DefaultPosition, wx.DefaultSize, 0)
        wSizer9.Add(self.m_fromamiga, 0, wx.ALL, 5)
        self.m_xfermsg = wx.StaticText(self, wx.ID_ANY, u"Xfer", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_xfermsg.Wrap(-1)
        wSizer9.Add(self.m_xfermsg, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_toamiga = wx.Button(self, wx.ID_UP, wx.EmptyString, wx.DefaultPosition, wx.DefaultSize, 0)
        wSizer9.Add(self.m_toamiga, 0, wx.ALL, 5)
        bSizer7.Add(wSizer9, 0, wx.ALIGN_CENTER_HORIZONTAL, 5)
        self.m_localpathmsg = wx.StaticText(self, wx.ID_ANY, u"Local path", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_localpathmsg.Wrap(-1)
        bSizer7.Add(self.m_localpathmsg, 0, wx.ALL, 5)
        bSizer9 = wx.BoxSizer(wx.HORIZONTAL)
        self.m_localpath = wx.TextCtrl(self, wx.ID_ANY, wx.EmptyString, wx.DefaultPosition, wx.DefaultSize, 0)
        bSizer9.Add(self.m_localpath, 1, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_localsource = wx.Button(self, wx.ID_ANY, u"Source", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_localsource.SetToolTip(u"Picks a local file to send to the Amiga")
        bSizer9.Add(self.m_localsource, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_localtarget = wx.Button(self, wx.ID_ANY, u"Target", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_localtarget.SetToolTip(u"Picks where a file from the Amiga goes: a directory, or a file name typed there")
        bSizer9.Add(self.m_localtarget, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        bSizer7.Add(bSizer9, 0, wx.EXPAND, 5)
        self.m_staticline2 = wx.StaticLine(self, wx.ID_ANY, wx.DefaultPosition, wx.DefaultSize, wx.LI_HORIZONTAL)
        bSizer7.Add(self.m_staticline2, 0, wx.EXPAND | wx.ALL, 5)
        self.m_progress = wx.Gauge(self, wx.ID_ANY, 100, wx.DefaultPosition, wx.DefaultSize, wx.GA_HORIZONTAL | wx.GA_SMOOTH)
        self.m_progress.SetValue(0)
        bSizer7.Add(self.m_progress, 0, wx.ALL | wx.EXPAND, 5)
        gSizer1 = wx.GridSizer(0, 2, 0, 0)
        wSizer10 = wx.WrapSizer(wx.HORIZONTAL, wx.WRAPSIZER_DEFAULT_FLAGS)
        self.m_status = wx.TextCtrl(self, wx.ID_ANY, u"Init", wx.DefaultPosition, wx.DefaultSize, wx.TE_READONLY)
        self.m_status.SetFont(wx.Font(wx.NORMAL_FONT.GetPointSize(), wx.FONTFAMILY_TELETYPE, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL, False, wx.EmptyString))
        wSizer10.Add(self.m_status, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_overwrite = wx.CheckBox(self, wx.ID_ANY, u"Overwrite", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_overwrite.SetForegroundColour(wx.Colour(255, 0, 0))
        wSizer10.Add(self.m_overwrite, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        wSizer10.Add((0, 0), 1, wx.EXPAND, 5)
        self.m_timermsg = wx.StaticText(self, wx.ID_ANY, u"Time", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_timermsg.Wrap(-1)
        wSizer10.Add(self.m_timermsg, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_timer = wx.TextCtrl(self, wx.ID_ANY, u"   0.0s", wx.DefaultPosition, wx.DefaultSize, wx.TE_READONLY)
        self.m_timer.SetFont(wx.Font(wx.NORMAL_FONT.GetPointSize(), wx.FONTFAMILY_TELETYPE, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL, False, wx.EmptyString))
        maxlen = 7
        self.m_timer.SetMaxLength(maxlen)
        self.m_timer.SetInitialSize(self.m_timer.GetSizeFromTextSize(self.m_timer.GetTextExtent("A" * maxlen)))
        wSizer10.Add(self.m_timer, 0, wx.ALL, 5)
        self.m_abort = wx.Button(self, wx.ID_ANY, u"Stop", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_abort.Bind(wx.EVT_BUTTON, self.onAbortPressed)
        wSizer10.Add(self.m_abort, 0, wx.ALL, 5)
        self.m_exit = wx.Button(self, wx.ID_ANY, u"Exit", wx.DefaultPosition, wx.DefaultSize, 0)
        wSizer10.Add(self.m_exit, 0, wx.ALL, 5)
        bSizer7.Add(wSizer10, 0, wx.EXPAND, 5)
        self.SetSizer(bSizer7)
        self.Layout()
        self.Centre(wx.BOTH)
        self.m_abort.Bind(wx.EVT_BUTTON, self.onAbortPressed)
        self.m_exit.Bind(wx.EVT_BUTTON, self.onExitPressed)
        self.m_overwrite.Bind(wx.EVT_CHECKBOX, self.onOverwriteCheckBox)
        self.m_toamiga.Bind(wx.EVT_BUTTON, self.onToAmigaPressed)
        self.m_fromamiga.Bind(wx.EVT_BUTTON, self.onFromAmigaPressed)
        self.m_browse.Bind(wx.EVT_BUTTON, self.onBrowsePressed)
        self.m_localsource.Bind(wx.EVT_BUTTON, self.onLocalSourcePressed)
        self.m_localtarget.Bind(wx.EVT_BUTTON, self.onLocalTargetPressed)
        return
    def onCloseSetup(self, event):
        if event.CanVeto():
            event.Veto()
        return
    def onClose(self, event):
        if event.CanVeto():
            event.Veto()
        if self.wantclose or self.picker:
            return
        if self.busy:
            print("Window close request while running. Stopping.")
            self.wantclose = True
            self.Abort()
            return
        #Set before the teardown, as onExitPressed does: the close is vetoed, so without it a second close request runs CleanUp again.
        self.wantclose = True
        self.UpdateStatus("UserClose")
        self.CleanUp()
        return
    def onTimer(self, event):
        value = time.monotonic() - self.timerbase
        self.m_timer.ChangeValue(f"{value:6.1F}s")
        return
    def onExitPressed(self, event):
        self.wantclose = True
        wx.CallAfter(self.UpdateStatus, "CleanUp")
        wx.CallAfter(self.CleanUp)
        return
    def onAbortPressed(self, event):
        print("Stop requested by user.")
        self.Abort()
        return
    def Abort(self):
        self.m_abort.Enable(False)
        self.abort.set()
        return
    def onBrowsePressed(self, event):
        self.Enablement(False)
        self.picker = AmigaPicker(self, self.dosutil, self.m_amigapath.GetValue(), self.onPicked)
        self.picker.Show()
        return
    def onPicked(self, path):
        self.picker = None
        if path is not None:
            self.m_amigapath.ChangeValue(path)
        self.Enablement(True)
        return
    def onLocalSourcePressed(self, event):
        path = picklocal(self, u"Select a file to send", self.m_localpath.GetValue())
        if path is not None:
            self.m_localpath.ChangeValue(path)
        return
    def onLocalTargetPressed(self, event):
        #Offers the Amiga file's name: accepted as offered it gives the directory alone, which a download fills under whatever name the Amiga path then has, and a name typed over it is kept.
        path = self.m_localpath.GetValue()
        (where, name) = (path, "") if os.path.isdir(path) else os.path.split(path)
        offered = re.split(':|/', self.m_amigapath.GetValue())[-1]
        with wx.FileDialog(self, u"Select where the Amiga's file goes", where, offered or name, style=wx.FD_SAVE) as dialog:
            if dialog.ShowModal() == wx.ID_OK:
                (where, name) = os.path.split(dialog.GetPath())
                self.m_localpath.ChangeValue(os.path.join(where, "") if name == offered else dialog.GetPath())
        return
    def onOverwriteCheckBox(self, event):
        danger = self.m_overwrite.GetValue()
        if danger:
            self.fromamigacolor = self.m_fromamiga.GetForegroundColour()
            self.toamigacolor = self.m_toamiga.GetForegroundColour()
            self.xfermsgcolor = self.m_xfermsg.GetForegroundColour()
            self.m_fromamiga.SetForegroundColour(wx.Colour(255, 0, 0))
            self.m_toamiga.SetForegroundColour(wx.Colour(255, 0, 0))
            self.m_xfermsg.SetForegroundColour(wx.Colour(255, 0, 0))
        else:
            self.m_fromamiga.SetForegroundColour(self.fromamigacolor)
            self.m_toamiga.SetForegroundColour(self.toamigacolor)
            self.m_xfermsg.SetForegroundColour(self.xfermsgcolor)
        return
    def onToAmigaPressed(self, event):
        self.Enablement(False)
        self.abort.clear()
        self.m_abort.Enable(True)
        self.UpdateStatus("Start")
        self.busy = True
        self.done = False
        localpath = self.m_localpath.GetValue()
        amigapath = self.m_amigapath.GetValue()
        overwrite = self.m_overwrite.GetValue()
        print(f"Requested Transfer ToAmiga overwrite: {overwrite}, amigapath: {amigapath}, localpath: {localpath}")
        self.timerbase = time.monotonic()
        self.timer.Start(self.timerperiod)
        threading.Thread(target=self.ToAmigaWorker, args=(localpath, amigapath, overwrite)).start()
        return
    def onFromAmigaPressed(self, event):
        self.Enablement(False)
        self.abort.clear()
        self.m_abort.Enable(True)
        self.UpdateStatus("Start")
        self.busy = True
        self.done = False
        localpath = self.m_localpath.GetValue()
        amigapath = self.m_amigapath.GetValue()
        overwrite = self.m_overwrite.GetValue()
        print(f"Requested Transfer FromAmiga overwrite: {overwrite}, amigapath: {amigapath}, localpath: {localpath}")
        self.timerbase = time.monotonic()
        self.timer.Start(self.timerperiod)
        threading.Thread(target=self.FromAmigaWorker, args=(localpath, amigapath, overwrite)).start()
        return
    def Stop(self):
        self.timer.Stop()
        self.busy = False
        self.m_abort.Enable(False)
        #Full only for a transfer that ended: a stop, a refusal or a failure empties it.
        if self.done:
            wx.CallAfter(self.UpdateProgressDone)
        else:
            wx.CallAfter(self.UpdateProgressValue, 0)
        if self.wantclose:
            wx.CallAfter(self.CleanUp)
        else:
            self.Enablement(True)
        return
    def StopFromWorker(self):
        #Slept on the host rather than through dos.library's Delay(), which needs a Process and hung the rig when it did not have one.
        time.sleep(self.delay / 50)
        wx.CallAfter(self.Stop)
        return
    def XferFailed(self, error):
        #Every doslib and snippet call can raise, and a worker thread dying on one leaves the frame busy and disabled with no way back, because Stop() is what ends a transfer.
        print(f"\nTRANSFER FAILED: {type(error).__name__}: {error}")
        wx.CallAfter(self.UpdateStatus, "XferError.")
        self.StopFromWorker()
        return
    def ToAmigaWorker(self, localpath, amigapath, overwrite):
        try:
            self._toamiga(localpath, amigapath, overwrite)
        except BaseException as error:
            self.XferFailed(error)
            return
        #Out here, so the guard has put pr_WindowPtr back before Stop hands the frame to the next transfer or to CleanUp.
        self.StopFromWorker()
        return
    @norequesters
    def _toamiga(self, localpath, amigapath, overwrite):
        wx.CallAfter(self.UpdateProgressPulse)
        if not amigapath:
            wx.CallAfter(self.UpdateStatus, "DstFile?")
            return
        if not ':' in amigapath:
            wx.CallAfter(self.UpdateStatus, "DstVol?")
            return
        if amigapath[-1] == '/':
            amigapath = amigapath[:-1]
        wx.CallAfter(self.UpdateStatus, "Checks")
        vol = amigapath.split(':')[0]
        self.volumes.add(vol)
        if vol.upper() == "RAM":
            self.delay = 0
        else:
            self.delay = self.delaydisk
        if vol[0:2].upper() == "DF":
            #diskchange, as floppies might have been swapped while interrupts disabled
            self.dosutil.inhibit(amigapath[0:4], self.doslib.DOSTRUE)
            self.dosutil.inhibit(amigapath[0:4], self.doslib.DOSFALSE)
        #FIXME: For huge filetransfers, it might make sense not to read the source file all at once.
        try:
            with open(localpath, "rb") as fh:
                data = fh.read()
        except:
            data = None
        if data is None:
            wx.CallAfter(self.UpdateStatus, "SrcFile?")
            return
        voladdr = self.snip.getaddrstr(vol + ':')
        lock = self.doslib.Lock(voladdr, self.doslib.ACCESS_READ)
        if not lock:
            print("Could not get read lock on volume.")
            wx.CallAfter(self.UpdateStatus, "DstVol?")
            return
        if not self.doslib.Info(lock, self.bufaddr):
            print("Could not Info() lock.")
            self.doslib.UnLock(lock)
            wx.CallAfter(self.UpdateStatus, "InfoErr.")
            return
        self.doslib.UnLock(lock)
        diskstate = self.amiga.speek32(self.bufaddr + self.doslib.id_DiskState)
        print(f"DiskState: {hex(diskstate)}.")
        if diskstate == self.doslib.ID_WRITE_PROTECTED:
            print("Disk state ID_WRITE_PROTECTED thus not writable.")
            wx.CallAfter(self.UpdateStatus, "WriteProt?")
            return
        if diskstate == self.doslib.ID_VALIDATING:
            print("Disk state ID_VALIDATING thus not writable.")
            wx.CallAfter(self.UpdateStatus, "DskInval?")
            return
        if diskstate != self.doslib.ID_VALIDATED:
            print(f"Disk state not ID_VALIDATED: {diskstate}")
            wx.CallAfter(self.UpdateStatus, "InfoUnk?!")
            return
        amigapathaddr = self.snip.getaddrstr(amigapath)
        lock = self.doslib.Lock(amigapathaddr, self.doslib.ACCESS_READ)
        if lock:
            if not self.doslib.Examine(lock, self.bufaddr):
                print("Could not Examine() lock.")
                self.doslib.UnLock(lock)
                wx.CallAfter(self.UpdateStatus, "ExamErr.")
                return
            self.doslib.UnLock(lock)
            filetype = self.amiga.speek32(self.bufaddr + self.doslib.fib_DirEntryType)
            print(f"Filetype: {filetype}")
            if (filetype < 0) and (not overwrite):
                print("File exists, and overwrite is not enabled.")
                wx.CallAfter(self.UpdateStatus, "OverWrit?")
                return
            if filetype > 0:
                basename = os.path.basename(localpath)
                if amigapath[-1] != ":":
                    amigapath += "/"
                amigapath += basename
                amigapathaddr = self.snip.getaddrstr(amigapath)
                print(f"Target is a dir. New amigapath: {amigapath}")
                lock = self.doslib.Lock(amigapathaddr, self.doslib.ACCESS_READ)
                if lock:
                    if not self.doslib.Examine(lock, self.bufaddr):
                        print("Could not Examine() lock.")
                        self.doslib.UnLock(lock)
                        wx.CallAfter(self.UpdateStatus, "SrcFile?")
                        return
                    self.doslib.UnLock(lock)
                    filetype = self.amiga.speek32(self.bufaddr + self.doslib.fib_DirEntryType)
                    print(f"Filetype: {filetype}")
                    if filetype > 0:
                        print("Target directory exists, but name inside exists and is not a file.")
                        print(f"path: {localpath}")
                        wx.CallAfter(self.UpdateStatus, "LNotFile?")
                        return
                    if not overwrite:
                        print("File exists, and overwrite is not enabled.")
                        wx.CallAfter(self.UpdateStatus, "OverWrit?")
                        return
        print(f"Amiga path: {amigapath}, Local path: {localpath}")
        if self.abort.is_set():
            wx.CallAfter(self.UpdateStatus, "UserStop.")
            print("User stopped.")
            return
        dosfh = self.doslib.Open(amigapathaddr, self.doslib.MODE_NEWFILE)
        print(f"dosfh: {hex(dosfh)}")
        if not dosfh:
            wx.CallAfter(self.UpdateStatus, "DstFile?")
            return
        blocks = len(data) // self.bufsize
        if len(data) % self.bufsize:
            blocks += 1
        wx.CallAfter(self.UpdateProgressRange, blocks)
        block = 0
        wx.CallAfter(self.UpdateProgressValue, 0)
        for offset in range(0, len(data), self.bufsize):
            remaining = len(data) - offset
            stepsize = min(remaining, self.bufsize)
            print(f"transferring {hex(stepsize)} at offset {hex(offset)} remaining {hex(remaining)}")
            wx.CallAfter(self.UpdateStatus, "Xfer+CRC")
            self.snip.packedwritemem(self.bufaddr, data[offset:offset + stepsize])
            if self.abort.is_set():
                success = self.doslib.Close(dosfh)
                wx.CallAfter(self.UpdateStatus, "UserStop.")
                print("User stopped.")
                return
            wx.CallAfter(self.UpdateStatus, "Write")
            returnedLength = self.doslib.Write(dosfh, self.bufaddr, stepsize)
            if returnedLength != stepsize:
                print(f"returnedLength: {hex(returnedLength)}")
                print("Error: size written != requested length.")
                wx.CallAfter(self.UpdateStatus, "IOErr.")
                success = self.doslib.Close(dosfh)
                return
            block += 1
            wx.CallAfter(self.UpdateProgressValue, block)
            if self.abort.is_set():
                success = self.doslib.Close(dosfh)
                wx.CallAfter(self.UpdateStatus, "UserStop.")
                print("User stopped.")
                return
        print("Closing file.")
        wx.CallAfter(self.UpdateStatus, "Close")
        success = self.doslib.Close(dosfh)
        #What Close() still had to write can fail, as on a full disk; before 2.0 it answers None.
        if success == self.doslib.DOSFALSE:
            print("Error: Close() failed, so the file was not written in full.")
            wx.CallAfter(self.UpdateStatus, "IOErr.")
            return
        #Close() empties dos's buffers into the handler, which is not the handler having written them out, and a debugger entry stops the machine for good. writefile() flushes after its own Close() for the same reason.
        wx.CallAfter(self.UpdateStatus, "Flush")
        #Reported and not fatal: measured on 34.5, its floppy filesystem answers zero here while answering DOSTRUE to an inhibit, so failing a transfer on a zero would cry wolf on every 1.3 write.
        if not self.dosutil.flush(f"{vol}:"):
            print(f"{vol}:'s handler answered the flush FALSE, which does not say it refused: 1.3's, 2.04's and 3.1's file systems answer so and flush all the same.")
        print("Transfer end.")
        self.done = True
        wx.CallAfter(self.UpdateStatus, "Done.")
        return
    def FromAmigaWorker(self, localpath, amigapath, overwrite):
        try:
            self._fromamiga(localpath, amigapath, overwrite)
        except BaseException as error:
            self.XferFailed(error)
            return
        self.StopFromWorker()
        return
    @norequesters
    def _fromamiga(self, localpath, amigapath, overwrite):
        wx.CallAfter(self.UpdateProgressPulse)
        if not localpath:
            wx.CallAfter(self.UpdateStatus, "DstFile?")
            return
        if localpath[-1] == '/' or localpath[-1] == '\\':
            localpath = localpath[:-1]
        if not amigapath or amigapath[-1] == ':' or amigapath[-1] == '/':
            wx.CallAfter(self.UpdateStatus, "SrcFile?")
            return
        if amigapath[0:4].upper() == "RAM:":
            self.delay = 0
        else:
            self.delay = self.delaydisk
        if ':' in amigapath:
            self.volumes.add(amigapath.split(':')[0])
        if amigapath[0:2].upper() == "DF":
            #diskchange, as floppies might have been swapped while interrupts disabled
            self.dosutil.inhibit(amigapath[0:4], self.doslib.DOSTRUE)
            self.dosutil.inhibit(amigapath[0:4], self.doslib.DOSFALSE)
        if os.path.exists(localpath) and not os.path.isfile(localpath):
            if not os.access(localpath, os.W_OK):
                wx.CallAfter(self.UpdateStatus, "LDirPerm?")
                print("Target directory is not writable.")
                return
            else:
                basename = re.split(':|/', amigapath)[-1]
                localpath = os.path.join(localpath, basename)
        if os.path.exists(localpath):
            if os.path.isfile(localpath):
                if not os.access(localpath, os.W_OK):
                    print("Target is not writable.")
                    wx.CallAfter(self.UpdateStatus, "LFilePerm?")
                    return
                elif not overwrite:
                    print("File exists, and overwrite is not enabled.")
                    wx.CallAfter(self.UpdateStatus, "OverWrit?")
                    return
            else:
                print("Target directory exists, but name inside exists and is not a file.")
                print(f"path: {localpath}")
                wx.CallAfter(self.UpdateStatus, "LNotFile?")
                return
        print(f"Amiga path: {amigapath}, Local path: {localpath}")
        amigapathaddr = self.snip.getaddrstr(amigapath)
        lock = self.doslib.Lock(amigapathaddr, self.doslib.ACCESS_READ)
        if not lock:
            print("Could not Lock() source file.")
            wx.CallAfter(self.UpdateStatus, "SrcFile?")
            return
        if not self.doslib.Examine(lock, self.bufaddr):
            print("Could not Examine() lock.")
            self.doslib.UnLock(lock)
            wx.CallAfter(self.UpdateStatus, "SrcFile?")
            return
        self.doslib.UnLock(lock)
        length = self.amiga.peek32(self.bufaddr + self.doslib.fib_Size)
        print(f"Source file length: {length}")
        if self.abort.is_set():
            wx.CallAfter(self.UpdateStatus, "UserStop.")
            print("User stopped.")
            return
        dosfh = self.doslib.Open(amigapathaddr, self.doslib.MODE_OLDFILE)
        if not dosfh:
            print("Could not Open() source file.")
            wx.CallAfter(self.UpdateStatus, "SrcFile?")
            return
        #"wb" truncates, so the destination is not touched until the source is known to be readable.
        try:
            fh = open(localpath, "wb")
        except:
            fh = None
        if not fh:
            print("Could not open destination file.")
            wx.CallAfter(self.UpdateStatus, "DstFile?")
            self.doslib.Close(dosfh)
            return
        blocks = length // self.bufsize
        if length % self.bufsize:
            blocks += 1
        wx.CallAfter(self.UpdateProgressRange, blocks)
        block = 0
        wx.CallAfter(self.UpdateProgressValue, block)
        for offset in range(0, length, self.bufsize):
            wx.CallAfter(self.UpdateStatus, "Read")
            remaining = length - offset
            stepsize = min(remaining, self.bufsize)
            print(f"transferring {hex(stepsize)} at offset {hex(offset)} remaining {hex(remaining)}")
            returnedLength = self.doslib.Read(dosfh, self.bufaddr, self.bufsize)
            if returnedLength != stepsize:
                print(f"returnedLength: {hex(returnedLength)}")
                print("Error: size read != requested length.")
                self.doslib.Close(dosfh)
                fh.close()
                wx.CallAfter(self.UpdateStatus, "IOErr.")
                return
            if self.abort.is_set():
                success = self.doslib.Close(dosfh)
                fh.close()
                wx.CallAfter(self.UpdateStatus, "UserStop.")
                print("User stopped.")
                return
            wx.CallAfter(self.UpdateStatus, "Xfer+CRC")
            fh.write(self.snip.packedreadmem(self.bufaddr, returnedLength))
            block += 1
            wx.CallAfter(self.UpdateProgressValue, block)
            if self.abort.is_set():
                success = self.doslib.Close(dosfh)
                fh.close()
                wx.CallAfter(self.UpdateStatus, "UserStop.")
                print("User stopped.")
                return
        print("Closing file.")
        wx.CallAfter(self.UpdateStatus, "Close")
        fh.close()
        success = self.doslib.Close(dosfh)
        print("Transfer end.")
        self.done = True
        wx.CallAfter(self.UpdateStatus, "Done.")
        return
    #A volume named wrongly is among them, and its flush would ask for it as the transfer's Lock did.
    @norequesters
    def _flushvolumes(self):
        while self.volumes:
            self.dosutil.flush(f"{self.volumes.pop()}:")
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
    def Enablement(self, enable):
        self.m_exit.Enable(enable)
        self.m_overwrite.Enable(enable)
        self.m_fromamiga.Enable(enable)
        self.m_toamiga.Enable(enable)
        self.m_localpath.Enable(enable)
        self.m_localsource.Enable(enable)
        self.m_localtarget.Enable(enable)
        self.m_amigapath.Enable(enable)
        self.m_browse.Enable(enable)
        return
    def DosSetup(self, endcallback, ser, amiga, execlib, snip):
        self.Bind(wx.EVT_CLOSE, self.onCloseSetup)
        self.m_status.ChangeValue(u'Setup')
        self.endcallback = endcallback
        self.ser = ser
        self.amiga = amiga
        self.execlib = execlib
        self.snip = snip
        self.wantclose = False
        #CleanUp can run before DosSetupWorker gets anywhere, and app.py reuses the frame, so everything it gives back has to be current and not the last invocation's.
        self.dosbase = None
        self.bufaddr = None
        self.picker = None
        self.volumes = set()
        self.timer = wx.Timer(self)
        self.Bind(wx.EVT_TIMER, self.onTimer, self.timer)
        self.Enablement(False)
        self.m_abort.Enable(False)
        self.abort.clear()
        threading.Thread(target=self.DosSetupWorker).start()
        return
    def DosSetupWorker(self):
        try:
            #A floppy session's snippet ends the call proxy, so it comes back here.
            self.amiga.start(self.snip)
            wx.CallAfter(self.UpdateStatus, "DOSOpen")
            dosname = self.snip.getaddrstr("dos.library")
            self.dosbase = self.execlib.OldOpenLibrary(dosname)
            if not self.dosbase:
                print("dos.library not available, bailing out.")
                wx.CallAfter(self.UpdateStatus, "NoDOS?!")
                wx.CallAfter(self.CleanUp)
                return
            wx.CallAfter(self.UpdateStatus, "Buffer")
            #DosUtils' size, so the floppy is not left idle long enough to stop while the next chunk moves.
            self.bufsize = 4096
            print(f"Allocating bufsize {hex(self.bufsize)}")
            self.bufaddr = self.execlib.AllocMem(self.bufsize, self.execlib.MEMF_PUBLIC)
            if not self.bufaddr:
                print("Couldn't allocate the transfer buffer. Aborting.")
                wx.CallAfter(self.UpdateStatus, "NoBuffer")
                wx.CallAfter(self.CleanUp)
                return
            print(f"Allocated buffer @ {hex(self.bufaddr)}")
            self.doslib = DosLibrary(debugger=self.amiga, base=self.dosbase, execlib=self.execlib)
            self.dosutil = DosUtils(debugger=self.amiga, execlib=self.execlib, doslib=self.doslib, snippets=self.snip)
            wx.CallAfter(self.DosSetupDone)
        except BaseException as error:
            #Without this the thread dies silently, and since the endcallback is what hands control back, the frame stays disabled at its last status and the tool menu never returns. CleanUpWorker gives back only what was reached.
            print(f"Setup failed: {type(error).__name__}: {error}")
            wx.CallAfter(self.UpdateStatus, "SetupFail")
            wx.CallAfter(self.CleanUp)
        return
    def DosSetupDone(self):
        wx.CallAfter(self.UpdateStatus, "Ready.")
        wx.CallAfter(self.Enablement, True)
        self.Unbind(wx.EVT_CLOSE, handler=self.onCloseSetup)
        self.Bind(wx.EVT_CLOSE, self.onClose)
        return
    def CleanUp(self):
        self.Enablement(False)
        threading.Thread(target=self.CleanUpWorker).start()
        return
    def CleanUpWorker(self):
        print("CleanUp start.")
        try:
            #Forgotten as it is given back, so a second CleanUp gives nothing back twice.
            if self.bufaddr:
                self.execlib.FreeMem(self.bufaddr, self.bufsize)
                self.bufaddr = None
            if self.dosbase:
                if self.volumes:
                    self._flushvolumes()
                self.execlib.CloseLibrary(self.dosbase)
                self.dosbase = None
            print("CleanUp done.")
        except BaseException as error:
            print(f"CleanUp failed: {type(error).__name__}: {error}")
        finally:
            #Always, even when the machine could not be told: CleanUp has already disabled the frame, so a thread that dies here leaves the window stuck and app.py without its menu.
            wx.CallAfter(self.endcallback)
        return
