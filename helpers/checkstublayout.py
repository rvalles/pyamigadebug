#!/usr/bin/env python3
#Fails the build when the two copies of a stub layout disagree, or when either has drifted from the stub the assembler actually emitted.
#The asm side cannot check itself: vasm evaluates ifne while parsing, before addresses settle, so an assertion on stubend-stub fires on every field whenever code precedes the template. Measured 2026-08-23. The artifact is the better witness anyway, being what the Amiga runs.
#A stale size is not cosmetic: unsetnmi.S, removenmi() and unhooktraps() all hand one to FreeMem.
import argparse, re, struct, sys
#Each asm name and the host name holding the same value, or None where the host has no counterpart.
PAIRS = {"NMI_MAGIC": "NMIMAGIC", "NMI_STUBSIZE": "NMISTUBSIZE", "NMI_OFF_COUNTOP": "NMI_COUNTOP",
         "NMI_OFF_ENTRY": "NMI_ENTRYOP", "NMI_OFF_MAGIC": "NMI_MAGIC", "NMI_OFF_ORIG": "NMI_ORIG",
         "NMI_OFF_COUNT": "NMI_COUNT", "NMI_OFF_STACK": "NMI_STACK", "NMI_OFF_STACKSIZE": "NMI_STACKSIZE",
         "NMI_OFF_ARM": "NMI_ARM", "NMI_OFF_RESTORE": "NMI_RESTORE", "NMI_OFF_REALENTRY": "NMI_REALENTRY", "NMI_OFF_HELD": "NMI_HELD", "NMI_OFF_SNAP": "NMI_SNAP", "NMI_ARMSIZE": "NMIARMSIZE",
         "VBRBACK_OFF_ORIG": "VBRBACK_ORIG", "VBRBACK_OFF_HELD": "VBRBACK_HELD", "VBRBACK_SIZE": "VBRBACKSIZE",
         "CALLSTACKSIZE": "CALLSTACKSIZE", "TRAP_MAGIC": "TRAPMAGIC", "TRAP_STUBSIZE": "TRAPSTUBSIZE",
         "TRAP_OFF_CAUSE": None, "TRAP_OFF_ENTRY": None, "TRAP_OFF_MAGIC": "TRAP_MAGIC",
         "TRAP_OFF_ORIG": "TRAP_ORIG", "KICKMASK": "KICKMASK",
         "RBF_MAGIC": "RBFMAGIC", "RBF_OFF_MAGIC": "RBF_MAGIC", "RBF_OFF_TASK": "RBF_TASK",
         "RBF_OFF_MASK": "RBF_MASK", "RBF_OFF_ORIG": "RBF_ORIG", "RBF_OFF_BLOCK": "RBF_BLOCK",
         "RBF_OFF_SIZE": "RBF_SIZE", "RBF_OFF_ENTRY": "RBF_ENTRY", "RBF_OFF_ENTRYDATA": "RBF_ENTRYDATA", "RBF_OFF_VBR": "RBF_VBR", "RBF_DATASIZE": "RBFDATASIZE", "RBF_IVECT": "RBF_IVECT",
         "AROS_MAGIC": "AROSMAGIC", "AROS_STUBSIZE": "AROSSTUBSIZE", "AROS_OFF_NMI": "AROS_NMI",
         "AROS_OFF_TRAP": "AROS_TRAP", "AROS_OFF_TRACE": "AROS_TRACE", "AROS_OFF_PROMOTE": "AROS_PROMOTE",
         "AROS_OFF_MAGIC": "AROS_MAGIC", "AROS_OFF_FRAME": "AROS_FRAME", "AROS_OFF_CAUSE": "AROS_CAUSE",
         "AROS_OFF_USP": "AROS_USP", "AROS_OFF_COUNT": "AROS_COUNT", "AROS_OFF_BOUNCE": "AROS_BOUNCE",
         "AROS_OFF_ORIGNMI": "AROS_ORIGNMI", "AROS_OFF_ORIGTRAP": "AROS_ORIGTRAP",
         "AROS_OFF_ORIGTRACE": "AROS_ORIGTRACE", "AROS_OFF_STACK": "AROS_STACK",
         "AROS_OFF_STACKSIZE": "AROS_STACKSIZE", "AROS_OFF_RETURN": "AROS_RETURN",
         "AROS_VBRTAG": "AROSVBRTAG", "AROS_OFF_HELDVBR": "AROS_HELDVBR", "AROS_OFF_GIVEVBR": "AROS_GIVEVBR", "AROS_OFF_VBRTAG": "AROS_VBRTAG",
         "AROS_FRAME_REGS": "AROSFRAME_REGS", "AROS_FRAME_SR": "AROSFRAME_SR", "AROS_FRAME_PC": "AROSFRAME_PC"}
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
parser.add_argument("--include", required=True, help="asm/include/stublayout.i")
parser.add_argument("--module", required=True, help="the stublayout.py mirroring it")
parser.add_argument("--artifact", required=True, help="an assembled binary carrying the NMI template, e.g. bootblock_optdebug.dd")
parser.add_argument("--arossad", required=True, help="the assembled arossad.o, whose offsets are checked directly")
parser.add_argument("--nmiarm", required=True, help="the assembled nmiarm.o, likewise")
parser.add_argument("--vbrback", required=True, help="the assembled vbrback.o, whose two slots are checked against the operands that read them")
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
#The AROS stub is written verbatim rather than patched, so its offsets are checked against the artifact itself instead of against a template.
aros = open(args.arossad, "rb").read()
if len(aros) != host["AROSSTUBSIZE"]:
    failures.append(f"{args.arossad} is {len(aros)} bytes but AROSSTUBSIZE is {host['AROSSTUBSIZE']}")
if aros[host["AROS_MAGIC"]:host["AROS_MAGIC"] + 4] != struct.pack(">I", host["AROSMAGIC"]):
    failures.append(f"{args.arossad} has no AROS magic at offset {host['AROS_MAGIC']}")
#The jsr the host looks below a frame for. Its address is what tells our own frame from anyone else's.
if aros[host["AROS_RETURN"] - 4:host["AROS_RETURN"]] != bytes.fromhex("4EAEFF8E"):
    failures.append(f"{args.arossad} has no jsr -114(a6) ending at AROS_RETURN {host['AROS_RETURN']}")
#Each table slot must be a jmp d16(pc). vasm shortens a bra whose target is near, which would silently move every offset below it.
for (name, off) in (("NMI", host["AROS_NMI"]), ("TRAP", host["AROS_TRAP"]), ("TRACE", host["AROS_TRACE"])):
    if aros[off:off + 2] != bytes.fromhex("4EFA"):
        failures.append(f"{args.arossad} offset {off} is not a jmp d16(pc), so the {name} entry has moved")
#The host writes the give slot only where the tag is, so the tag, the two slots below it and the end of the stub must agree.
if aros[host["AROS_VBRTAG"]:host["AROS_VBRTAG"] + 4] != struct.pack(">I", host["AROSVBRTAG"]) or host["AROS_VBRTAG"] + 4 != len(aros) or (host["AROS_HELDVBR"], host["AROS_GIVEVBR"]) != (host["AROS_VBRTAG"] - 8, host["AROS_VBRTAG"] - 4):
    failures.append(f"{args.arossad} does not end in its two VBR slots and the tag at AROS_VBRTAG {host['AROS_VBRTAG']}")
#The restorer is copied right after the stub, its two fields patched or written at run time and its snapshot allocated past it, so the artifact answers for where each lands.
arm = open(args.nmiarm, "rb").read()
if len(arm) != host["NMI_SNAP"] - host["NMI_ARM"]:
    failures.append(f"{args.nmiarm} is {len(arm)} bytes but NMI_SNAP - NMI_ARM is {host['NMI_SNAP'] - host['NMI_ARM']}")
if host["NMIARMSIZE"] != host["NMI_SNAP"] + 62 * 4:
    failures.append(f"NMIARMSIZE is {host['NMIARMSIZE']}, not NMI_SNAP plus the 62 vectors the snapshot holds")
#Each entry opens by making room for its jump and saving registers, so a moved entry shows as a wrong opcode.
for (name, regs) in (("NMI_ARM", "48E7C0C0"), ("NMI_RESTORE", "48E7C0E0")):
    at = host[name] - host["NMI_ARM"]
    if arm[at:at + 6] != bytes.fromhex("598F" + regs):
        failures.append(f"{args.nmiarm} offset {at} is not the subq/movem that {name} starts with")
for name in ("NMI_REALENTRY", "NMI_HELD"):
    at = host[name] - host["NMI_ARM"]
    if arm[at:at + 4] != bytes(4):
        failures.append(f"{args.nmiarm} offset {at} is not the zeroed {name} field")
#The host writes both slots by offset, so each must be what the pc-relative operand reading it lands on.
back = open(args.vbrback, "rb").read()
if len(back) != host["VBRBACKSIZE"] or back[:4] != bytes.fromhex("598F2F08"):
    failures.append(f"{args.vbrback} is {len(back)} bytes, or does not open with the subq/move.l a0, but VBRBACKSIZE is {host['VBRBACKSIZE']}")
for (name, at, opcode) in (("VBRBACK_ORIG", 4, "21FA"), ("VBRBACK_HELD", 10, "207A")):
    if back[at:at + 2] != bytes.fromhex(opcode) or at + 2 + struct.unpack_from(">h", back, at + 2)[0] != host[name] or back[host[name]:host[name] + 4] != bytes(4):
        failures.append(f"{args.vbrback} offset {at} is not the operand reading a zeroed {name} slot")
if failures:
    print("checkstublayout: " + "\ncheckstublayout: ".join(failures), file=sys.stderr)
    raise SystemExit(1)
print(f"checkstublayout: {len(PAIRS)} layout values agree, the template matches the stub in {args.artifact}, and {args.arossad}, {args.nmiarm} and {args.vbrback} match their offsets")
