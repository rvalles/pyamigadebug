import socket
import struct
class NBDServer(object):
    #One export over NBD's fixed-newstyle handshake and simple replies, to one client at a time, until interrupted.
    NBD_CMD_READ = 0
    NBD_CMD_WRITE = 1
    NBD_CMD_DISC = 2
    NBD_CMD_FLUSH = 3
    NBD_INIT_PASSWD = b'NBDMAGIC'
    NBD_INIT_IHAVEOPT = b'IHAVEOPT'
    NBD_REPLY_MAGIC = 0x3e889045565a9
    NBD_SIMPLE_REPLY_MAGIC = 0x67446698
    NBD_REQUEST_MAGIC = 0x25609513
    #errno values, which is what an NBD simple reply carries.
    NBD_EPERM = 1
    NBD_EIO = 5
    NBD_EINVAL = 22
    NBD_EOVERFLOW = 75
    #handshake flags, the server's and the client's
    NBD_FLAG_FIXED_NEWSTYLE = 1
    NBD_FLAG_NO_ZEROES = 1<<1
    NBD_FLAG_C_FIXED_NEWSTYLE = 1
    NBD_FLAG_C_NO_ZEROES = 1<<1
    #transmission flags
    NBD_FLAG_HAS_FLAGS = 1
    NBD_FLAG_READ_ONLY = 1<<1
    NBD_FLAG_SEND_FLUSH = 1<<2
    #option types
    NBD_OPT_EXPORT_NAME = 1
    NBD_OPT_ABORT = 2
    NBD_OPT_LIST = 3
    NBD_OPT_INFO = 6
    NBD_OPT_GO = 7
    #option reply types
    NBD_REP_ACK = 1
    NBD_REP_SERVER = 2
    NBD_REP_INFO = 3
    NBD_REP_ERR_UNSUP = 2**31 + 1
    NBD_REP_ERR_INVALID = 2**31 + 3
    NBD_REP_ERR_UNKNOWN = 2**31 + 6
    #information types (for NBD_REP_INFO)
    NBD_INFO_EXPORT = 0
    NBD_INFO_BLOCK_SIZE = 3
    #2^25, the request size NBD's spec has clients keep to unless told otherwise; a longer one is refused.
    MAXPAYLOAD = 32 << 20
    def __init__(self, **kwargs):
        for key in ("read", "write", "disksize"):
            if not key in kwargs:
                raise ValueError(f"NBDServer needs {key}")
        (self.read, self.write, self.disksize) = (kwargs["read"], kwargs["write"], kwargs["disksize"])
        self.flush = kwargs.get("flush")
        #The export's name; a client may also ask for "", the default export.
        self.name = kwargs.get("name", "")
        self.readonly = kwargs.get("readonly", True)
        self.blocksize = kwargs.get("blocksize", 512)
        self.debug = kwargs.get("debug", False)
        self.log = kwargs.get("log", print)
        return
    def recvall(self, conn, size):
        data = bytearray()
        while len(data) < size:
            chunk = conn.recv(size - len(data))
            if not chunk:
                raise ConnectionError("NBD connection closed by peer.")
            data += chunk
        return bytes(data)
    def simplereply(self, conn, handle, error=0, data=b''):
        #Every request that is not a disconnect gets exactly one of these, or the client waits for a reply that never comes.
        conn.sendall(struct.pack('>IIQ', self.NBD_SIMPLE_REPLY_MAGIC, error, handle) + data)
        return
    def optreply(self, conn, option, reply, data=b''):
        conn.sendall(struct.pack('>QIII', self.NBD_REPLY_MAGIC, option, reply, len(data)) + data)
        return
    def flags(self):
        return self.NBD_FLAG_HAS_FLAGS | self.NBD_FLAG_SEND_FLUSH | (self.NBD_FLAG_READ_ONLY if self.readonly else 0)
    def known(self, name):
        return name in ("", self.name)
    def handshake(self, conn):
        #Fixed newstyle: options until one starts transmission. True to go on to it, False when the client ended the session instead.
        conn.sendall(self.NBD_INIT_PASSWD + self.NBD_INIT_IHAVEOPT + struct.pack('>H', self.NBD_FLAG_FIXED_NEWSTYLE | self.NBD_FLAG_NO_ZEROES))
        clientflags = struct.unpack('>I', self.recvall(conn, 4))[0]
        if self.debug:
            self.log(f'NBD client flags: {clientflags:#x}')
        while True:
            (magic, option, size) = struct.unpack('>8sII', self.recvall(conn, 16))
            if magic != self.NBD_INIT_IHAVEOPT:
                raise ConnectionError(f"the client's option magic is {magic!r}, not IHAVEOPT")
            if size > 4096:
                raise ConnectionError(f"the client's option {option} carries {size} bytes, more than any option this server takes")
            data = self.recvall(conn, size)
            if self.debug:
                self.log(f'NBD client option {option}, {size} bytes: {data!r}')
            if option == self.NBD_OPT_EXPORT_NAME:
                #No error reply exists for this option: an unknown name can only end the session.
                if not self.known(data.decode('latin-1')):
                    raise ConnectionError(f"the client asked for export {data.decode('latin-1')!r}, which this server does not have")
                conn.sendall(struct.pack('>QH', self.disksize, self.flags()) + (b'' if clientflags & self.NBD_FLAG_C_NO_ZEROES else bytes(124)))
                return True
            if option == self.NBD_OPT_ABORT:
                self.optreply(conn, option, self.NBD_REP_ACK)
                return False
            if option == self.NBD_OPT_LIST:
                if size:
                    self.optreply(conn, option, self.NBD_REP_ERR_INVALID)
                    continue
                name = self.name.encode('latin-1')
                self.optreply(conn, option, self.NBD_REP_SERVER, struct.pack('>I', len(name)) + name)
                self.optreply(conn, option, self.NBD_REP_ACK)
                continue
            if option in (self.NBD_OPT_INFO, self.NBD_OPT_GO):
                #The name's length and the name, then a count of information requests and the requests.
                length = struct.unpack_from('>I', data)[0] if size >= 6 else None
                if length is None or size < 6 + length or size != 6 + length + 2 * struct.unpack_from('>H', data, 4 + length)[0]:
                    self.optreply(conn, option, self.NBD_REP_ERR_INVALID)
                    continue
                name = data[4:4 + length].decode('latin-1')
                wanted = struct.unpack_from(f'>{(size - 6 - length) // 2}H', data, 6 + length)
                if not self.known(name):
                    self.optreply(conn, option, self.NBD_REP_ERR_UNKNOWN, f"no export named {name!r}".encode('latin-1'))
                    continue
                self.optreply(conn, option, self.NBD_REP_INFO, struct.pack('>HQH', self.NBD_INFO_EXPORT, self.disksize, self.flags()))
                #Only when asked: any offset and length is served, so there is no minimum to impose, and clients keep to 2^25 untold.
                if self.NBD_INFO_BLOCK_SIZE in wanted:
                    self.optreply(conn, option, self.NBD_REP_INFO, struct.pack('>HIII', self.NBD_INFO_BLOCK_SIZE, 1, self.blocksize, self.MAXPAYLOAD))
                self.optreply(conn, option, self.NBD_REP_ACK)
                if option == self.NBD_OPT_GO:
                    return True
                continue
            self.optreply(conn, option, self.NBD_REP_ERR_UNSUP)
    def transmission(self, conn):
        sreq = '>IHHQQI'
        while True:
            try:
                header = self.recvall(conn, struct.calcsize(sreq))
            except ConnectionError:
                self.log("NBD client disconnected.")
                return
            (magic, cmdflags, cmdtype, handle, offset, length) = struct.unpack(sreq, header)
            if self.debug:
                self.log(f'NBD request {cmdtype}, flags {cmdflags:#x}, handle {handle:#x}, offset {offset:#x}, length {length:#x}')
            if magic != self.NBD_REQUEST_MAGIC:
                raise ConnectionError(f"the client's request magic is {magic:#x}")
            inrange = length <= self.disksize and offset <= self.disksize - length
            if cmdtype == self.NBD_CMD_READ:
                if not inrange or length > self.MAXPAYLOAD:
                    self.simplereply(conn, handle, self.NBD_EINVAL)
                    continue
                try:
                    data = self.read(offset, length)
                except Exception as error:
                    self.log(f'NBD read of {length} bytes at {offset:#x} failed: {error}')
                    self.simplereply(conn, handle, self.NBD_EIO)
                    continue
                self.simplereply(conn, handle, 0, data)
            elif cmdtype == self.NBD_CMD_WRITE:
                if length > self.MAXPAYLOAD:
                    #A payload this long is not drained to resynchronise, so the connection is what is given back.
                    self.simplereply(conn, handle, self.NBD_EOVERFLOW)
                    raise ConnectionError(f"a write of {length} bytes, past the {self.MAXPAYLOAD} a request may carry")
                data = self.recvall(conn, length)
                if self.readonly:
                    self.simplereply(conn, handle, self.NBD_EPERM)
                    continue
                if not inrange:
                    self.simplereply(conn, handle, self.NBD_EINVAL)
                    continue
                try:
                    self.write(offset, data)
                except Exception as error:
                    self.log(f'NBD write of {length} bytes at {offset:#x} failed: {error}')
                    self.simplereply(conn, handle, self.NBD_EIO)
                    continue
                self.simplereply(conn, handle)
            elif cmdtype == self.NBD_CMD_FLUSH:
                try:
                    if self.flush:
                        self.flush()
                except Exception as error:
                    self.log(f'NBD flush failed: {error}')
                    self.simplereply(conn, handle, self.NBD_EIO)
                    continue
                self.simplereply(conn, handle)
            elif cmdtype == self.NBD_CMD_DISC:
                self.log("NBD client sent its disconnect.")
                return
            else:
                self.simplereply(conn, handle, self.NBD_EINVAL)
    def server(self, host, port):
        #Until interrupted: KeyboardInterrupt, which the CLI makes of SIGTERM too, ends it from accept() or from a transfer alike.
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind((host, port))
            sock.listen(1)
            while True:
                (conn, addr) = sock.accept()
                with conn:
                    #Each request and reply is small and answered in turn, so Nagle's delay would be on every one.
                    conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                    self.log(f'NBD client {addr[0]}:{addr[1]} connected.')
                    try:
                        if self.handshake(conn):
                            self.transmission(conn)
                    except ConnectionError as error:
                        self.log(f'NBD client {addr[0]}:{addr[1]} dropped: {error}')
