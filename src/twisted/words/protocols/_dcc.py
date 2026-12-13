# -*- test-case-name: twisted.words.test.test_irc.DccFileReceiveTests,twisted.words.test.test_irc.DccDescribeTests,twisted.words.test.test_irc.DccChatFactoryTests,twisted.words.test.test_irc.DccTests -*- # noqa:E501
"""
An attempt to implement the non-standard DCC extension to the IRC protocol.

A specification, to the extent that such a thing exists, can be found at
U{https://modern.ircdocs.horse/dcc.html}.
"""

import struct
from errno import EEXIST, ENOENT
from typing import IO, Any

from twisted.internet.interfaces import IAddress, IConnector
from twisted.internet.protocol import ClientFactory, Factory, Protocol
from twisted.persisted import styles
from twisted.protocols import basic
from twisted.python import log
from twisted.python.failure import Failure
from twisted.python.filepath import FilePath
from twisted.words.protocols.irc import IRCClient

CR = bytes([0o15])
NL = bytes([0o12])
LF = NL

_QueryData = tuple[bytes, bytes, bytes]


class DccFileReceiveBasic(Protocol, styles.Ephemeral):
    """
    Bare protocol to receive a Direct Client Connection SEND stream.

    This does enough to keep the other guy talking, but you'll want to extend
    my dataReceived method to *do* something with the data I get.

    @ivar bytesReceived: An integer representing the number of bytes of data
        received.
    @type bytesReceived: L{int}
    """

    bytesReceived = 0

    def __init__(self, resumeOffset: int = 0) -> None:
        """
        @param resumeOffset: An integer representing the amount of bytes from
            where the transfer of data should be resumed.
        """
        self.bytesReceived = resumeOffset
        self.resume = resumeOffset != 0

    def dataReceived(self, data: bytes) -> None:
        """
        See: L{protocol.Protocol.dataReceived}

        Warning: This just acknowledges to the remote host that the data has
        been received; it doesn't I{do} anything with the data, so you'll want
        to override this.
        """
        self.bytesReceived = self.bytesReceived + len(data)
        assert self.transport is not None, "must be connected to receive data"
        self.transport.write(struct.pack("!i", self.bytesReceived))


class DccSendProtocol(Protocol, styles.Ephemeral):
    """
    Protocol for an outgoing Direct Client Connection SEND.

    @ivar blocksize: An integer representing the size of an individual block of
        data.

    @ivar file: The file to be sent.

    @ivar bytesSent: An integer representing the number of bytes sent.
    @type bytesSent: L{int}

    @ivar completed: An integer representing whether the transfer has been
        completed or not.

    @ivar connected: An integer representing whether the connection has been
        established or not.
    """

    blocksize: int = 1024
    file: IO[bytes]
    file = None  # type:ignore
    bytesSent: int = 0
    completed: int = 0
    connected: int = 0

    def __init__(self, file: IO[bytes] | str):
        if type(file) is str:
            self.file = open(file, "rb")

    def connectionMade(self) -> None:
        self.connected = 1
        self.sendBlock()

    def dataReceived(self, data: bytes) -> None:
        assert self.transport is not None

        # XXX: We need to check to see if len(data) != fmtsize.
        peerReceivedCount: int
        [peerReceivedCount] = struct.unpack("!I", data)
        if peerReceivedCount < self.bytesSent:
            # Wait for the peer to report what they've received.
            # XXX? Add some checks to see if we've stalled out?
            return
        elif peerReceivedCount > self.bytesSent:
            # XXX log this disconnection with some meaningful parameters
            self.transport.loseConnection()
            return

        self.sendBlock()

    def sendBlock(self) -> None:
        assert self.transport is not None
        block = self.file.read(self.blocksize)
        if block:
            self.transport.write(block)
            self.bytesSent = self.bytesSent + len(block)
        else:
            # Nothing more to send, transfer complete.
            self.transport.loseConnection()
            self.completed = 1

    def connectionLost(self, reason: Any = ...) -> None:
        self.connected = 0
        if hasattr(self.file, "close"):
            self.file.close()


class DccSendFactory(Factory):
    protocol = DccSendProtocol

    def __init__(self, file: IO[bytes]) -> None:
        self.file = file

    def buildProtocol(self, connection: object) -> DccSendProtocol:
        p = self.protocol(self.file)
        p.factory = self
        return p


def fileSize(file: IO[bytes]) -> int | None:
    """
    I'll try my damndest to determine the size of this file object.

    @param file: The file object to determine the size of.

    @return: The size of the file object as an integer if it can be determined,
        otherwise return L{None}.
    """
    # XXX this function is unused because nothing actually constructs DccFileReceive
    from os import fstat
    from os.path import exists, getsize
    from stat import ST_SIZE

    size = None
    if hasattr(file, "fileno"):
        fileno = file.fileno()
        try:
            stat_ = fstat(fileno)
            size = stat_[ST_SIZE]
        except BaseException:
            pass
        else:
            return size

    if hasattr(file, "name") and exists(file.name):
        try:
            size = getsize(file.name)
        except BaseException:
            pass
        else:
            return size

    if hasattr(file, "seek") and hasattr(file, "tell"):
        try:
            try:
                file.seek(0, 2)
                size = file.tell()
            finally:
                file.seek(0, 0)
        except BaseException:
            pass
        else:
            return size

    return size


class DccChat(basic.LineReceiver, styles.Ephemeral):
    """
    Direct Client Connection protocol type CHAT.

    DCC CHAT is really just your run o' the mill basic.LineReceiver
    protocol.  This class only varies from that slightly, accepting
    either LF or CR LF for a line delimeter for incoming messages
    while always using CR LF for outgoing.

    The lineReceived method implemented here uses the DCC connection's
    'client' attribute (provided upon construction) to deliver incoming
    lines from the DCC chat via IRCClient's normal privmsg interface.
    That's something of a spoof, which you may well want to override.
    """

    queryData = None
    delimiter = CR + NL
    client: IRCClient
    client = None  # type:ignore[assignment]
    remoteParty = None
    buffer = b""

    def __init__(self, client: IRCClient, queryData: _QueryData | None = None) -> None:
        """
        Initialize a new DCC CHAT session.

        C{queryData} is a 3-tuple of C{(fromUser, targetUserOrChannel, data)}
        as received by the CTCP query.

        @note: (C{fromUser} is the only thing that's currently used here.
            C{targetUserOrChannel} is potentially useful, while the 'data'
            argument is solely for informational purposes.)
        """
        self.client = client
        if queryData:
            self.queryData = queryData
            self.remoteParty = self.queryData[0]

    def dataReceived(self, data: bytes) -> None:
        self.buffer = self.buffer + data
        lines = self.buffer.split(LF)
        # Put the (possibly empty) element after the last LF back in the
        # buffer
        self.buffer = lines.pop()

        for line in lines:
            if line.endswith(CR):
                line = line[:-1]
            self.lineReceived(line)

    def lineReceived(self, line: bytes) -> None:
        log.msg(f"DCC CHAT<{self.remoteParty!r}> {line!r}")
        self.client.privmsg(self.remoteParty, self.client.nickname, line)


class DccChatFactory(ClientFactory[DccChat]):
    protocol = DccChat
    noisy = False

    def __init__(self, client: IRCClient, queryData: _QueryData) -> None:
        self.client = client
        self.queryData = queryData

    def buildProtocol(self, addr: IAddress | None) -> DccChat | None:
        p = self.protocol(client=self.client, queryData=self.queryData)
        p.factory = self
        return p

    def clientConnectionFailed(self, connector: IConnector, reason: Failure) -> None:
        sessions = self.client.dcc_sessions
        assert sessions is not None
        sessions.remove(self)

    def clientConnectionLost(self, connector: IConnector, reason: Failure) -> None:
        sessions = self.client.dcc_sessions
        assert sessions is not None
        sessions.remove(self)


def dccDescribe(data: str) -> str:
    """
    Given the data chunk from a DCC query, return a descriptive string.

    @param data: The data from a DCC query.

    @return: A descriptive string.
    """

    splitData = data.split()
    if len(splitData) < 4:
        return data

    (dcctype, arg, address, port) = splitData[:4]

    address = dccParseAddress(address)
    if dcctype == "SEND":
        filename = arg

        size_txt = ""
        if len(splitData) >= 5:
            try:
                size = int(splitData[4])
                size_txt = " of size %d bytes" % (size,)
            except ValueError:
                pass

        dcc_text = (
            f"SEND for file '{filename!r}'{size_txt!r} at host {address!r}, port {port}"
        )
    elif dcctype == "CHAT":
        dcc_text = f"CHAT for host {address}, port {port}"

    return dcc_text


class DccFileReceive(DccFileReceiveBasic):
    """
    Higher-level coverage for getting a file from DCC SEND.

    I allow you to change the file's name and destination directory.  I won't
    overwrite an existing file unless I've been told it's okay to do so.  If
    passed the resumeOffset keyword argument I will attempt to resume the file
    from that amount of bytes.

    XXX: I need to let the client know when I am finished.
    XXX: I need to decide how to keep a progress indicator updated.
    XXX: Client needs a way to tell me "Do not finish until I say so."
    XXX: I need to make sure the client understands if the file cannot be written.

    @ivar filename: The name of the file to get.

    @ivar fileSize: The size of the file to get, which has a default value of
        C{-1} if the size of the file was not specified in the DCC SEND
        request.

    @ivar destDir: The destination directory for the file to be received.

    @ivar overwrite: An integer representing whether an existing file should be
        overwritten or not.  This initially is an L{int} but can be modified to
        be a L{bool} using the L{set_overwrite} method.

    @ivar queryData: queryData is a 3-tuple of (user, channel, data).

    @ivar fromUser: This is the hostmask of the requesting user and is found at
        index 0 of L{queryData}.
    """

    filename: str = "dcc"
    fileSize: int = -1
    destDir: str = "."
    overwrite: int | bool = 0
    fromUser: bytes | None = None
    queryData: _QueryData | None = None

    def __init__(
        self,
        filename: str,
        fileSize: int = -1,
        queryData: _QueryData | None = None,
        destDir: str = ".",
        resumeOffset: int = 0,
    ) -> None:
        DccFileReceiveBasic.__init__(self, resumeOffset=resumeOffset)
        self.filename = filename
        self.destDir = destDir
        self.fileSize = fileSize
        self._resumeOffset = resumeOffset

        if queryData:
            self.queryData = queryData
            self.fromUser = self.queryData[0]

    def set_directory(self, directory: str) -> None:
        """
        Set the directory where the downloaded file will be placed.

        @raises: OSError if the supplied directory path is not suitable.

        @param directory: The directory where the file to be received will be
            placed.
        """
        self.destDir = directory

    def set_filename(self, filename: str) -> None:
        """
        Change the name of the file being transferred.

        This replaces the file name provided by the sender.

        @param filename: The new name for the file.
        """
        self.filename = filename

    def set_overwrite(self, boolean: bool) -> None:
        """
        May I overwrite existing files?

        @param boolean: A boolean value representing whether existing files
            should be overwritten or not.
        """
        self.overwrite = boolean

    # Protocol-level methods.

    def connectionMade(self) -> None:
        dst = FilePath(self.destDir).child(self.filename)
        itExists = dst.exists()
        if self.resume and itExists:
            # I have been told I want to resume, and a file already
            # exists - Here we go
            self.file = dst.open("r+")
            self.file.seek(self._resumeOffset)
            self.file.truncate()
            log.msg(
                "Attempting to resume %s - starting from %d bytes"
                % (self.file, self.file.tell())
            )
        elif self.resume and not itExists:
            raise OSError(
                ENOENT,
                "You cannot resume writing to a file " "that does not exist!",
                dst,
            )
        elif self.overwrite or not itExists:
            self.file = dst.open("w+")
        else:
            raise OSError(
                EEXIST,
                "There's a file in the way.  " "Perhaps that's why you cannot open it.",
                dst,
            )

    def dataReceived(self, data: bytes) -> None:
        self.file.write(data)
        super().dataReceived(data)

    def connectionLost(self, reason: Failure | None = None) -> None:
        """
        When the connection is lost, I close the file.

        @param reason: The reason why the connection was lost.
        """
        self.connected = 0
        logmsg = f"{self} closed."
        if self.fileSize > 0:
            logmsg = "%s  %d/%d bytes received" % (
                logmsg,
                self.bytesReceived,
                self.fileSize,
            )
            if self.bytesReceived == self.fileSize:
                pass  # Hooray!
            elif self.bytesReceived < self.fileSize:
                logmsg = "%s (Warning: %d bytes short)" % (
                    logmsg,
                    self.fileSize - self.bytesReceived,
                )
            else:
                logmsg = f"{logmsg} (file larger than expected)"
        else:
            logmsg = "%s  %d bytes received" % (logmsg, self.bytesReceived)

        if hasattr(self, "file"):
            logmsg = f"{logmsg} and written to {self.file.name}.\n"
            if hasattr(self.file, "close"):
                self.file.close()

        # self.transport.log(logmsg)

    def __str__(self) -> str:
        if not self.connected:
            return f"<Unconnected DccFileReceive object at {id(self):x}>"
        transport = self.transport
        assert transport is not None
        from_ = str(transport.getPeer())
        if self.fromUser is not None:
            from_ = f"{self.fromUser!r} ({from_})"

        s = f"DCC transfer of '{self.filename!r}' from {from_}"
        return s

    def __repr__(self) -> str:
        s = f"<{self.__class__} at {id(self):x}: GET {self.filename!r}>"
        return s


def dccParseAddress(address: str) -> str:
    """
    Parse a DCC address either from a hostname or dotted quad, or a decimal
    literal representing a 32-bit IPv4 address.

    Yes, you read that correctly, a decimal literal.  See
    U{https://modern.ircdocs.horse/dcc.html#dcc-query-syntax} for more
    information, specifically: “127.0.0.1 is represented as 2130706433 in this
    param”.
    """
    if "." in address:
        return address
    else:
        try:
            addressInt = int(address)
        except ValueError:
            # circular dependency
            from .irc import IRCBadMessage

            raise IRCBadMessage(f"Indecipherable address {address!r}")
        else:
            addressTuple = (
                (addressInt >> 24) & 0xFF,
                (addressInt >> 16) & 0xFF,
                (addressInt >> 8) & 0xFF,
                addressInt & 0xFF,
            )
            return ".".join(map(str, addressTuple))
