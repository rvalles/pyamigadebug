import argparse
import atexit
import contextlib
import gzip
import os
import shlex
import struct
import sys
import threading
import wx
import zlib
from importlib import resources
from ..arossad import NoFrame
from ..callproxy import ProxyMismatch
from ..cli import softkick as verbs
from ..hunkfile import HUNK_HEADER
from ..kickfile import findtable, readtable
from ..kickimage import imageversion, storedsum, validate
from ..romutils import RomUtils, readrom
from ..session import Session
from ..softkick import MEMTYPES, Refused
from .dosframe import picklocal
from .setupdialog import closeleft
class Told(object):
    #A stream that passes what a verb prints on to where it was going, and tells it to the tool as well.
    def __init__(self, under, tell):
        (self.under, self.tell) = (under, tell)
    def write(self, text):
        self.under.write(text)
        self.tell(text)
        return len(text)
    def flush(self):
        self.under.flush()
        return
def owntables():
    #The directory of relocation tables the package carries, or None where it carries none.
    where = resources.files(__package__.rpartition(".")[0]) / "asm" / "kicktables"
    return str(where) if where.is_dir() else None
class SoftkickFrame(wx.Frame):
    METHODS = [u"Automatic", u"MMU-mapped", u"Relocated", u"MapROM"]
    (AUTOMATIC, MAPPED, RELOCATED, MAPROM) = range(4)
    HINT = "Pick a kickstart image for what it is and where its relocation table comes from; with DryRun ticked, Kick and Load modules then ask the Amiga and change nothing.\n\nAutomatic maps the image over the ROM where a 68030's MMU translates and relocates it anywhere else, which takes a table for exactly that image: an SKick .RTB or an MKick .kick, named in Table or found in Tables. MMU-mapped kicks only where the image is mapped, and Relocated leaves the MMU alone. MapROM writes the image into the ROM window of a Blizzard board with MapROM on.\n\nA module is an Amiga executable or a flat position-independent binary that holds a Resident.\n\nThe CLI's softkick verbs do more: patch sets, exec 45.20 under a 3.1 image (--exec), an extended ROM in a file of its own (--ext), an image saved for flash and kicked in place (--save, --inplace), a write-protected relocation (--relocate), the escape and retry settings, a module's priority, type and memory, and prepare, unkick, restoremem and status.\n"
    def __init__(self):
        (self.endcallback, self.session, self.link, self.adopt, self.hostset, self.woke) = (None, None, None, None, False, False)
        (self.busy, self.wantclose, self.gone, self.hush, self.moduledir) = (False, False, False, False, "")
        super().__init__(None, id=wx.ID_ANY, title=u"amigaXfer Softkick Tool", pos=wx.DefaultPosition, size=wx.Size(940, 680), style=wx.DEFAULT_FRAME_STYLE | wx.TAB_TRAVERSAL)
        self.SetSizeHints(wx.DefaultSize, wx.DefaultSize)
        self.SetBackgroundColour(wx.SystemSettings.GetColour(wx.SYS_COLOUR_3DLIGHT))
        font = wx.Font(wx.NORMAL_FONT.GetPointSize(), wx.FONTFAMILY_TELETYPE, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL, False, wx.EmptyString)
        sizer = wx.BoxSizer(wx.VERTICAL)
        def label(row, text):
            message = wx.StaticText(self, wx.ID_ANY, text, wx.DefaultPosition, wx.DefaultSize, 0)
            message.Wrap(-1)
            row.Add(message, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
            return
        def picker(row, tip):
            #The pair in a sizer of its own, so that a row shares its width between pairs as it does between wx's pickers.
            pair = wx.BoxSizer(wx.HORIZONTAL)
            field = wx.TextCtrl(self, wx.ID_ANY, wx.EmptyString, wx.DefaultPosition, wx.DefaultSize, 0)
            button = wx.Button(self, wx.ID_ANY, u"Browse", wx.DefaultPosition, wx.DefaultSize, 0)
            field.SetToolTip(tip)
            button.SetToolTip(tip)
            pair.Add(field, 1, wx.RIGHT | wx.ALIGN_CENTER_VERTICAL, 5)
            pair.Add(button, 0, wx.ALIGN_CENTER_VERTICAL, 0)
            row.Add(pair, 1, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
            return (field, button)
        row = wx.BoxSizer(wx.HORIZONTAL)
        label(row, u"ROM image")
        (self.m_rom, self.m_rombrowse) = picker(row, u"256K, 512K or 1 MB as emulators take it, in any byte order, or a hunk ROM such as AROS's aros.rom.gz")
        sizer.Add(row, 0, wx.EXPAND, 5)
        row = wx.BoxSizer(wx.HORIZONTAL)
        label(row, u"Method")
        self.m_method = wx.Choice(self, wx.ID_ANY, wx.DefaultPosition, wx.DefaultSize, self.METHODS, 0)
        self.m_method.SetSelection(self.AUTOMATIC)
        self.m_method.SetToolTip(u"Automatic: mapped by a 68030's MMU where it translates, relocated anywhere else")
        row.Add(self.m_method, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        label(row, u"Memory")
        self.m_memory = wx.Choice(self, wx.ID_ANY, wx.DefaultPosition, wx.DefaultSize, [u"Automatic"] + list(MEMTYPES), 0)
        self.m_memory.SetSelection(0)
        self.m_memory.SetToolTip(u"The kind of memory the image goes in. Automatic prefers " + u" > ".join(MEMTYPES))
        row.Add(self.m_memory, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        sizer.Add(row, 0, wx.EXPAND, 5)
        row = wx.BoxSizer(wx.HORIZONTAL)
        label(row, u"Table")
        (self.m_table, self.m_tablebrowse) = picker(row, u"A relocation table for exactly this image: an SKick .RTB or an MKick .kick, told apart by what the file holds")
        label(row, u"Tables")
        self.m_tables = wx.DirPickerCtrl(self, wx.ID_ANY, wx.EmptyString, u"Select a directory of relocation tables", wx.DefaultPosition, wx.DefaultSize, wx.DIRP_DIR_MUST_EXIST | wx.DIRP_USE_TEXTCTRL)
        self.m_tables.SetToolTip(u"A directory of relocation tables, where the one whose checksum is the image's is taken")
        row.Add(self.m_tables, 1, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        sizer.Add(row, 0, wx.EXPAND, 5)
        row = wx.BoxSizer(wx.HORIZONTAL)
        label(row, u"Module")
        (self.m_module, self.m_modulebrowse) = picker(row, u"A resident module to run on every boot from the next reset on")
        self.m_add = wx.Button(self, wx.ID_ANY, u"Add", wx.DefaultPosition, wx.DefaultSize, 0)
        row.Add(self.m_add, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_remove = wx.Button(self, wx.ID_ANY, u"Remove", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_remove.SetToolTip(u"Takes the picked module off the list, or the last one")
        row.Add(self.m_remove, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        sizer.Add(row, 0, wx.EXPAND, 5)
        self.m_modules = wx.ListBox(self, wx.ID_ANY, wx.DefaultPosition, wx.Size(-1, 70), [], wx.LB_SINGLE)
        self.m_modules.SetToolTip(u"The modules to load, in the order they are registered")
        sizer.Add(self.m_modules, 0, wx.ALL | wx.EXPAND, 5)
        self.m_report = wx.TextCtrl(self, wx.ID_ANY, wx.EmptyString, wx.DefaultPosition, wx.DefaultSize, wx.TE_MULTILINE | wx.TE_READONLY)
        self.m_report.SetFont(font)
        sizer.Add(self.m_report, 1, wx.ALL | wx.EXPAND, 5)
        row = wx.BoxSizer(wx.HORIZONTAL)
        self.m_status = wx.TextCtrl(self, wx.ID_ANY, u"Init", wx.DefaultPosition, wx.DefaultSize, wx.TE_READONLY)
        self.m_status.SetFont(font)
        self.m_status.SetInitialSize(self.m_status.GetSizeFromTextSize(self.m_status.GetTextExtent("A" * 9)))
        row.Add(self.m_status, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_dryrun = wx.CheckBox(self, wx.ID_ANY, u"DryRun", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_dryrun.SetToolTip(u"Goes through every check and computation on the Amiga and stops short of anything the next reset reads")
        row.Add(self.m_dryrun, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_reset = wx.CheckBox(self, wx.ID_ANY, u"Reset", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_reset.SetValue(True)
        self.m_reset.SetToolTip(u"Resets the Amiga once the work is done, which ends amigaXfer's connection; unticked, the Amiga stays in its debugger and the next reset boots what was armed")
        row.Add(self.m_reset, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        row.Add((0, 0), 1, wx.EXPAND, 5)
        self.m_kick = wx.Button(self, wx.ID_ANY, u"Kick", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_kick.SetToolTip(u"Puts the image in place for the next reset to boot, then loads the modules listed")
        row.Add(self.m_kick, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_load = wx.Button(self, wx.ID_ANY, u"Load modules", wx.DefaultPosition, wx.DefaultSize, 0)
        self.m_load.SetToolTip(u"Registers the modules listed with the kickstart running now, or with a kick that is armed")
        row.Add(self.m_load, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        self.m_exit = wx.Button(self, wx.ID_ANY, u"Exit", wx.DefaultPosition, wx.DefaultSize, 0)
        row.Add(self.m_exit, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 5)
        sizer.Add(row, 0, wx.EXPAND, 5)
        self.SetSizer(sizer)
        self.Layout()
        self.Centre(wx.BOTH)
        self.m_rom.Bind(wx.EVT_TEXT, self.onImageChanged)
        self.m_table.Bind(wx.EVT_TEXT, self.onImageChanged)
        self.m_tables.Bind(wx.EVT_DIRPICKER_CHANGED, self.onImageChanged)
        self.m_rombrowse.Bind(wx.EVT_BUTTON, self.onRomBrowsePressed)
        self.m_tablebrowse.Bind(wx.EVT_BUTTON, self.onTableBrowsePressed)
        self.m_modulebrowse.Bind(wx.EVT_BUTTON, self.onModuleBrowsePressed)
        self.m_method.Bind(wx.EVT_CHOICE, self.onMethodChosen)
        self.m_add.Bind(wx.EVT_BUTTON, self.onAddPressed)
        self.m_remove.Bind(wx.EVT_BUTTON, self.onRemovePressed)
        self.m_kick.Bind(wx.EVT_BUTTON, self.onKickPressed)
        self.m_load.Bind(wx.EVT_BUTTON, self.onLoadPressed)
        self.m_exit.Bind(wx.EVT_BUTTON, self.onExitPressed)
        return
    def UpdateStatus(self, status):
        self.m_status.ChangeValue(status)
        return
    def Enablement(self, enable):
        #Once the Amiga has been reset the connection is gone with it, and only the way out is left.
        here = enable and not self.gone
        maprom = self.m_method.GetSelection() == self.MAPROM
        for control in (self.m_rom, self.m_rombrowse, self.m_method, self.m_module, self.m_modulebrowse, self.m_add, self.m_remove, self.m_modules, self.m_dryrun, self.m_kick, self.m_load):
            control.Enable(here)
        #MapROM takes the image as it is, into the board's own RAM, and its reset is part of it.
        for control in (self.m_memory, self.m_table, self.m_tablebrowse, self.m_tables, self.m_reset):
            control.Enable(here and not maprom)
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
        #A verb under way runs to its end, and the window goes then.
        if not self.busy:
            self.UpdateStatus("CleanUp")
            self.CleanUp()
        return
    def onMethodChosen(self, event):
        self.Enablement(True)
        return
    def onImageChanged(self, event):
        #A path being typed names no file until it is whole.
        if os.path.isfile(self.m_rom.GetValue()):
            self.m_report.ChangeValue("\n".join(self.Look()[0]) + "\n")
        return
    def onRomBrowsePressed(self, event):
        self.Browse(self.m_rom, u"Select a kickstart image")
        return
    def onTableBrowsePressed(self, event):
        self.Browse(self.m_table, u"Select a relocation table")
        return
    def onModuleBrowsePressed(self, event):
        self.Browse(self.m_module, u"Select a resident module", self.moduledir)
        return
    def Browse(self, field, message, otherwise=""):
        #otherwise is where the dialog opens for an empty field.
        path = picklocal(self, message, field.GetValue() or otherwise)
        if path is not None:
            #SetValue tells the field's listeners, as typing does, so the report follows a picked image or table.
            field.SetValue(path)
        return
    def onAddPressed(self, event):
        path = self.m_module.GetValue()
        if not os.path.isfile(path):
            print("No module file selected.")
            self.UpdateStatus("Module?")
            return
        if path not in self.m_modules.GetItems():
            self.m_modules.Append(path)
        #Add empties the field, so the next Browse opens where this module lies and not where the program runs.
        self.moduledir = os.path.dirname(path)
        self.m_module.ChangeValue(wx.EmptyString)
        self.UpdateStatus("Ready.")
        return
    def onRemovePressed(self, event):
        count = self.m_modules.GetCount()
        if count:
            picked = self.m_modules.GetSelection()
            self.m_modules.Delete(picked if picked != wx.NOT_FOUND else count - 1)
        return
    def Found(self, checksum):
        #Where the table for the ROM with this stored checksum comes from, as (path, said) or (None, why not): the Table file, then the Tables directory, $AMIGADEBUG_TABLES and the package's own.
        (table, said) = (self.m_table.GetValue(), [])
        if table:
            try:
                (named, sites, bptrs) = readtable(open(table, "rb").read())
                if named == checksum:
                    return (table, f"{os.path.basename(table)}, the Table file, {len(sites)} sites")
                said.append(f"the Table file is for checksum {named:#010x}")
            except (OSError, ValueError, struct.error) as error:
                said.append(f"the Table file does not read as a table ({error})")
        for (directory, what) in ((self.m_tables.GetPath(), "the Tables directory"), (os.environ.get("AMIGADEBUG_TABLES"), "$AMIGADEBUG_TABLES"), (owntables(), "amigaXfer's own tables")):
            if not directory:
                continue
            try:
                found = findtable(directory, checksum)
            except (OSError, ValueError, EOFError, struct.error) as error:
                said.append(f"{what} could not be looked through ({error})")
                continue
            if found:
                return (os.path.join(directory, found[0]), f"{found[0]}, from {what}, {len(found[1][1])} sites")
            said.append(f"{what} holds none")
        return (None, "; ".join(said) if said else "no Table file, no Tables directory")
    def Look(self):
        #The image file as read on this computer: (lines on what it is and where its tables come from, the table options a kick of it takes, whether it is a hunk ROM). The options are None for a file that is no kickstart image.
        path = self.m_rom.GetValue()
        name = os.path.basename(path)
        try:
            image = open(path, "rb").read()
            if image[:2] == b"\x1f\x8b":
                image = gzip.decompress(image)
            if image[:4] == struct.pack(">I", HUNK_HEADER):
                return ([f"{name}: a hunk ROM, as AROS's aros.rom.gz, which its own relocations place: it takes no table, and neither the MMU's mapping nor MapROM."], [], True)
            (image, found) = readrom(image)
            lines = [f"{name}: {found}"]
            whole = len(image) == 2 * RomUtils.EXTROMSIZE
            halves = [("kickstart", "--table", image[RomUtils.EXTROMSIZE:]), ("extended", "--ext-table", image[:RomUtils.EXTROMSIZE])] if whole else [("kickstart", "--table", image)]
            (options, missing) = ([], [])
            for (kind, option, rom) in halves:
                (base, size, entry) = validate(rom)
                lines.append(f"  the {kind} ROM: {size // 1024}K for {base:#x}" + (f", version {imageversion(rom)}" if kind == "kickstart" else "") + f", checksum {storedsum(rom):#010x}")
                (table, said) = self.Found(storedsum(rom))
                if table:
                    options += [option, table]
                    lines.append(f"    relocation table: {said}")
                else:
                    missing.append(kind)
                    lines.append(f"    relocation table: none ({said})")
        except (OSError, ValueError, EOFError, struct.error, zlib.error) as error:
            return ([f"{name}: not a kickstart image this tool takes: {error}"], None, False)
        if missing:
            lines.append(f"A relocated kick needs a table for the {' and the '.join(missing)} ROM, in Table or in Tables. Mapped by a 68030's MMU, or written by MapROM, it needs none.")
        else:
            lines.append("Every table a relocated kick needs is at hand.")
        return (lines, options, False)
    def Go(self, status, lines, steps, dry, reset, maprom, mapped):
        text = "\n".join(lines)
        if text:
            print(text)
        self.m_report.ChangeValue(text + "\n" if text else wx.EmptyString)
        self.busy = True
        self.Enablement(False)
        self.UpdateStatus(status)
        threading.Thread(target=self.Worker, args=(steps, dry, reset, maprom, mapped)).start()
        return
    def Modules(self):
        return ["loadmodule"] + list(self.m_modules.GetItems())
    def onKickPressed(self, event):
        if not self.m_rom.GetValue():
            print("No ROM image selected.")
            self.UpdateStatus("ROM?")
            return
        (lines, tables, hunks) = self.Look()
        (method, dry, modules) = (self.m_method.GetSelection(), self.m_dryrun.GetValue(), self.m_modules.GetCount() > 0)
        refusal = None
        if tables is None:
            refusal = "Not kicked."
        elif hunks and method in (self.MAPPED, self.MAPROM):
            refusal = f"{self.METHODS[method]} takes an image built for the ROM's own address, and a hunk ROM is placed by its relocations: Automatic kicks it."
        elif method == self.MAPROM and modules:
            refusal = "MapROM resets as soon as the image is written, so it takes no modules with it: empty the list, and after the reset load them with Load modules."
        if refusal:
            print(refusal)
            self.m_report.ChangeValue("\n".join(lines + [refusal]) + "\n")
            self.UpdateStatus("Refused.")
            return
        rom = self.m_rom.GetValue()
        if method == self.MAPROM:
            #--force, as a pressed button means this image written now, even over itself.
            self.Go("DryRun" if dry else "MapROM", lines, [["maprom", rom, "--force"]], dry, False, True, False)
            return
        words = ["kick", rom, "--force"]
        if method == self.RELOCATED:
            words.append("--no-mmu")
        #With no table named the kick can only be a mapped one: it refuses where it would relocate.
        if method != self.MAPPED:
            words += tables
        if self.m_memory.GetSelection():
            words += ["--memtype", MEMTYPES[self.m_memory.GetSelection() - 1]]
        self.Go("DryRun" if dry else "Kicking", lines, [words] + ([self.Modules()] if modules else []), dry, self.m_reset.GetValue(), False, method == self.MAPPED)
        return
    def onLoadPressed(self, event):
        if not self.m_modules.GetCount():
            print("No module listed.")
            self.UpdateStatus("Modules?")
            return
        dry = self.m_dryrun.GetValue()
        self.Go("DryRun" if dry else "Loading", [], [self.Modules()], dry, self.m_reset.GetValue(), False, False)
        return
    def Tell(self, text):
        if not self.hush:
            wx.CallAfter(self.m_report.AppendText, text)
        return
    def Quietly(self, function):
        #What a session of ours prints of its own coming and going is the log's, as the Connect's was, and stays out of the report.
        self.hush = True
        try:
            return function()
        finally:
            self.hush = False
    def Verb(self, words, dry):
        #One softkick verb as the CLI's main() runs it, the connection's facts where main() has its own options. Answers its exit status; a refusal is printed as the CLI prints one and is status 1.
        parser = argparse.ArgumentParser(prog="amigadebug")
        verbs.register(parser.add_subparsers(dest="command", required=True))
        words = words + ["--dry-run"] * dry
        print("amigadebug softkick " + " ".join(shlex.quote(word) for word in words))
        args = parser.parse_args(["softkick"] + words)
        link = self.link
        for (name, value) in (("serial", link["port"]), ("debugger", link["debugger"]), ("debug", link["debug"]), ("sync_timeout", None), ("serper", link["serper"]), ("rate", link["rate"]), ("proxy", True), ("wake", False), ("rejoin", False), ("settime", True), ("verbose", False), ("berry84_url", None)):
            setattr(args, name, value)
        #Each table is named by its option, so the environment's directory is not looked through a second time, and a kick asked to be mapped finds none.
        if words[0] == "kick":
            args.tables = None
        try:
            return args.run(args) or 0
        except (NoFrame, ProxyMismatch, Refused) as error:
            print(error)
        except SystemExit as error:
            if error.code is None or isinstance(error.code, int):
                return error.code or 0
            print(error.code)
        return 1
    def Attach(self):
        #The session the Setup's Connect made, made again: the Amiga is in its debugger, where a verb or our own close left it.
        link = self.link
        session = Session(link["port"], debugger=link["debugger"], debug=link["debug"], paranoid=link["paranoid"], proxy=True, verbose=True, serper=link["serper"], rate=link["rate"])
        #A kill while a verb runs ends the main loop before the app adopts this session, so its close at the exit is registered here.
        atexit.register(closeleft, session)
        #What the Connect's wake found running is left running by a close nobody chose, though this session met it halted.
        session.woke = self.woke
        if self.hostset:
            #A clock that will not be set is no reason to give the connection up.
            try:
                session.hosttime()
            except (Exception, SystemExit) as error:
                print(f"System time could not be set: {error}")
        return session
    def Worker(self, steps, dry, reset, maprom, mapped):
        #outcome is the status left; gone, that the Amiga was reset or its state is not known; session, the one to go on with.
        (outcome, gone, session, risky) = ("Failed.", False, None, False)
        with contextlib.redirect_stdout(Told(sys.stdout, self.Tell)), contextlib.redirect_stderr(Told(sys.stderr, self.Tell)):
            try:
                #Each verb opens the port itself, as from a shell, so ours is given up first: the Amiga stays in its debugger and keeps the snippets.
                self.Quietly(lambda: self.session.close(resume=False, free=False))
                refused = False
                for (n, words) in enumerate(steps):
                    #A MapROM run that fails part way may have reset the machine all the same.
                    risky = maprom and not dry
                    if dry and n:
                        print("The kick's dry run armed nothing, so the modules are judged against what is armed now; a real Kick registers them in its own block.")
                    if self.Verb(words, dry):
                        refused = True
                        break
                risky = False
                if refused:
                    outcome = "Refused."
                    if mapped:
                        print("MMU-mapped was asked for, so no table was named: the MMU line above says why this kick would not be a mapped one.")
                elif dry:
                    outcome = "DryOK."
                elif maprom:
                    (outcome, gone) = ("Reset.", True)
                else:
                    outcome = "Armed." if steps[0][0] == "kick" else "Loaded."
                if not gone:
                    session = self.Quietly(self.Attach)
                    if reset and not refused and not dry:
                        risky = True
                        #The reset softkick's own --reset makes: the filesystems write their buffers out first, and a validating volume holds it back.
                        if verbs._reboot(session) == 0:
                            (outcome, gone, session) = ("Reset.", True, None)
                        else:
                            (risky, outcome) = (False, "NoReset.")
                            session = self.Quietly(self.Attach)
            except BaseException as error:
                print(f"SOFTKICK FAILED: {type(error).__name__}: {error}")
                (outcome, session) = ("Failed.", None)
                if risky:
                    gone = True
                    print("The Amiga may have been reset, or may still be in its debugger: its state is not known.")
                else:
                    #Nothing here resets, so the Amiga is in its debugger unless the link itself is gone.
                    try:
                        session = self.Quietly(self.Attach)
                    except BaseException as again:
                        gone = True
                        print(f"The Amiga could not be attached to again: {type(again).__name__}: {again}")
            if gone:
                print("amigaXfer's connection ended here: Exit closes the program. Connect again once the Amiga is in its debugger.")
        wx.CallAfter(self.Finished, outcome, gone, session)
        return
    def Finished(self, outcome, gone, session):
        if session:
            self.session = session
            self.adopt(session)
        (self.gone, self.busy) = (gone, False)
        self.UpdateStatus(outcome)
        if self.wantclose:
            self.UpdateStatus("CleanUp")
            self.CleanUp()
            return
        self.Enablement(True)
        return
    def SoftkickSetup(self, endcallback, session, link, adopt):
        self.Bind(wx.EVT_CLOSE, self.onCloseSetup)
        (self.endcallback, self.session, self.link, self.adopt, self.hostset, self.woke) = (endcallback, session, link, adopt, session.hostset, session.woke)
        (self.wantclose, self.gone, self.busy) = (False, False, True)
        self.Enablement(False)
        self.m_report.ChangeValue(self.HINT)
        self.UpdateStatus("Setup")
        threading.Thread(target=self.SetupWorker).start()
        return
    def SetupWorker(self):
        try:
            #A floppy session's snippet ends the call proxy, so it comes back here.
            self.session.amiga.start(self.session.snip)
        except BaseException as error:
            print(f"SOFTKICK SETUP FAILED: {type(error).__name__}: {error}")
            wx.CallAfter(self.SetupDone, "SetupFail")
            return
        wx.CallAfter(self.SetupDone, "Ready.")
        return
    def SetupDone(self, status):
        self.Bind(wx.EVT_CLOSE, self.onClose)
        self.busy = False
        self.UpdateStatus(status)
        self.Enablement(True)
        self.onImageChanged(None)
        return
    def CleanUp(self):
        self.Enablement(False)
        wx.CallAfter(self.endcallback, self.gone)
        return
