#!/usr/bin/env python3
#Fails the build when the two copies of a stub layout disagree, or when either has drifted from the stub the assembler actually emitted.
#The asm side cannot check itself: vasm evaluates ifne while parsing, before addresses settle, so an assertion on stubend-stub fires on every field whenever code precedes the template. Measured 2026-08-23. The artifact is the better witness anyway, being what the Amiga runs.
#A stale size is not cosmetic: unsetnmi.S, removenmi() and unhooktraps() all hand one to FreeMem.
import argparse, re, struct, sys
#Each asm name and the host name holding the same value, or None where the host has no counterpart.
PAIRS = {"NMI_MAGIC": "NMIMAGIC", "NMI_STUBSIZE": "NMISTUBSIZE", "NMI_OFF_COUNTOP": "NMI_COUNTOP",
         "NMI_OFF_ENTRY": "NMI_ENTRYOP", "NMI_OFF_MAGIC": "NMI_MAGIC", "NMI_OFF_ORIG": "NMI_ORIG",
         "NMI_OFF_COUNT": "NMI_COUNT", "NMI_OFF_STACK": "NMI_STACK", "NMI_OFF_STACKSIZE": "NMI_STACKSIZE",
         "CALLSTACKSIZE": "CALLSTACKSIZE", "TRAP_MAGIC": "TRAPMAGIC", "TRAP_STUBSIZE": "TRAPSTUBSIZE",
         "TRAP_OFF_CAUSE": None, "TRAP_OFF_ENTRY": None, "TRAP_OFF_MAGIC": "TRAP_MAGIC",
         "TRAP_OFF_ORIG": "TRAP_ORIG", "KICKMASK": "KICKMASK"}
def readinclude(path):
    values = {}
    for line in open(path):
        if (m := re.match(r"^([A-Za-z_][A-Za-z0-9_]*) +equ +(\$[0-9A-Fa-f]+|\d+)", line)):
            text = m.group(2)
            values[m.group(1)] = int(text[1:], 16) if text.startswith("$") else int(text)
    return values
def readmodule(path):
    #Executed from source rather than imported: an import consults __pycache__, which is keyed on mtime and size, so two edits of the same length within one second are served the stale bytecode. That bit while testing this very script, and it would quietly hide a real drift.
    namespace = {}
    exec(compile(open(path).read(), path, "exec"), namespace)
    return namespace
parser = argparse.ArgumentParser(description="Check the asm and host copies of the stub layouts against each other and against the assembled stub.")
parser.add_argument("--include", required=True, help="asm/stublayout.i")
parser.add_argument("--module", required=True, help="the stublayout.py mirroring it")
parser.add_argument("--artifact", required=True, help="an assembled binary carrying the NMI template, e.g. bootblock_optdebug.dd")
args = parser.parse_args()
asm = readinclude(args.include)
host = readmodule(args.module)
failures = []
if (missing := sorted(set(PAIRS) - set(asm))):
    failures.append(f"{args.include} defines none of: {', '.join(missing)}")
for (asmname, hostname) in sorted(PAIRS.items()):
    if hostname is None or asmname not in asm:
        continue
    if hostname not in host:
        failures.append(f"{args.module} has no {hostname}, the counterpart of {asmname}")
    elif host[hostname] != asm[asmname]:
        failures.append(f"{asmname} is {asm[asmname]:#x} but {hostname} is {host[hostname]:#x}")
#The template is patched at install, so only the fixed bytes are comparable: the two operands and the data tail are not.
(size, magicoff, template) = (host["NMISTUBSIZE"], host["NMI_MAGIC"], host["NMITEMPLATE"])
patched = set(range(host["NMI_COUNTOP"], host["NMI_COUNTOP"] + 4)) | set(range(host["NMI_ENTRYOP"], host["NMI_ENTRYOP"] + 4)) | set(range(host["NMI_ORIG"], size))
blob = open(args.artifact, "rb").read()
#Anchored on the magic rather than on the opcodes, so a perturbed opcode is reported as a mismatch instead of as a template nobody can find.
#The magic occurs more than once: bootblock_optdebug also compares against it to recognise a stub already installed. Take the closest candidate and report how it differs.
def differing(start):
    stub = blob[start:start + size]
    return [n for n in range(size) if n not in patched and stub[n] != template[n]]
found = [i for i in range(len(blob) - size + 1) if blob[i + magicoff:i + magicoff + 4] == struct.pack(">I", host["NMIMAGIC"])]
if not found:
    failures.append(f"no NMI stub in {args.artifact}: its magic appears nowhere at offset {magicoff} of a {size} byte window")
elif (offsets := differing(min(found, key=lambda i: len(differing(i))))):
    failures.append(f"NMITEMPLATE differs from the stub assembled into {args.artifact} at offsets {offsets}")
if failures:
    print("checkstublayout: " + "\ncheckstublayout: ".join(failures), file=sys.stderr)
    raise SystemExit(1)
print(f"checkstublayout: {len(PAIRS)} layout values agree, and the template matches the stub in {args.artifact}")
