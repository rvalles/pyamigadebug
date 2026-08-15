import threading
import serial
from .romwack import RomWack
from .sad import SAD
from .execlibrary import ExecLibrary
from .snippets import AmigaSnippets
#(PAL serper, PAL baud, NTSC serper, NTSC baud), fastest last.
#Up to 115200 the baud is the nominal PC-side rate, not clock/(serper+1): a PC can only produce the standard rates, and the Amiga sitting a few percent off is within tolerance. Past that both ends take the exact truncated quotient.
SERPERTABLE = [
    (372, 9600, 372, 9600),
    (183, 19200, 185, 19200),
    (91, 38400, 92, 38400),
    (60, 57600, 61, 57600),
    (29, 115200, 30, 115200),
    (13, 253349, 13, 255681),
    (6, 506699, 6, 511363),
    (5, 591149, 5, 596590),
    (4, 709379, 4, 715909),
    (3, 886723, 3, 894886),
    (2, 1182298, 2, 1193181),
    (1, 1773447, 1, 1789772),
    (0, 3546895, 0, 3579545),
]
SERPERS = [row[0] for row in SERPERTABLE]
#RomWack answers a ping straight away; SAD only re-sends its banner every few seconds, so a short abort lands between two of them.
SYNCTIMEOUTS = {"romwack": 6.0, "sad": 30.0}
def serperrate(serper, pal):
    #Serper and baud travel together because both ends must agree, and two independent options could disagree.
    for (palserper, palbaud, ntscserper, ntscbaud) in SERPERTABLE:
        if palserper == serper:
            return (palserper, palbaud) if pal else (ntscserper, ntscbaud)
    raise ValueError(f"no rate for serper {serper}; known: {', '.join(str(s) for s in SERPERS)}")
class Session(object):
    #Everything a script needs before it can do anything: the serial port, a synced debugger, exec.library, and the snippet transport.
    #Registers are saved because library calls clobber the caller-saved ones, and the machine cannot be resumed until they are put back (task #43).
    SAVEDREGS = ["a2", "a3", "a4", "a5", "a6", "d2", "d3", "d4", "d5", "d6", "d7"]
    def __init__(self, port="/dev/ttyUSB0", debugger="romwack", debug=False, synctimeout=None, execlib=True, snippets=True, serper=29, readserper=None, writeserper=None, verifyupload=True, paranoid=False):
        self.debuggername = debugger
        self.debug = debug
        self.serper = serper
        self.readserper = serper if readserper is None else readserper
        self.writeserper = serper if writeserper is None else writeserper
        self.verifyupload = verifyupload
        self.paranoid = paranoid
        self.wantexeclib = execlib or snippets
        self.wantsnippets = snippets
        self.savedregs = None
        self.execlib = None
        self.snip = None
        self.serial = serial.Serial(port, 9600, timeout=None, exclusive=True)
        self.amiga = self._sync(synctimeout)
        if self.wantexeclib:
            self.execlib = ExecLibrary(self.amiga)
        if self.wantsnippets:
            self._startsnippets()
        return
    def _sync(self, synctimeout):
        if synctimeout is None:
            synctimeout = SYNCTIMEOUTS[self.debuggername]
        abort = threading.Event()
        timer = threading.Timer(synctimeout, abort.set)
        timer.start()
        try:
            cls = SAD if self.debuggername == "sad" else RomWack
            return cls(serial=self.serial, Debug=self.debug, syncabort=abort)
        finally:
            timer.cancel()
    def _startsnippets(self):
        #romwack/sad are unreliable at wire speed with interrupts on, on a 7MHz 000/010.
        self.execlib.sessiondisable()
        self.savedregs = self.amiga.getregs(self.SAVEDREGS)
        if self.amiga.debugger == "SAD":
            self.execlib.enterdebugloop()
        pal = self.execlib.is_pal()
        (serper, baudrate) = serperrate(self.serper, pal)
        (readserper, readbaudrate) = serperrate(self.readserper, pal)
        (writeserper, writebaudrate) = serperrate(self.writeserper, pal)
        self.snip = AmigaSnippets(
            debugger=self.amiga,
            serial=self.serial,
            execlib=self.execlib,
            allocmem=self.execlib.AllocMem,
            verifyupload=self.verifyupload,
            verifyuse=self.paranoid,
            debug=self.debug,
            serper=serper,
            baudrate=baudrate,
            readmemserper=readserper,
            readmembaudrate=readbaudrate,
            writememserper=writeserper,
            writemembaudrate=writebaudrate)
        return
    def close(self, resume=False, free=None):
        #Freeing is worth the time only when the machine keeps running afterwards; a session that leaves it halted can reuse the snippets next time.
        if free is None:
            free = resume
        if self.snip:
            if free:
                self.snip.freeall()
            if self.savedregs:
                self.amiga.setregs(self.savedregs)
            self.execlib.sessionenable()
            if self.amiga.debugger == "SAD":
                #Restores the entry context wholesale, so it must come after the partial register restore above rather than before it.
                self.execlib.exitdebugloop()
        #After the last call, since a call is what needs it, and before any resume, since the debugger stops answering once the machine runs.
        self.amiga.releasecallstack()
        if resume:
            self.amiga.resume()
        self.serial.close()
        return
    def __enter__(self):
        return self
    def __exit__(self, exctype, excvalue, exctraceback):
        #A session that failed mid-way must still release the Disable, but resuming a machine whose state we no longer trust is worse than leaving it halted.
        self.close(resume=False, free=False)
        return False
