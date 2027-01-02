# -*- test-case-name: twisted.conch.test.test_transport -*-
# Copyright (c) Twisted Matrix Laboratories.
# See LICENSE for details.

"""
SSH key exchange handling.
"""

from __future__ import annotations

from enum import StrEnum
from hashlib import sha1, sha256, sha384, sha512
from typing import TYPE_CHECKING, Protocol

from zope.interface import Attribute, Interface, implementer

from twisted.conch import error

if TYPE_CHECKING:
    # NB: Not a real attribute at runtime.
    from hashlib import _Hash

try:
    import cryptography.hazmat.primitives.hpke  # noqa: F401
except ImportError:
    # Most probably we have cryptography older than 48.0
    cryptographyHasMLKEM = False
else:
    cryptographyHasMLKEM = True


class KexType(StrEnum):
    """
    Key exchange type names.
    """

    DIFFIE_HELLMAN_GROUP_EXCHANGE_SHA256 = "diffie-hellman-group-exchange-sha256"
    DIFFIE_HELLMAN_GROUP_EXCHANGE_SHA1 = "diffie-hellman-group-exchange-sha1"
    DIFFIE_HELLMAN_GROUP14_SHA1 = "diffie-hellman-group14-sha1"
    ECDH_SHA2_NISTP256 = "ecdh-sha2-nistp256"
    ECDH_SHA2_NISTP384 = "ecdh-sha2-nistp384"
    ECDH_SHA2_NISTP521 = "ecdh-sha2-nistp521"
    ECDH_SHA2_NISTP_PREFIX = "ecdh-sha2-nistp"
    CURVE25519_SHA256 = "curve25519-sha256"
    CURVE25519_SHA256_LIBSSH = "curve25519-sha256@libssh.org"
    MLKEM768X25519_SHA256 = "mlkem768x25519-sha256"


class _HashFactory(Protocol):
    def __call__(self, data: bytes = ...) -> _Hash:
        ...


class _IKexAlgorithm(Interface):
    """
    An L{_IKexAlgorithm} describes a key exchange algorithm.
    """

    preference: int = Attribute(
        "An L{int} giving the preference of the algorithm when negotiating "
        "key exchange. Algorithms with lower precedence values are more "
        "preferred. We try to keep the values in sync with latest OpenSSH release."
    )

    hashProcessor: _HashFactory = Attribute(
        "A callable hash algorithm constructor (e.g. C{hashlib.sha256}) "
        "suitable for use with this key exchange algorithm."
    )


class _IFixedGroupKexAlgorithm(_IKexAlgorithm):
    """
    An L{_IFixedGroupKexAlgorithm} describes a key exchange algorithm with a
    fixed prime / generator group.
    """

    prime = Attribute(
        "An L{int} giving the prime number used in Diffie-Hellman key "
        "exchange, or L{None} if not applicable."
    )

    generator = Attribute(
        "An L{int} giving the generator number used in Diffie-Hellman key "
        "exchange, or L{None} if not applicable. (This is not related to "
        "Python generator functions.)"
    )


class _IEllipticCurveExchangeKexAlgorithm(_IKexAlgorithm):
    """
    An L{_IEllipticCurveExchangeKexAlgorithm} describes a key exchange algorithm
    that uses an elliptic curve exchange between the client and server.
    """


class _IPQHybridKexAlgorithm(_IKexAlgorithm):
    """
    An L{_IPQHybridKexAlgorithm} describes a PQ/T Hybrid key exchange algorithm.
    """

    # These variables don't comply with Twisted naming convention.
    # The names are kept to match the RFC.
    c_pk1_length = Attribute(
        "An L{int} giving the classical component public key length in bytes."
    )
    c_pk2_length = Attribute(
        "An L{int} giving the PQ component public key length in bytes as sent by the client."
    )
    s_pk2_length = Attribute(
        "An L{int} giving the PQ component public key length in bytes as sent by the server."
    )


class _IGroupExchangeKexAlgorithm(_IKexAlgorithm):
    """
    An L{_IGroupExchangeKexAlgorithm} describes a key exchange algorithm
    that uses group exchange between the client and server.

    A prime / generator group should be chosen at run time based on the
    requested size. See RFC 4419.
    """


@implementer(_IPQHybridKexAlgorithm)
class _MLKEM768X25519SHA256:
    """
    PQ/T Hybrid Key Exchange using ML-KEM-768 and X25519 with SHA256.
    """

    preference = 1
    hashProcessor = sha256
    # This is the same for both client and server, since this is X25519 public key length.
    c_pk1_length = 32
    # The size of the ML-KEM-768 encapsulation / public key sent by the client.
    c_pk2_length = 1184
    # The size of the ML-KEM-768 ciphertext sent back by the server.
    s_pk2_length = 1088


@implementer(_IEllipticCurveExchangeKexAlgorithm)
class _Curve25519SHA256:
    """
    Elliptic Curve Key Exchange using Curve25519 and SHA256. Defined in
    U{https://datatracker.ietf.org/doc/draft-ietf-curdle-ssh-curves/}.
    """

    preference = 2
    hashProcessor = sha256


@implementer(_IEllipticCurveExchangeKexAlgorithm)
class _Curve25519SHA256LibSSH:
    """
    As L{_Curve25519SHA256}, but with a pre-standardized algorithm name.
    """

    preference = 2
    hashProcessor = sha256


@implementer(_IEllipticCurveExchangeKexAlgorithm)
class _ECDH256:
    """
    Elliptic Curve Key Exchange with SHA-256 as HASH. Defined in
    RFC 5656.

    Note that C{ecdh-sha2-nistp256} takes priority over nistp384 or nistp512.
    This is the same priority from OpenSSH.

    C{ecdh-sha2-nistp256} is considered preety good cryptography.
    If you need something better consider using C{curve25519-sha256}.
    """

    preference = 3
    hashProcessor = sha256


@implementer(_IEllipticCurveExchangeKexAlgorithm)
class _ECDH384:
    """
    Elliptic Curve Key Exchange with SHA-384 as HASH. Defined in
    RFC 5656.
    """

    preference = 4
    hashProcessor = sha384


@implementer(_IEllipticCurveExchangeKexAlgorithm)
class _ECDH512:
    """
    Elliptic Curve Key Exchange with SHA-512 as HASH. Defined in
    RFC 5656.
    """

    preference = 5
    hashProcessor = sha512


@implementer(_IGroupExchangeKexAlgorithm)
class _DHGroupExchangeSHA256:
    """
    Diffie-Hellman Group and Key Exchange with SHA-256 as HASH. Defined in
    RFC 4419, 4.2.
    """

    preference = 6
    hashProcessor = sha256


@implementer(_IGroupExchangeKexAlgorithm)
class _DHGroupExchangeSHA1:
    """
    Diffie-Hellman Group and Key Exchange with SHA-1 as HASH. Defined in
    RFC 4419, 4.1.
    """

    preference = 7
    hashProcessor = sha1


@implementer(_IFixedGroupKexAlgorithm)
class _DHGroup14SHA1:
    """
    Diffie-Hellman key exchange with SHA-1 as HASH and Oakley Group 14
    (2048-bit MODP Group). Defined in RFC 4253, 8.2.
    """

    preference = 8
    hashProcessor = sha1
    # Diffie-Hellman primes from Oakley Group 14 (RFC 3526, 3).
    prime = int(
        "323170060713110073003389139264238282488179412411402391128420"
        "097514007417066343542226196894173635693471179017379097041917"
        "546058732091950288537589861856221532121754125149017745202702"
        "357960782362488842461894775876411059286460994117232454266225"
        "221932305409190376805242355191256797158701170010580558776510"
        "388618472802579760549035697325615261670813393617995413364765"
        "591603683178967290731783845896806396719009772021941686472258"
        "710314113364293195361934716365332097170774482279885885653692"
        "086452966360772502689555059283627511211740969729980684105543"
        "595848665832916421362182310789909994486524682624169720359118"
        "52507045361090559"
    )
    generator = 2


# Which ECDH hash function to use is dependent on the size.
_kexAlgorithms: dict[KexType, _IKexAlgorithm] = {
    KexType.MLKEM768X25519_SHA256: _MLKEM768X25519SHA256(),
    KexType.CURVE25519_SHA256: _Curve25519SHA256(),
    KexType.CURVE25519_SHA256_LIBSSH: _Curve25519SHA256LibSSH(),
    KexType.DIFFIE_HELLMAN_GROUP_EXCHANGE_SHA256: _DHGroupExchangeSHA256(),
    KexType.DIFFIE_HELLMAN_GROUP_EXCHANGE_SHA1: _DHGroupExchangeSHA1(),
    KexType.DIFFIE_HELLMAN_GROUP14_SHA1: _DHGroup14SHA1(),
    KexType.ECDH_SHA2_NISTP256: _ECDH256(),
    KexType.ECDH_SHA2_NISTP384: _ECDH384(),
    KexType.ECDH_SHA2_NISTP521: _ECDH512(),
}

_kexNISTP = {
    KexType.ECDH_SHA2_NISTP256,
    KexType.ECDH_SHA2_NISTP384,
    KexType.ECDH_SHA2_NISTP521,
}

_kexCurve25519 = {
    KexType.CURVE25519_SHA256,
    KexType.CURVE25519_SHA256_LIBSSH,
}


def getKex(kexAlgorithm: bytes) -> _IKexAlgorithm:
    """
    Get a description of a named key exchange algorithm.

    @param kexAlgorithm: The key exchange algorithm name.
    @type kexAlgorithm: L{bytes}

    @return: A description of the key exchange algorithm named by
        C{kexAlgorithm}.
    @rtype: L{_IKexAlgorithm}

    @raises ConchError: if the key exchange algorithm is not found.
    """
    name = kexAlgorithm.decode("ascii")
    try:
        kex_type = KexType(name)
    except ValueError:
        raise error.ConchError(f"Unsupported key exchange algorithm: {kexAlgorithm!r}")
    return _kexAlgorithms[kex_type]


def isEllipticCurve(kexAlgorithm: bytes) -> bool:
    """
    Returns C{True} if C{kexAlgorithm} is an elliptic curve.

    @param kexAlgorithm: The key exchange algorithm name.

    @return: C{True} if C{kexAlgorithm} is an elliptic curve, otherwise
        C{False}.
    """
    return _IEllipticCurveExchangeKexAlgorithm.providedBy(getKex(kexAlgorithm))


def isFixedGroup(kexAlgorithm: bytes) -> bool:
    """
    Returns C{True} if C{kexAlgorithm} has a fixed prime / generator group.

    @param kexAlgorithm: The key exchange algorithm name.

    @return: C{True} if C{kexAlgorithm} has a fixed prime / generator group,
        otherwise C{False}.
    """
    return _IFixedGroupKexAlgorithm.providedBy(getKex(kexAlgorithm))


def isPQHybrid(kexAlgorithm: bytes) -> bool:
    """
    Returns C{True} if C{kexAlgorithm} is a PQ/T Hybrid algorithm.

    @param kexAlgorithm: The key exchange algorithm name.

    @return: C{True} if C{kexAlgorithm} is a PQ/T Hybrid algorithm,
        otherwise C{False}.
    """
    return _IPQHybridKexAlgorithm.providedBy(getKex(kexAlgorithm))


def isDynamicPrimesGroup(kexAlgorithm: bytes) -> bool:
    """
    Returns C{True} if C{kexAlgorithm} uses group exchange with dynamic primes.

    Dynamic primes are designed to allow changing their values during the lifetime of the process.

    @param kexAlgorithm: The key exchange algorithm name.

    @return: C{True} if C{kexAlgorithm} uses group exchange, otherwise
        C{False}.
    """
    return _IGroupExchangeKexAlgorithm.providedBy(getKex(kexAlgorithm))


def getPQHybridKex(kexAlgorithm: bytes) -> _IPQHybridKexAlgorithm:
    """
    Get a description of a named PQ/T Hybrid key exchange algorithm.

    @param kexAlgorithm: The key exchange algorithm name.

    @return: A description of the PQ/T Hybrid key exchange algorithm.

    @raises ConchError: if the key exchange algorithm is not found or is not
        a PQ/T Hybrid algorithm.
    """
    return _IPQHybridKexAlgorithm(getKex(kexAlgorithm))


def getHashProcessor(kexAlgorithm: bytes) -> _HashFactory:
    """
    Get the hash algorithm callable to use in key exchange.

    @param kexAlgorithm: The key exchange algorithm name.

    @return: A callable hash algorithm constructor (e.g. C{hashlib.sha256}).
    """
    kex = getKex(kexAlgorithm)
    return kex.hashProcessor


def getDHGeneratorAndPrime(kexAlgorithm: bytes) -> tuple[int, int]:
    """
    Get the generator and the prime to use in key exchange.

    @param kexAlgorithm: The key exchange algorithm name.
    @type kexAlgorithm: L{bytes}

    @return: A L{tuple} containing L{int} generator and L{int} prime.
    @rtype: L{tuple}
    """
    kex = _IFixedGroupKexAlgorithm(getKex(kexAlgorithm))
    return kex.generator, kex.prime


def getSupportedKeyExchanges() -> list[bytes]:
    """
    Get a list of supported key exchange algorithm names in order of
    preference.

    @return: A C{list} of supported key exchange algorithm names.
    """
    from cryptography.hazmat.backends import default_backend
    from cryptography.hazmat.primitives.asymmetric import ec

    from twisted.conch.ssh.keys import _curveTable

    backend = default_backend()
    kexAlgorithms = []
    for keyAlgorithm in list(_kexAlgorithms):
        if keyAlgorithm in _kexNISTP:
            keyAlgorithmDsa = keyAlgorithm.replace("ecdh", "ecdsa").encode("ascii")
            supported = backend.elliptic_curve_exchange_algorithm_supported(
                ec.ECDH(), _curveTable[keyAlgorithmDsa]
            )
        elif keyAlgorithm in _kexCurve25519:
            supported = backend.x25519_supported()
        elif keyAlgorithm == KexType.MLKEM768X25519_SHA256:
            # If we support mklem we most probably also support x25519
            # so just keep it simple.
            supported = cryptographyHasMLKEM
        else:
            supported = True
        if not supported:
            continue
        kexAlgorithms.append(keyAlgorithm)
    return [
        k.encode("ascii")
        for k in sorted(
            kexAlgorithms,
            key=lambda kexAlgorithm: _kexAlgorithms[kexAlgorithm].preference,
        )
    ]
