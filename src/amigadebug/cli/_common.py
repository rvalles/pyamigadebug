from ..session import Session
def opensession(args, **kwargs):
    return Session(port=args.serial, debugger=args.debugger, debug=args.debug, synctimeout=args.sync_timeout, serper=args.serper, rate=args.rate, **kwargs)
