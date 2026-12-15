# -*- test-case-name: twisted.words.test.test_irc.CTCPTests -*-
# CTCP constants and helper functions

import re
from typing import TypedDict

X_DELIM = chr(0o01)
SPC = chr(0o40)


class _CTCPMessage(TypedDict):
    extended: list[tuple[str, str | None]]
    normal: list[str]


def ctcpExtract(message: str) -> _CTCPMessage:
    """
    Extract CTCP data from a string.

    @return: A C{dict} containing two keys:

        - C{'extended'}: A list of CTCP (tag: str, data: str | None) tuples.

        - C{'normal'}: A list of strings which were not inside a CTCP
          delimiter.
    """
    extended_messages: list[tuple[str, str | None]] = []
    normal_messages: list[str] = []
    extended_prepare: list[str] = []
    retval: _CTCPMessage = {
        "extended": extended_messages,
        "normal": normal_messages,
    }

    messages = message.split(X_DELIM)
    odd = 0

    # X1 extended data X2 nomal data X3 extended data X4 normal...
    while messages:
        if odd:
            extended_prepare.append(messages.pop(0))
        else:
            normal_messages.append(messages.pop(0))
        odd = not odd

    # XXX this quoting and preparation has no tests
    extended_prepare[:] = list(filter(None, extended_prepare))
    extended_prepare[:] = list(map(ctcpDequote, extended_prepare))

    normal_messages[:] = list(filter(None, normal_messages))

    for i in range(len(extended_prepare)):
        m = extended_prepare[i].split(SPC, 1)
        tag = m[0]
        if len(m) > 1:
            data = m[1]
        else:
            data = None

        extended_messages.append((tag, data))

    return retval


def ctcpQuote(s: str) -> str:
    for c in (X_QUOTE, X_DELIM):
        s = s.replace(c, xQuoteTable[c])
    return s


def ctcpDequote(s: str) -> str:
    def sub(matchobj: re.Match[str]) -> str:
        s = matchobj.group()[1]
        try:
            s = xDequoteTable[s]
        except KeyError:
            s = s
        return s

    return xEscape_re.sub(sub, s)


def ctcpStringify(messages: list[tuple[str, None | str | list[object]]]) -> str:
    """
    @type messages: a list of extended messages.  An extended message is a
        (tag, data) tuple, where 'data' may be L{None}, a string, or a list of
        strings to be joined with whitespace.

    @returns: the joined messages in CTCP format
    """
    coded_messages = []
    for tag, data in messages:
        if data:
            if not isinstance(data, str):
                try:
                    # data as list-of-strings
                    data = " ".join(map(str, data))
                except TypeError:
                    # No?  Then use it's %s representation.
                    pass
            m = f"{tag} {data}"
        else:
            m = str(tag)
        m = ctcpQuote(m)
        m = f"{X_DELIM}{m}{X_DELIM}"
        coded_messages.append(m)

    line = "".join(coded_messages)
    return line


# CTCP escaping
X_QUOTE = "\\"

xQuoteTable = {X_DELIM: X_QUOTE + "a", X_QUOTE: X_QUOTE + X_QUOTE}

xDequoteTable = {}

for k, v in xQuoteTable.items():
    xDequoteTable[v[-1]] = k

xEscape_re = re.compile(f"{re.escape(X_QUOTE)}.", re.DOTALL)
