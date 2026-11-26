import sys
from ..berry84 import Berry84
#The one subcommand group that talks to no Amiga at all: the rig is reached over HTTP, so nothing here opens a serial port or needs the machine to be in the debugger.
#FC2 duty is the rig's own liveness reading, and these bands are a rule of thumb rather than a measurement.
FC2BANDS = ((85, 98, "the healthy idle band"), (99, 100, "supervisor code, or halted"), (0, 6, "a user-mode spin, or a dead end"))
def register(subparsers):
    parser = subparsers.add_parser("berry", help="Drive the 84berry rig: assert and pulse the Amiga's bus lines, read them back, and watch its events.")
    sub = parser.add_subparsers(dest="berrycommand", required=True)
    status = sub.add_parser("status", help="Report every line's drive and read state, and the FC2 duty sampling.")
    status.set_defaults(run=runstatus)
    version = sub.add_parser("version", help="Report what the rig service and its firmware call themselves.")
    version.set_defaults(run=runversion)
    pulse = sub.add_parser("pulse", help="Assert a line for a fixed width and release it. RESET at or above 2034000us switches an A500Flash between modes, and 2035000-2044000 switches it while wedging the CPU.")
    pulse.add_argument("line", choices=Berry84.LINES)
    pulse.add_argument("--us", type=int, help="Width in microseconds. The rig's own default is 1000.")
    pulse.set_defaults(run=runpulse)
    hold = sub.add_parser("hold", help="Assert a line and leave it asserted. Holding halt freezes the CPU the debugger itself runs on, so it stops answering until released.")
    hold.add_argument("line", choices=Berry84.LINES)
    hold.set_defaults(run=runhold)
    release = sub.add_parser("release", help="Release a line that is held, or one part way through a pulse.")
    release.add_argument("line", choices=Berry84.LINES)
    release.set_defaults(run=runrelease)
    config = sub.add_parser("config", help="Read or write what the rig's physical button does.")
    configsub = config.add_subparsers(dest="berryconfigcommand", required=True)
    configshow = configsub.add_parser("show", help="Report the button's current actions and widths.")
    configshow.set_defaults(run=runconfigshow)
    configset = configsub.add_parser("set", help="Change the button's actions or widths. This writes the MCU's EEPROM, so it outlives a power cycle. Anything not given is left as it is.")
    actions = sorted(Berry84.ACTIONS.values())
    configset.add_argument("--short", choices=actions, help="What a short press does.")
    configset.add_argument("--short-us", type=int, help="Width a short press asserts for.")
    configset.add_argument("--long", choices=actions, help="What a long press does.")
    configset.add_argument("--long-us", type=int, help="Width a long press asserts for.")
    configset.add_argument("--longpress-ms", type=int, help="How long a press must be held to count as long.")
    configset.set_defaults(run=runconfigset)
    configreset = configsub.add_parser("reset", help="Put the button config back to the firmware's own defaults, which are not necessarily what was there before.")
    configreset.set_defaults(run=runconfigreset)
    events = sub.add_parser("events", help="Report the rig's buffered events: button presses, and resets and halts with the width and source of each.")
    events.add_argument("--since", type=int, metavar="SEQ", help="Only events after this sequence number.")
    events.add_argument("--limit", type=int, metavar="N", help="At most this many events.")
    events.add_argument("--follow", action="store_true", help="Keep the connection open and print events as they happen, until interrupted.")
    events.set_defaults(run=runevents)
    return parser
def _rig(args):
    return Berry84(url=args.berry84_url)
def _actionname(letter):
    return Berry84.ACTIONS.get(letter, letter)
def _actionletter(name):
    return next(letter for (letter, known) in Berry84.ACTIONS.items() if known == name)
def _printconfig(config):
    print(f"short press: {_actionname(config['short_action'])} for {config['short_us']}us")
    print(f"long press:  {_actionname(config['long_action'])} for {config['long_us']}us, held past {config['longpress_ms']}ms")
    if "source" in config:
        print(f"source:      {config['source']}")
    return
def _printevent(event):
    #Printed generically rather than per kind, so an event this client has never heard of still says everything it carries.
    rest = " ".join(f"{name}={value}" for (name, value) in sorted(event.items()) if name not in ("seq", "ts", "kind", "raw"))
    print(f"{event.get('seq')} {event.get('kind')} {rest}".rstrip())
    return
def runstatus(args):
    status = _rig(args).status()
    for (line, state) in status["lines"].items():
        print(f"{line:11s} {'driven by the rig' if state['driven'] else 'not driven':18s} reads {'low' if state['read_low'] else 'high'}")
    fc2 = status["fc2"]
    if not fc2["valid"]:
        #Any window overlapping a HALT assertion is discarded, since the bus tri-states and FC2 reads the pullup instead of real activity.
        print("fc2         no valid sample")
        return 0
    duty = fc2["duty_pct"]
    reading = next((what for (low, high, what) in FC2BANDS if low <= duty <= high), "between the usual bands")
    print(f"fc2         {duty}% duty, {reading}")
    return 0
def runversion(args):
    for (name, value) in _rig(args).version().items():
        print(f"{name}: {value}")
    return 0
def runpulse(args):
    _rig(args).pulse(args.line, args.us)
    print(f"Pulsed {args.line}" + (f" for {args.us}us." if args.us else " for the rig's default width."))
    return 0
def runhold(args):
    _rig(args).hold(args.line)
    print(f"{args.line} is asserted and stays that way until 'berry release {args.line}'.")
    return 0
def runrelease(args):
    _rig(args).release(args.line)
    print(f"Released {args.line}.")
    return 0
def runconfigshow(args):
    _printconfig(_rig(args).getconfig())
    return 0
def runconfigset(args):
    rig = _rig(args)
    #Read first and send the rest back unchanged: the service takes no partial body, so a single-field edit would otherwise mean restating all five.
    current = rig.getconfig()
    wanted = {
        "shortaction": _actionletter(args.short) if args.short else current["short_action"],
        "shortus": current["short_us"] if args.short_us is None else args.short_us,
        "longaction": _actionletter(args.long) if args.long else current["long_action"],
        "longus": current["long_us"] if args.long_us is None else args.long_us,
        "longpressms": current["longpress_ms"] if args.longpress_ms is None else args.longpress_ms}
    _printconfig(rig.setconfig(**wanted))
    return 0
def runconfigreset(args):
    _printconfig(_rig(args).resetconfig())
    return 0
def runevents(args):
    rig = _rig(args)
    for event in rig.events(since=args.since, limit=args.limit):
        _printevent(event)
    if not args.follow:
        return 0
    print("Following. A quiet rig prints nothing; interrupt to stop.", file=sys.stderr)
    try:
        for event in rig.stream():
            _printevent(event)
    except KeyboardInterrupt:
        print("Stopped following.", file=sys.stderr)
    return 0
