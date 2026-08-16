#!/usr/bin/env python3
#Fails the build when a source assembles differently with and without vasm's -pic, which means the ordinary build contains a reference vasm could have made PC-relative and did not.
#That matters because -Fbin output is copied to whatever address AllocMem or the strap handed us and executed there with no relocation, so an absolute reference to one of the file's own labels points at a fixed low address instead: floppyxfer's `jsr trackclear` became jsr ($1d0).W and jumped into the exception vector table.
#vasm has no option that merely refuses non-PIC code. -pic silently rewrites what it can and only errors on what has no PC-relative form at all, so comparing the two builds is what turns a silent rewrite into a failure.
import argparse, os, shutil, subprocess, sys, tempfile
def assemble(assembler, flags, source, output, listing=None):
    command = [assembler] + flags + [source, "-o", output]
    if listing:
        command += ["-L", listing]
    done = subprocess.run(command, capture_output=True, text=True)
    return (done.returncode, done.stdout + done.stderr)
def sourceline(listing, offset):
    #Listing rows are "SS:AAAAAAAA HEXBYTES \t NNN: text"; find the last row whose address is at or before the offset.
    best = None
    for row in open(listing, errors="replace"):
        if ":" not in row[:12] or "\t" not in row:
            continue
        (address, text) = row.split("\t", 1)
        try:
            start = int(address.split(":")[1].split()[0], 16)
        except (IndexError, ValueError):
            continue
        if start <= offset and ":" in text:
            best = (start, text.rstrip())
    return best
parser = argparse.ArgumentParser(description="Assemble each source with and without -pic and fail if the output differs, which means the ordinary build is not position independent.")
parser.add_argument("--as", dest="assembler", default="vasmm68k_mot")
parser.add_argument("--flags", default="-Fbin -phxass", help="the same flags the real build uses")
parser.add_argument("sources", nargs="+")
args = parser.parse_args()
flags = args.flags.split()
failures = []
work = tempfile.mkdtemp(prefix="checkpic")
try:
    for source in args.sources:
        name = os.path.basename(source)
        plain = os.path.join(work, name + ".plain")
        pic = os.path.join(work, name + ".pic")
        listing = os.path.join(work, name + ".lst")
        (code, output) = assemble(args.assembler, flags, source, plain, listing)
        if code:
            failures.append(f"{source}: does not assemble\n{output.strip()}")
            continue
        (code, output) = assemble(args.assembler, flags + ["-pic"], source, pic)
        if code:
            #-pic refusing outright is the strongest signal there is: the construct has no position independent form.
            failures.append(f"{source}: rejected by -pic, so it cannot be made position independent\n{output.strip()}")
            continue
        before = open(plain, "rb").read()
        after = open(pic, "rb").read()
        if before == after:
            continue
        offset = next((i for i in range(min(len(before), len(after))) if before[i] != after[i]), min(len(before), len(after)))
        where = sourceline(listing, offset)
        detail = f"    {where[1]}" if where else "    (no listing row covers that offset)"
        failures.append(f"{source}: not position independent, first difference at {offset:#x}\n"
                        f"    plain {before[offset:offset + 4].hex()}   -pic {after[offset:offset + 4].hex()}\n{detail}")
finally:
    shutil.rmtree(work, ignore_errors=True)
for failure in failures:
    print(f"NOT PIC: {failure}", file=sys.stderr)
print(f"checkpic: {len(args.sources) - len(failures)} of {len(args.sources)} sources are position independent")
sys.exit(1 if failures else 0)
