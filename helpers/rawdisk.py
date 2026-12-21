#Offline analyser for raw track captures: parses TD_RAWREAD buffers saved to files, with no Amiga present.
#The pipeline itself lives in amigadebug.floppyutils, where the live "amigadebug floppy rescue" path uses it too; this is the entry point for studying captures after the fact, and for checking that a change to the pipeline decodes old captures exactly as before.
#Passing several reads of the same track threads the confirmation state across them exactly as recovertrack() does across attempts, so sectors reach CONFIRMED only on two matching checksum-valid reads.
import argparse
import os
import re
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
from amigadebug.floppyutils import SECTORSPERTRACK, classifysector, parsetrackbuffer, validatedata, validateheader
def trackfromname(path):
    #The dump scripts name captures trackNNN_readM.bin, so the track number does not have to be typed for those.
    found = re.search(r"track(\d+)", os.path.basename(path))
    return int(found.group(1)) if found else None
def main():
    parser = argparse.ArgumentParser(description="Decode raw MFM track captures offline and report what each sector looks like.")
    parser.add_argument("captures", nargs="+", help="Raw TD_RAWREAD buffers, several reads of the SAME track to let sectors confirm.")
    parser.add_argument("--track", type=int, help="Track the captures came from. Inferred from a trackNNN filename when not given.")
    parser.add_argument("--debug", action="store_true", help="Trace every candidate sector as it is merged.")
    args = parser.parse_args()
    track = args.track if args.track is not None else trackfromname(args.captures[0])
    if track is None:
        raise SystemExit("cannot tell which track these came from: pass --track")
    (results, good, pending, anomalies) = ({}, set(), {}, [])
    for path in args.captures:
        with open(path, "rb") as fh:
            buffer = fh.read()
        #Less its last word, as floppy rescue takes a capture: Paula does not always store a read's last word.
        (results, good, pending, anomalies) = parsetrackbuffer(buffer[:-2], track, results, good, pending, anomalies, debug=args.debug)
        print(f"{path}: {len(buffer)} bytes, {len(good)}/{SECTORSPERTRACK} confirmed so far")
    print(f"track {track}, {len(args.captures)} capture(s):")
    for number in range(SECTORSPERTRACK):
        if number not in results:
            print(f"  sector {number:2d}: MISSING")
            continue
        sector = results[number]
        state = "CONFIRMED" if number in good else ("unconfirmed" if number in pending else "fallback")
        issues = classifysector(sector, track)
        print(f"  sector {number:2d}: {state:12s} sg={sector['sectorsremaining']:2d} header={'ok' if validateheader(sector) else 'BAD'} data={'ok' if validatedata(sector) else 'BAD'}" + (f" -- {'; '.join(issues)}" if issues else ""))
    for anomaly in anomalies:
        print(f"  {anomaly}")
    #Only confirmed sectors are trustworthy: a single checksum-valid read can still be wrong, which is what the two-matching-reads policy exists to catch.
    print(f"{len(good)}/{SECTORSPERTRACK} sectors confirmed, {len(anomalies)} anomaly(ies)")
    return 0 if len(good) == SECTORSPERTRACK else 1
if __name__ == "__main__":
    sys.exit(main())
