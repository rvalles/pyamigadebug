import io
import math
import threading
import wx
from ..intuition import Intuition
from ..screengrab import grab, LACE, SUPERHIRES, HIRES
def pixelshape(modes):
    #The display pixels across and down that one of the screen's takes at zoom 1 to keep the shape a monitor gives it: lores is twice hires and four times superhires across, and a line without interlace twice an interlaced one.
    (across, down) = (1 if modes & SUPERHIRES else 2 if modes & HIRES else 4, 2 if modes & LACE else 4)
    return (across // math.gcd(across, down), down // math.gcd(across, down))
def largestzoom(width, height, shape, room):
    #The largest whole zoom at which a screen of this size and pixel shape fits in room, and never less than 1.
    return max(1, min(room[0] // (width * shape[0]), room[1] // (height * shape[1])))
class IntuitionFrame(wx.Frame):
    def __init__(self):
        (self.endcallback, self.session, self.shot, self.png, self.image, self.shape, self.zoom, self.maxzoom) = (None, None, None, None, None, (1, 1), 1, 1)
        (self.busy, self.wantclose) = (False, False)
        super().__init__(None, id=wx.ID_ANY, title=u"amigaXfer Intuition Tool", pos=wx.DefaultPosition, size=wx.Size(660, 420), style=wx.DEFAULT_FRAME_STYLE | wx.TAB_TRAVERSAL)
        self.SetSizeHints(wx.DefaultSize, wx.DefaultSize)
        self.SetBackgroundColour(wx.SystemSettings.GetColour(wx.SYS_COLOUR_3DLIGHT))
        font = wx.Font(wx.NORMAL_FONT.GetPointSize(), wx.FONTFAMILY_TELETYPE, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL, False, wx.EmptyString)
        sizer = wx.BoxSizer(wx.VERTICAL)
        top = wx.BoxSizer(wx.HORIZONTAL)
        self.m_screenmsg = wx.StaticText(self, wx.ID_ANY, u"Screen", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_screenmsg.Wrap(-1)
        top.Add(self.m_screenmsg, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_screen = wx.Choice(self, wx.ID_ANY, wx.DefaultPosition, wx.DefaultSize, [], 0)
        self.m_screen.SetToolTip(u"Intuition's screens, front to back")
        top.Add(self.m_screen, 1, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_zoommsg = wx.StaticText(self, wx.ID_ANY, u"Zoom", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_zoommsg.Wrap(-1)
        top.Add(self.m_zoommsg, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_zoomout = wx.Button(self, wx.ID_ANY, u"-", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_zoomout.SetInitialSize(wx.Size(self.m_zoomout.GetBestSize().height, -1))
        top.Add(self.m_zoomout, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_zoom = wx.TextCtrl(self, wx.ID_ANY, wx.EmptyString, wx.DefaultPosition, wx.DefaultSize, wx.TE_READONLY)
        self.m_zoom.SetFont(font)
        self.m_zoom.SetToolTip(u"The display pixels across and down for each pixel of the screen")
        self.m_zoom.SetInitialSize(self.m_zoom.GetSizeFromTextSize(self.m_zoom.GetTextExtent("A" * 5)))
        top.Add(self.m_zoom, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_zoomin = wx.Button(self, wx.ID_ANY, u"+", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_zoomin.SetInitialSize(wx.Size(self.m_zoomin.GetBestSize().height, -1))
        top.Add(self.m_zoomin, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        sizer.Add(top, 0, wx.EXPAND, 5)
        self.m_view = wx.ScrolledWindow(self, wx.ID_ANY, wx.DefaultPosition, wx.DefaultSize, wx.HSCROLL | wx.VSCROLL)
        self.m_view.SetScrollRate(8, 8)
        self.m_picture = wx.StaticBitmap(self.m_view, wx.ID_ANY, wx.NullBitmap, wx.DefaultPosition, wx.DefaultSize, 0)
        sizer.Add(self.m_view, 1, wx.ALL | wx.EXPAND, 5)
        middle = wx.BoxSizer(wx.HORIZONTAL)
        self.m_targetmsg = wx.StaticText(self, wx.ID_ANY, u"PNG file", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_targetmsg.Wrap(-1)
        middle.Add(self.m_targetmsg, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_target = wx.FilePickerCtrl(self, wx.ID_ANY, wx.EmptyString, u"Select a file", u"*.png", wx.DefaultPosition, wx.DefaultSize, wx.FLP_OVERWRITE_PROMPT | wx.FLP_SAVE | wx.FLP_USE_TEXTCTRL)
        middle.Add(self.m_target, 1, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_save = wx.Button(self, wx.ID_ANY, u"Save", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_save.SetToolTip(u"Writes the screen as it is in the Amiga's memory, a pixel for each of its own, whatever the zoom")
        middle.Add(self.m_save, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        sizer.Add(middle, 0, wx.EXPAND, 5)
        bottom = wx.BoxSizer(wx.HORIZONTAL)
        self.m_status = wx.TextCtrl(self, wx.ID_ANY, u"Init", wx.DefaultPosition, wx.DefaultSize, wx.TE_READONLY)
        self.m_status.SetFont(font)
        self.m_status.SetInitialSize(self.m_status.GetSizeFromTextSize(self.m_status.GetTextExtent("A" * 9)))
        bottom.Add(self.m_status, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_info = wx.TextCtrl(self, wx.ID_ANY, wx.EmptyString, wx.DefaultPosition, wx.DefaultSize, wx.TE_READONLY)
        bottom.Add(self.m_info, 1, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_exit = wx.Button(self, wx.ID_ANY, u"Exit", wx.DefaultPosition, wx.DefaultSize, 0)
        bottom.Add(self.m_exit, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        sizer.Add(bottom, 0, wx.EXPAND, 5)
        self.SetSizer(sizer)
        self.Layout()
        self.Centre(wx.BOTH)
        self.m_screen.Bind(wx.EVT_CHOICE, self.onScreenChosen)
        self.m_save.Bind(wx.EVT_BUTTON, self.onSavePressed)
        self.m_zoomout.Bind(wx.EVT_BUTTON, self.onZoomOutPressed)
        self.m_zoomin.Bind(wx.EVT_BUTTON, self.onZoomInPressed)
        self.m_exit.Bind(wx.EVT_BUTTON, self.onExitPressed)
        return
    def UpdateStatus(self, status):
        self.m_status.ChangeValue(status)
        return
    def Enablement(self, enable):
        self.m_screen.Enable(enable and self.m_screen.GetCount() > 0)
        self.m_target.Enable(enable and self.shot is not None)
        self.m_save.Enable(enable and self.shot is not None)
        self.m_zoomout.Enable(enable and self.shot is not None and self.zoom > 1)
        self.m_zoomin.Enable(enable and self.shot is not None and self.zoom < self.maxzoom)
        self.m_exit.Enable(enable)
        return
    def onCloseSetup(self, event):
        if event.CanVeto():
            event.Veto()
        return
    def onClose(self, event):
        if event.CanVeto():
            event.Veto()
        self.Leave()
        return
    def onExitPressed(self, event):
        self.Leave()
        return
    def Leave(self):
        if self.wantclose:
            return
        self.wantclose = True
        #A screen being read is read to its end: the window goes when it has come.
        if not self.busy:
            self.UpdateStatus("CleanUp")
            self.CleanUp()
        return
    def onScreenChosen(self, event):
        self.Grab(self.m_screen.GetSelection())
        return
    def onZoomOutPressed(self, event):
        self.zoom = max(1, self.zoom - 1)
        self.Draw()
        self.Enablement(True)
        return
    def onZoomInPressed(self, event):
        self.zoom = min(self.maxzoom, self.zoom + 1)
        self.Draw()
        self.Enablement(True)
        return
    def onSavePressed(self, event):
        path = self.m_target.GetPath()
        if not path:
            self.UpdateStatus("File?")
            print("No PNG file selected.")
            return
        try:
            with open(path, "wb") as fh:
                fh.write(self.png)
        except OSError as error:
            self.UpdateStatus("FileErr.")
            print(f"Could not write {path}: {error}")
            return
        print(f"Saved {self.shot.describe()}: {path}")
        self.UpdateStatus("Saved.")
        return
    def Room(self):
        #What this computer's display leaves for the picture: its work area less all of the window that is not the picture.
        area = wx.Display(max(0, wx.Display.GetFromWindow(self))).GetClientArea()
        (window, view) = (self.GetSize(), self.m_view.GetClientSize())
        return (area.width - (window.width - view.width), area.height - (window.height - view.height))
    def Draw(self):
        (across, down) = (self.shape[0] * self.zoom, self.shape[1] * self.zoom)
        room = self.Room()
        bitmap = wx.Bitmap(self.image.Scale(self.shot.width * across, self.shot.height * down, wx.IMAGE_QUALITY_NEAREST))
        self.m_picture.SetBitmap(bitmap)
        self.m_picture.SetSize(bitmap.GetSize())
        self.m_view.SetVirtualSize(bitmap.GetSize())
        self.m_zoom.ChangeValue(f"{across}x{down}")
        #The window as large as the picture wherever the display has the room, then free to be made smaller again.
        self.m_view.SetMinSize(wx.Size(min(bitmap.GetWidth(), max(room[0], 64)), min(bitmap.GetHeight(), max(room[1], 64))))
        self.Fit()
        self.m_view.SetMinSize(wx.Size(64, 64))
        #Grown from where it stood, the window could reach past the display's edge.
        (area, place, size) = (wx.Display(max(0, wx.Display.GetFromWindow(self))).GetClientArea(), self.GetPosition(), self.GetSize())
        self.Move(max(area.x, min(place.x, area.x + area.width - size.width)), max(area.y, min(place.y, area.y + area.height - size.height)))
        return
    def Blank(self, info):
        (self.shot, self.png, self.image) = (None, None, None)
        self.m_picture.SetBitmap(wx.NullBitmap)
        self.m_view.SetVirtualSize(wx.Size(0, 0))
        self.Describe(info)
        self.m_zoom.ChangeValue(wx.EmptyString)
        return
    def Describe(self, info):
        self.m_info.ChangeValue(info)
        #Whole in the tip, where the window is too narrow for it.
        self.m_info.SetToolTip(info)
        return
    def Grab(self, number):
        self.busy = True
        self.Enablement(False)
        self.UpdateStatus("Grabbing")
        threading.Thread(target=self.GrabWorker, args=(number,)).start()
        return
    def GrabWorker(self, number):
        try:
            shot = grab(self.session, str(number))
            wx.CallAfter(self.GrabDone, shot, shot.png())
        except (LookupError, ValueError) as error:
            #A screen this does not convert: a graphics card's, or a dual-playfield one.
            print(f"Not grabbed: {error}")
            wx.CallAfter(self.GrabFailed, "NoGrab?", str(error))
        except BaseException as error:
            print(f"GRAB FAILED: {type(error).__name__}: {error}")
            wx.CallAfter(self.GrabFailed, "GrabFail.", f"{type(error).__name__}: {error}")
        return
    def GrabFailed(self, status, reason):
        #The screen picked is not the one shown before it, so that picture goes.
        self.Blank(reason)
        self.GrabEnded(status)
        return
    def GrabDone(self, shot, png):
        (self.shot, self.png, self.image, self.shape) = (shot, png, wx.Image(io.BytesIO(png), wx.BITMAP_TYPE_PNG), pixelshape(shot.modes))
        self.maxzoom = largestzoom(shot.width, shot.height, self.shape, self.Room())
        self.zoom = self.maxzoom
        self.Draw()
        self.Describe(shot.describe())
        print(f"Grabbed {shot.describe()}; shown {self.m_zoom.GetValue()} display pixels to each of its own.")
        self.GrabEnded("Ready.")
        return
    def GrabEnded(self, status):
        self.busy = False
        self.UpdateStatus(status)
        if self.wantclose:
            self.UpdateStatus("CleanUp")
            self.CleanUp()
            return
        self.Enablement(True)
        return
    def IntuitionSetup(self, endcallback, session):
        self.Bind(wx.EVT_CLOSE, self.onCloseSetup)
        self.m_status.ChangeValue(u"Setup")
        (self.endcallback, self.session, self.busy, self.wantclose) = (endcallback, session, False, False)
        self.m_screen.Clear()
        self.Blank(wx.EmptyString)
        self.Enablement(False)
        threading.Thread(target=self.SetupWorker).start()
        return
    def SetupWorker(self):
        try:
            #A floppy session's snippet ends the call proxy, so it comes back here.
            self.session.amiga.start(self.session.snip)
            intuition = Intuition(self.session)
            try:
                screens = intuition.screens()
            finally:
                intuition.close()
            wx.CallAfter(self.SetupDone, screens)
        except BaseException as error:
            #Without this the thread dies silently, and since the endcallback is what hands control back, the frame stays disabled at its last status and the tool menu never returns.
            print(f"Setup failed: {type(error).__name__}: {error}")
            wx.CallAfter(self.UpdateStatus, "SetupFail")
            wx.CallAfter(self.CleanUp)
        return
    def SetupDone(self, screens):
        self.Unbind(wx.EVT_CLOSE, handler=self.onCloseSetup)
        self.Bind(wx.EVT_CLOSE, self.onClose)
        self.m_screen.Set([screen.describe() for screen in screens])
        if not screens:
            print("Intuition has no screen open.")
            self.UpdateStatus("NoScreen")
            self.Enablement(True)
            return
        print("Intuition's screens, front to back: " + "; ".join(screen.describe() for screen in screens))
        self.m_screen.SetSelection(0)
        self.Grab(0)
        return
    def CleanUp(self):
        self.Enablement(False)
        wx.CallAfter(self.endcallback)
        return
