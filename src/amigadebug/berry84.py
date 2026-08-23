import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
class Berry84Error(Exception):
    pass
class Berry84:
    #REST client for the 84berry rig (~/projects/84berry): an ATtiny84A on the A500's side expansion connector asserting RESET/NMI/BERR/HALT/INT6 and sensing RESET/HALT/BERR/INT6/FC2.
    #The service also speaks MCP over the same implementation, but that surface is for agents; this is the one Python can use, and it needs nothing outside the standard library.
    def __init__(self, url=None, timeout=10.0):
        if url is None:
            url = os.environ.get("BERRY84_URL")
        if url is None:
            raise Berry84Error("no rig URL: pass url= or set BERRY84_URL, e.g. http://localhost:8084/api/")
        self.url = url.rstrip("/")
        self.timeout = timeout
        return
    def _request(self, method, path, body=None):
        data = json.dumps(body).encode("ascii") if body is not None else None
        request = urllib.request.Request(f"{self.url}/{path}", data=data, method=method)
        if data is not None:
            request.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            #The status code alone loses the MCU's own reason, and 422 covers everything from an already-asserted line to an out-of-range width.
            detail = error.read().decode("ascii", "replace").strip()
            raise Berry84Error(f"{method} {path}: HTTP {error.code}: {detail}") from None
        except OSError as error:
            raise Berry84Error(f"{method} {path}: {error}") from None
    def version(self):
        return self._request("GET", "version")
    def status(self):
        return self._request("GET", "status")
    def events(self, since=None, limit=None):
        query = {name: value for (name, value) in (("since", since), ("limit", limit)) if value is not None}
        path = "events?" + urllib.parse.urlencode(query) if query else "events"
        return self._request("GET", path)
    def pulse(self, line, us=None):
        #Keep reset pulses at or below 2000000: measured 2026-08-18, 2034 ms can already switch A500Flash1M between modes, and 2035-2044 switches it while halting the CPU.
        return self._request("POST", f"pulse/{line}", {} if us is None else {"us": us})
    def hold(self, line):
        #A HALT hold freezes the debugger too, since ROM-Wack runs on the same CPU, so never hold one across serial I/O.
        return self._request("POST", f"assert/{line}")
    def release(self, line):
        return self._request("POST", f"release/{line}")
    def linestate(self, line):
        return self.status()["lines"][line]
    def fc2(self):
        #None rather than a number for a discarded window, which is any window overlapping a HALT assertion, since the bus tri-states there and FC2 reads the pullup instead of real activity.
        sampling = self.status()["fc2"]
        return sampling["duty_pct"] if sampling["valid"] else None
    def powered(self):
        #Nothing but the CPU, this rig and a low-value pullup sits on BERR, so with the Amiga off a breadboard pulldown wins and the line reads low. Depends on that pulldown being fitted, which nothing in the API verifies.
        berr = self.status()["lines"]["berr"]
        if berr["driven"]:
            return None
        return not berr["read_low"]
    def retryuntil(self, line, check, tries=100, us=None, settle=1.5, poll=0.05):
        #A hardware BERR only faults a bus cycle in flight, and an idle Amiga parked in exec's STOP issues none at all, so a single attempt lands well under 1% of the time. Retrying is what makes it usable; returns the attempt that worked, or None.
        #Polled across the window rather than checked once at the end of it, because firing again while the debugger is still announcing an entry it already took faults the debugger's own code and desyncs the link. ROM-Wack's banner and register dump alone are ~200 bytes, a fifth of a second at 9600 baud, before any of its own processing.
        for attempt in range(1, tries + 1):
            self.pulse(line, us)
            deadline = time.monotonic() + settle
            while time.monotonic() < deadline:
                time.sleep(poll)
                if check():
                    return attempt
        return None
