import collections
import json
import os
import threading
import time
import wx
from ..cli.disk import commandlines, describepart, identitylines, reachlines
from ..debugger import DebuggerCallError
from ..hdunit import Disk, disks, gayleport, readimage, released, stalenodes
from ..rdb import dostypename, signed, size
class Stopped(Exception):
    pass
class Watched(object):
    #An export whose reads are told as they come, for a bar finer than readimage's checkpoints, and refused once a stop is asked for: readimage then leaves its sidecar as an interrupted read's.
    def __init__(self, export, tell, stopped):
        (self.export, self.tell, self.stopped) = (export, tell, stopped)
    def __getattr__(self, name):
        return getattr(self.export, name)
    def read(self, offset, length):
        if self.stopped():
            raise Stopped()
        data = self.export.read(offset, length)
        self.tell(length)
        return data
def clock(seconds):
    return f"{int(seconds) // 3600}:{int(seconds) // 60 % 60:02d}:{int(seconds) % 60:02d}"
#check()'s two lines on what drivers in general reach, which a partition's reach line answers for the one device it is shown under.
GENERAL = ("past 4 GiB, out of the standard 32-bit commands' reach", "past the drive's CHS size of")
def concerns(line, name, block, others):
    #Whether a flagged line of a disk's report is about one partition: check()'s, dangers()'s and stalenodes()'s lines name it first, an overlap names two, and what reading found names its PART block.
    text = line.split(": ", 1)[1]
    if text.startswith("partitions "):
        return any(text in (f"partitions {name} and {other} overlap", f"partitions {other} and {name} overlap") for other in others)
    text = text[len("partition "):] if text.startswith("partition ") else text
    return text.lower().startswith((f"{name.lower()}: ", f"{name.lower()} starts at block ")) or block is not None and text.startswith(f"PART at block {block}: ")
def partreach(disk, commands, name, first, end):
    #What the device a partition is shown under reaches of its bytes first to end, by each way that device has.
    (bs, reach) = (disk.bd.blocksize, disk.reach(commands))
    of = lambda top: "all of it" if end <= top else "none of it" if first >= top else f"its first {size((top - first) // bs, bs)}"
    if disk.gayle:
        return f"reach of {name}: our own IDE code: {of(reach['gayle'])}"
    ways = ["TD64"] * bool(commands["td64"]) + ["NSD"] * bool(commands["nsd"] and disk.bd.backend.NSCMD_TD_READ64 in commands["nsd"])
    far = "" if end <= 1 << 32 else f"; it ends past 4 GiB, where {disk.device} has " + (" and ".join(ways) if ways else "neither TD64 nor NSD")
    return f"reach of {name}: {disk.device}'s own commands: {of(reach['device'])}; HD_SCSICMD: {of(reach['scsi']) if commands['inquiry'] or commands['capacity'] else 'not answered'}{far}"
def partlines(disk, commands, table, nodes, lines):
    #Each partition of a disk as a text of its own, by its name in lower case: what the table says of it, AmigaOS's node for it, the commands of the device it is shown under and what they reach of it, and the report's flagged lines about it. One AmigaOS has and the table has not is told by its node.
    (bs, head, out) = (disk.bd.blocksize, lines[0].split(": ", 1)[0], {})
    flagged = [line for line in lines if line.startswith(("WARNING:", "PROBLEM:", "DANGER:", "STALE:")) and not any(phrase in line for phrase in GENERAL)]
    asked = ["commands and reach: not asked, NoProbe ticked"] if commands is None else commandlines(disk, commands)
    known = {node["name"].lower(): node for node in nodes}
    names = [part.name for part in table.partitions]
    for part in table.partitions:
        (env, node) = (part.env, known.get(part.name.lower()))
        text = [f"{part.name} on {head}", f"{dostypename(env['DosType']) if 'DosType' in env else 'no DosType'}, {size(part.count, bs) if part.count else 'not placed'}, {'bootable' if part.bootable else 'not bootable'}, {'not mounted' if part.nomount else 'mounted'} at boot"]
        if part.count:
            text.append(f"blocks {part.first} to {part.first + part.count - 1} ({part.count} blocks), bytes {part.first * bs:#x} to {(part.first + part.count) * bs:#x}")
        text.append(f"cylinders {env.get('LowCyl')} to {env.get('HighCyl')} of {env.get('Surfaces')} x {env.get('BlocksPerTrack')} x {env.get('SizeBlock', 0) * 4} bytes, PART at block {part.block}")
        text.append(", ".join([f"{name} {env[name]:#x}" if name in ("MaxTransfer", "Mask") else f"{name} {signed(env[name]) if name == 'BootPri' else env[name]}" for name in ("NumBuffers", "BufMemType", "MaxTransfer", "Mask", "BootPri", "Reserved", "PreAlloc", "SectorPerBlock", "BootBlocks") if name in env] + [f"DevFlags {part.devflags:#x}"]))
        text += [f"handler in the RDB: {dostypename(fs.dostype)} {fs.version >> 16}.{fs.version & 0xffff}, FSHD at block {fs.block}" for fs in table.filesystems if fs.dostype == env.get("DosType")]
        text.append("AmigaOS: " + (describepart(node, bs) if node else "no boot node or DOS device of that name"))
        text += asked + ([partreach(disk, commands, part.name, part.first * bs, (part.first + part.count) * bs)] if commands is not None and part.count else [])
        out[part.name.lower()] = text + [line for line in flagged if concerns(line, part.name, part.block, names)]
    for node in nodes:
        if node["name"].lower() not in out:
            text = [f"{node['name']} on {head}", "AmigaOS: " + describepart(node, bs), "the disk's RDB has no partition of that name" if table.rdsk else "the disk has no RDB"]
            text += asked + ([partreach(disk, commands, node["name"], node["first"], node["end"])] if commands is not None else [])
            out[node["name"].lower()] = text + [line for line in flagged if concerns(line, node["name"], None, names)]
    return out
class HddFrame(wx.Frame):
    #A disk is named (device, unit, gayle), gayle for Gayle's IDE port through our own code, as the CLI's --gayle.
    HINT = "Pick a disk for what the CLI's disk show says of it: the commands its driver answers and how far each reaches, its RDB's partitions and handlers with their warnings, and AmigaOS's view of them. Pick a partition for the same of it alone. The CLI's disk verbs do more: restoring, editing and formatting among it."
    def __init__(self):
        (self.endcallback, self.session, self.busy, self.wantclose, self.stop, self.filling) = (None, None, False, False, False, False)
        (self.reports, self.listing, self.samples, self.began) = ({}, [], collections.deque(), 0.0)
        super().__init__(None, id=wx.ID_ANY, title=u"amigaXfer HDD Tool", pos=wx.DefaultPosition, size=wx.Size(1000, 620), style=wx.DEFAULT_FRAME_STYLE | wx.TAB_TRAVERSAL)
        self.SetSizeHints(wx.DefaultSize, wx.DefaultSize)
        self.SetBackgroundColour(wx.SystemSettings.GetColour(wx.SYS_COLOUR_3DLIGHT))
        font = wx.Font(wx.NORMAL_FONT.GetPointSize(), wx.FONTFAMILY_TELETYPE, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL, False, wx.EmptyString)
        sizer = wx.BoxSizer(wx.VERTICAL)
        top = wx.BoxSizer(wx.HORIZONTAL)
        self.m_tree = wx.TreeCtrl(self, wx.ID_ANY, wx.DefaultPosition, wx.DefaultSize, wx.TR_HAS_BUTTONS | wx.TR_HIDE_ROOT | wx.TR_LINES_AT_ROOT | wx.TR_SINGLE)
        self.m_tree.SetToolTip(u"The disks AmigaOS has partitions on, and Gayle's IDE port where there is one")
        top.Add(self.m_tree, 2, wx.ALL | wx.EXPAND, 5)
        self.m_report = wx.TextCtrl(self, wx.ID_ANY, wx.EmptyString, wx.DefaultPosition, wx.DefaultSize, wx.TE_MULTILINE | wx.TE_READONLY)
        self.m_report.SetFont(font)
        top.Add(self.m_report, 3, wx.ALL | wx.EXPAND, 5)
        sizer.Add(top, 1, wx.EXPAND, 5)
        middle = wx.BoxSizer(wx.HORIZONTAL)
        self.m_targetmsg = wx.StaticText(self, wx.ID_ANY, u"Image file", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_targetmsg.Wrap(-1)
        middle.Add(self.m_targetmsg, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_target = wx.FilePickerCtrl(self, wx.ID_ANY, wx.EmptyString, u"Select a file", wx.EmptyString, wx.DefaultPosition, wx.DefaultSize, wx.FLP_SAVE | wx.FLP_USE_TEXTCTRL)
        middle.Add(self.m_target, 1, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_backuprdb = wx.Button(self, wx.ID_ANY, u"Backup RDB", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_backuprdb.SetToolTip(u"Saves the picked disk's RDB blocks, with a .json beside them naming the disk")
        middle.Add(self.m_backuprdb, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_backuppart = wx.Button(self, wx.ID_ANY, u"Backup partition", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_backuppart.SetToolTip(u"Saves the picked partition's blocks as an image, its .json beside it; stopped, the same again goes on from where it stopped")
        middle.Add(self.m_backuppart, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        sizer.Add(middle, 0, wx.EXPAND, 5)
        self.m_progress = wx.Gauge(self, wx.ID_ANY, 1000, wx.DefaultPosition, wx.DefaultSize, wx.GA_HORIZONTAL)
        self.m_progress.SetValue(0)
        sizer.Add(self.m_progress, 0, wx.ALL | wx.EXPAND, 5)
        bottom = wx.BoxSizer(wx.HORIZONTAL)
        self.m_status = wx.TextCtrl(self, wx.ID_ANY, u"Init", wx.DefaultPosition, wx.DefaultSize, wx.TE_READONLY)
        self.m_status.SetFont(font)
        self.m_status.SetInitialSize(self.m_status.GetSizeFromTextSize(self.m_status.GetTextExtent("A" * 9)))
        bottom.Add(self.m_status, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_noprobe = wx.CheckBox(self, wx.ID_ANY, u"NoProbe", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_noprobe.SetToolTip(u"Asks a driver for the disk's size alone, for one that might not survive more; its commands, reach and identity then go unknown")
        bottom.Add(self.m_noprobe, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        bottom.Add((0, 0), 1, wx.EXPAND, 5)
        for (name, label, width) in (("m_rate", u"Rate", 12), ("m_left", u"Left", 8), ("m_time", u"Time", 8)):
            message = wx.StaticText(self, wx.ID_ANY, label, wx.DefaultPosition, wx.DefaultSize, 0)
            message.Wrap(-1)
            bottom.Add(message, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
            field = wx.TextCtrl(self, wx.ID_ANY, wx.EmptyString, wx.DefaultPosition, wx.DefaultSize, wx.TE_READONLY | wx.TE_RIGHT)
            field.SetFont(font)
            field.SetInitialSize(field.GetSizeFromTextSize(field.GetTextExtent("A" * width)))
            bottom.Add(field, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
            setattr(self, name, field)
        self.m_rescan = wx.Button(self, wx.ID_ANY, u"Rescan", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_rescan.SetToolTip(u"Lists the disks again and forgets what was read of each")
        bottom.Add(self.m_rescan, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_stop = wx.Button(self, wx.ID_ANY, u"Stop", wx.DefaultPosition, wx.DefaultSize, 0)
        bottom.Add(self.m_stop, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_exit = wx.Button(self, wx.ID_ANY, u"Exit", wx.DefaultPosition, wx.DefaultSize, 0)
        bottom.Add(self.m_exit, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        sizer.Add(bottom, 0, wx.EXPAND, 5)
        self.SetSizer(sizer)
        self.Layout()
        self.Centre(wx.BOTH)
        self.m_tree.Bind(wx.EVT_TREE_SEL_CHANGED, self.onPicked)
        self.m_backuprdb.Bind(wx.EVT_BUTTON, self.onBackupRdbPressed)
        self.m_backuppart.Bind(wx.EVT_BUTTON, self.onBackupPartPressed)
        self.m_rescan.Bind(wx.EVT_BUTTON, self.onRescanPressed)
        self.m_stop.Bind(wx.EVT_BUTTON, self.onStopPressed)
        self.m_exit.Bind(wx.EVT_BUTTON, self.onExitPressed)
        return
    def UpdateStatus(self, status):
        self.m_status.ChangeValue(status)
        return
    def Picked(self):
        #The tree's pick as (kind, disk, partition name or None), or None with nothing picked.
        item = self.m_tree.GetSelection()
        return self.m_tree.GetItemData(item) if item.IsOk() else None
    def Enablement(self, enable):
        picked = self.Picked()
        report = self.reports.get(picked[1]) if picked else None
        self.m_tree.Enable(enable)
        self.m_target.Enable(enable)
        self.m_backuprdb.Enable(bool(enable and report and report["opened"]))
        self.m_backuppart.Enable(bool(enable and report and report["opened"] and picked[2] is not None and picked[2].lower() in [name.lower() for (name, label) in report["parts"]]))
        self.m_noprobe.Enable(enable)
        self.m_rescan.Enable(enable)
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
        (self.wantclose, self.stop) = (True, True)
        #Work under way ends at its next safe point, and the window goes then.
        if not self.busy:
            self.UpdateStatus("CleanUp")
            self.CleanUp()
        return
    def onStopPressed(self, event):
        self.stop = True
        self.m_stop.Enable(False)
        self.UpdateStatus("Stopping")
        return
    def Begin(self, status, worker, *args):
        (self.busy, self.stop) = (True, False)
        self.Enablement(False)
        self.UpdateStatus(status)
        threading.Thread(target=worker, args=args).start()
        return
    def End(self, status):
        self.busy = False
        self.m_stop.Enable(False)
        self.UpdateStatus(status)
        if self.wantclose:
            self.UpdateStatus("CleanUp")
            self.CleanUp()
            return
        self.Enablement(True)
        return
    def Read(self, key, noprobe):
        #One disk as the CLI's disk show prints it, and its RDB's partitions. A disk that does not open or answer leaves its refusal as the last line.
        (device, unit, gayle) = key
        report = {"lines": [], "parts": [], "about": {}, "opened": False, "label": f"Gayle IDE unit {unit}" if gayle else None, "notes": 0}
        lines = report["lines"]
        try:
            with Disk(self.session, device=device, unit=unit, gayle=gayle, probe=gayle or not noprobe) as disk:
                report["opened"] = True
                lines.append(disk.describe())
                if gayle:
                    report["label"] += f": {disk.bd.backend.model}, {size(disk.bd.blocks, disk.bd.blocksize)}"
                commands = None if noprobe and not gayle else disk.commands()
                if commands is None:
                    lines.append("commands, reach and identity: not asked, NoProbe ticked")
                else:
                    lines += commandlines(disk, commands) + reachlines(disk, commands) + identitylines(disk, commands)
                table = disk.rdb()
                nodes = disk.nodes()
                lines += table.lines()
                lines += [f"DANGER: partition {line}" for (name, line) in disk.dangers(table, nodes)] if table.rdsk else []
                if table.rdsk:
                    (gaps, cylinder) = (table.free(), table.rdsk.cylblocks)
                    lines.append("free: " + (", ".join(f"cylinders {low} to {high} ({size((high - low + 1) * cylinder, table.blocksize)})" for (low, high) in gaps) if gaps else "none"))
                lines.append("AmigaOS:" + ("" if nodes else f" no boot node or DOS device names {device} unit {unit}"))
                lines += ["  " + describepart(part, disk.bd.blocksize) for part in nodes]
                lines += [f"STALE: {line}" for line in stalenodes(nodes, table, disk.bd.blocksize)] if table.rdsk else []
                report["about"] = partlines(disk, commands, table, nodes, lines)
                volumes = {part["name"].lower(): part["volume"] for part in nodes if part["volume"]}
                for part in table.partitions:
                    words = [dostypename(part.env["DosType"]) if "DosType" in part.env else "no DosType", size(part.count, table.blocksize) if part.count else "not placed"] + ["bootable"] * bool(part.bootable) + ["not mounted"] * bool(part.nomount)
                    report["parts"].append((part.name, f"{part.name}: {', '.join(words)}" + (f", volume {volumes[part.name.lower()]}" if part.name.lower() in volumes else "")))
        except (IOError, ValueError, DebuggerCallError) as error:
            lines.append(f"ERROR: {error}")
            if gayle and not report["opened"]:
                report["label"] += f": {error}"
        report["notes"] = sum(line.startswith(("WARNING:", "PROBLEM:", "DANGER:", "STALE:", "ERROR:")) for line in lines)
        return report
    def HddSetup(self, endcallback, session):
        self.Bind(wx.EVT_CLOSE, self.onCloseSetup)
        (self.endcallback, self.session, self.wantclose) = (endcallback, session, False)
        self.m_stop.Enable(False)
        self.Scan("Setup", True)
        return
    def onRescanPressed(self, event):
        self.Scan("Scanning", False)
        return
    def Scan(self, status, first):
        self.filling = True
        self.m_tree.DeleteAllItems()
        self.filling = False
        (self.reports, self.listing) = ({}, [])
        self.m_report.ChangeValue(wx.EmptyString)
        self.Meter(None)
        self.Begin(status, self.ScanWorker, first, self.m_noprobe.GetValue())
        return
    def ScanWorker(self, first, noprobe):
        try:
            #A floppy session's snippet ends the call proxy, so it comes back here.
            self.session.amiga.start(self.session.snip)
            (found, listing, reports) = ({}, [], {})
            try:
                #Floppies are the floppy tool's.
                found = {key: disk for (key, disk) in disks(self.session).items() if key[0] != "trackdisk.device"}
            except (IOError, ValueError, DebuggerCallError) as error:
                listing.append(f"ERROR: AmigaOS's disks could not be listed: {error}")
            for ((device, unit), disk) in sorted(found.items(), key=lambda item: (item[0][0].lower(), item[0][1])):
                listing.append(f"{device}{' ' + disk['version'] if disk['version'] else ''} unit {unit}:")
                listing += ["  " + describepart(part, 512) for part in disk["partitions"]]
            if not found:
                listing.append("AmigaOS knows of no partition on any disk.")
            (gayle, why) = gayleport(self.session)
            listing.append(f"Gayle's IDE port: {'scanned by our own code' if gayle else 'not scanned'}; {why}.")
            for unit in (0, 1) if gayle else ():
                reports[("scsi.device", unit, True)] = self.Read(("scsi.device", unit, True), noprobe)
            for line in listing + [report["label"] for report in reports.values()]:
                print(line)
            wx.CallAfter(self.ScanDone, found, listing, reports)
        except BaseException as error:
            #Without this the thread dies silently, and since the endcallback is what hands control back, the frame stays disabled at its last status and the tool menu never returns.
            print(f"{'Setup' if first else 'Scan'} failed: {type(error).__name__}: {error}")
            if first:
                wx.CallAfter(self.UpdateStatus, "SetupFail")
                wx.CallAfter(self.CleanUp)
            else:
                wx.CallAfter(self.End, "ScanFail.")
        return
    def ScanDone(self, found, listing, reports):
        self.Unbind(wx.EVT_CLOSE, handler=self.onCloseSetup)
        self.Bind(wx.EVT_CLOSE, self.onClose)
        (self.reports, self.listing) = (reports, listing)
        self.filling = True
        root = self.m_tree.AddRoot("disks")
        for ((device, unit), disk) in sorted(found.items(), key=lambda item: (item[0][0].lower(), item[0][1])):
            item = self.m_tree.AppendItem(root, f"{device}{' ' + disk['version'] if disk['version'] else ''} unit {unit}", data=("disk", (device, unit, False), None))
            for part in disk["partitions"]:
                words = [dostypename(part["dostype"]) if part["dostype"] is not None else "no DosType", size((part["end"] - part["first"]) // 512, 512)]
                self.m_tree.AppendItem(item, f"{part['name']}: {', '.join(words)}" + (f", volume {part['volume']}" if part["volume"] else ""), data=("part", (device, unit, False), part["name"]))
        for (key, report) in reports.items():
            self.Fill(self.m_tree.AppendItem(root, report["label"], data=("disk", key, None)), key, report)
        self.m_tree.ExpandAll()
        self.filling = False
        self.m_report.ChangeValue("\n".join(listing + ["", self.HINT]))
        self.End("Ready.")
        return
    def Fill(self, item, key, report):
        #A disk that has been read lists its RDB's partitions, which are what a backup takes; one with no RDB keeps AmigaOS's.
        if report["parts"]:
            self.m_tree.DeleteChildren(item)
            for (name, label) in report["parts"]:
                self.m_tree.AppendItem(item, label, data=("part", key, name))
        label = self.m_tree.GetItemText(item).split("  (")[0]
        #A Gayle unit that did not answer says so in its own line already.
        count = report["notes"] if report["opened"] or not key[2] else 0
        self.m_tree.SetItemText(item, label + (f"  ({count} warning{'s' if count > 1 else ''})" if count else ""))
        self.m_tree.Expand(item)
        return
    def Disk(self, key):
        (item, cookie) = self.m_tree.GetFirstChild(self.m_tree.GetRootItem())
        while item.IsOk():
            if self.m_tree.GetItemData(item)[1] == key:
                return item
            (item, cookie) = self.m_tree.GetNextChild(self.m_tree.GetRootItem(), cookie)
        return None
    def ShowPicked(self):
        #A partition the disk's read told of shows its own text, and anything else the disk's.
        (kind, key, name) = self.Picked()
        report = self.reports[key]
        self.m_report.ChangeValue("\n".join(name is not None and report["about"].get(name.lower()) or report["lines"]))
        return
    def onPicked(self, event):
        picked = self.Picked()
        if self.filling or self.busy or picked is None:
            return
        if picked[1] in self.reports:
            self.ShowPicked()
            self.Enablement(True)
            return
        self.Begin("Reading", self.ShowWorker, picked, self.m_noprobe.GetValue())
        return
    def ShowWorker(self, picked, noprobe):
        try:
            report = self.Read(picked[1], noprobe)
            for line in report["lines"]:
                print(line)
            wx.CallAfter(self.ShowDone, picked, report)
        except BaseException as error:
            print(f"READ FAILED: {type(error).__name__}: {error}")
            wx.CallAfter(self.End, "ReadFail.")
        return
    def ShowDone(self, picked, report):
        (kind, key, name) = picked
        self.reports[key] = report
        self.filling = True
        item = self.Disk(key)
        self.Fill(item, key, report)
        #The partition picked is picked again among the RDB's, where it has one of that name.
        again = item
        (child, cookie) = self.m_tree.GetFirstChild(item)
        while child.IsOk():
            if name is not None and self.m_tree.GetItemData(child)[2].lower() == name.lower():
                again = child
            (child, cookie) = self.m_tree.GetNextChild(item, cookie)
        self.m_tree.SelectItem(again)
        self.filling = False
        self.ShowPicked()
        self.End("Ready.")
        return
    def Target(self, resumable):
        #The file a backup is to write, or None with the reason shown: a backup never writes over a file, and only a partition's image with its .json beside it is gone on with.
        path = self.m_target.GetPath()
        if not path:
            self.UpdateStatus("File?")
            print("No image file selected.")
            return None
        if os.path.exists(path) and not (resumable and os.path.exists(path + ".json")):
            self.UpdateStatus("Exists.")
            print(f"{path} is there already: a backup is never written over a file.")
            return None
        return path
    def onBackupRdbPressed(self, event):
        (picked, path) = (self.Picked(), self.Target(False))
        if path is not None:
            self.Meter(None)
            self.Begin("RDB", self.RdbWorker, picked[1], path, self.m_noprobe.GetValue())
        return
    def RdbWorker(self, key, path, noprobe):
        (device, unit, gayle) = key
        status = "Error."
        try:
            with Disk(self.session, device=device, unit=unit, gayle=gayle, probe=gayle or not noprobe) as disk:
                print(disk.describe())
                saved = disk.backup(path, command="amigaXfer HDD tool: backup RDB")
                print(f"backup: {saved}, and its sidecar {saved}.json")
                status = "Done."
        except (IOError, ValueError, DebuggerCallError) as error:
            print(f"RDB backup refused: {error}")
        except BaseException as error:
            print(f"RDB BACKUP FAILED: {type(error).__name__}: {error}")
            status = "Failed."
        wx.CallAfter(self.End, status)
        return
    def onBackupPartPressed(self, event):
        (picked, path) = (self.Picked(), self.Target(True))
        if path is not None:
            self.Meter(None)
            self.Begin("Backup", self.PartWorker, picked[1], picked[2], path, self.m_noprobe.GetValue())
            self.m_stop.Enable(True)
        return
    def PartWorker(self, key, name, path, noprobe):
        (device, unit, gayle) = key
        (sidecar, route, status) = (path + ".json", "device", "Error.")
        try:
            while True:
                with Disk(self.session, device=device, unit=unit, gayle=gayle, route=route, probe=gayle or not noprobe, statefile=sidecar) as disk:
                    (name, first, count) = disk.span(name)
                    (blocksize, reach) = (disk.bd.blocksize, disk.reach())
                    end = (first + count) * blocksize
                    #As the CLI's --route scsi, taken unasked where the driver's own commands stop short of the partition's end and HD_SCSICMD does not.
                    if not gayle and not noprobe and route == "device" and reach["device"] < end <= reach["scsi"]:
                        print(f"{name} ends {end:#x} bytes into the disk, past what {device}'s own commands reach: read through HD_SCSICMD instead.")
                        route = "scsi"
                        continue
                    print(disk.describe())
                    export = disk.export(partition=name)
                    try:
                        print(f"reading {name}'s {count} blocks ({size(count, blocksize)}) into {path}" + (f"; DOS's {', '.join(n + ':' for n in export.inhibited)} inhibited until it ends" if export.inhibited else ""))
                        done = 0
                        if os.path.exists(sidecar):
                            with open(sidecar) as f:
                                done = json.load(f).get("counts", {}).get("+", 0) * blocksize
                        (self.began, self.samples) = (time.monotonic(), collections.deque([(time.monotonic(), done)]))
                        told = [done, 0.0]
                        def tell(length):
                            told[0] += length
                            #Five a second at most: every chunk's would only queue up behind the window's own work.
                            if time.monotonic() - told[1] >= 0.2:
                                told[1] = time.monotonic()
                                wx.CallAfter(self.Meter, (told[0], count * blocksize, told[1]))
                        blocks = readimage(disk, Watched(export, tell, lambda: self.stop), path, 0, count, disk.about(f"amigaXfer HDD tool: backup partition {name}"))
                    finally:
                        export.close()
                        if os.path.exists(sidecar):
                            released(sidecar, disk.stuck)
                    counts = blocks.counts()
                    print(f"read: {counts['+']} of {count} blocks" + (f", {counts['-']} bad, left zeros in the image: " + ", ".join(f"{start}" + (f" to {start + length - 1}" if length > 1 else "") for (start, length) in blocks.of("-")) if counts["-"] else "") + f"; {path}, and its sidecar {sidecar}")
                    wx.CallAfter(self.Meter, (counts["+"] * blocksize, count * blocksize, time.monotonic()))
                    status = "BadBlock." if counts["-"] else "Done."
                break
        except Stopped:
            print(f"stopped: {sidecar} holds where it stopped, and the same backup again goes on from there")
            status = "Stopped."
        except (IOError, ValueError, DebuggerCallError) as error:
            print(f"partition backup refused: {error}")
        except BaseException as error:
            print(f"PARTITION BACKUP FAILED: {type(error).__name__}: {error}")
            status = "Failed."
        wx.CallAfter(self.End, status)
        return
    def Meter(self, told):
        #The bar, the rate over the last ten seconds, what is left at that rate and the time so far; None clears them.
        if told is None:
            self.m_progress.SetValue(0)
            for field in (self.m_rate, self.m_left, self.m_time):
                field.ChangeValue(wx.EmptyString)
            return
        (done, total, now) = told
        self.samples.append((now, done))
        while len(self.samples) > 2 and now - self.samples[0][0] > 10.0:
            self.samples.popleft()
        ((then, was), elapsed) = (self.samples[0], now - self.began)
        rate = (done - was) / (now - then) if now > then else 0.0
        self.m_progress.SetValue(min(1000, done * 1000 // total) if total else 1000)
        self.m_rate.ChangeValue(f"{rate / 1024:.1f} KiB/s")
        self.m_left.ChangeValue(clock((total - done) / rate) if rate > 0 else "0:00:00" if done >= total else "")
        self.m_time.ChangeValue(clock(elapsed))
        return
    def CleanUp(self):
        self.Enablement(False)
        wx.CallAfter(self.endcallback)
        return
