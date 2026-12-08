# Copyright (c) Twisted Matrix Laboratories.
# See LICENSE for details.

"""
Composite ML-DSA-44/Ed25519 signatures from draft-ietf-sshm-composite-sigs-01.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha512

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives.asymmetric import ed25519

from twisted.conch.ssh.common import NS

try:
    import cryptography.hazmat.primitives.asymmetric.mldsa as mldsa
except ImportError:
    # ML-DSA was added in cryptography 47.
    mldsa = None  # type: ignore[assignment]

SSH_MLDSA44_ED25519 = b"ssh-mldsa44-ed25519"
supported = (
    mldsa is not None
    and default_backend().mldsa_supported()
    and default_backend().ed25519_supported()
)
_COMPSIG_MLDSA44_ED25519_SHA512 = b"COMPSIG-MLDSA44-Ed25519-SHA512"


def matchesKeyType(name: bytes, blob: bytes) -> bool:
    """
    Return whether the name and blob both identify a composite key or neither does.
    """
    return (name == SSH_MLDSA44_ED25519) == blob.startswith(NS(SSH_MLDSA44_ED25519))


def _message(label: bytes, data: bytes) -> bytes:
    """
    Build the message that both component keys sign.
    """
    # SSH uses an empty composite context, encoded as a single zero byte.
    return b"CompositeAlgorithmSignatures2025" + label + b"\x00" + sha512(data).digest()


@dataclass(frozen=True, repr=False)
class PublicKey:
    """
    The ML-DSA-44 and Ed25519 public keys needed to verify a composite signature.
    """

    _ml: mldsa.MLDSA44PublicKey
    _ed: ed25519.Ed25519PublicKey

    @classmethod
    def fromBytes(cls, data: bytes) -> PublicKey:
        """
        Load an ML-DSA-44 public key followed by an Ed25519 public key.
        """
        return cls(
            mldsa.MLDSA44PublicKey.from_public_bytes(data[:1312]),
            ed25519.Ed25519PublicKey.from_public_bytes(data[1312:]),
        )

    def publicBytes(self) -> bytes:
        """
        Return the two raw public keys in wire order, ML-DSA-44 first.
        """
        return self._ml.public_bytes_raw() + self._ed.public_bytes_raw()

    def verify(self, signature: bytes, data: bytes) -> None:
        """
        Raise L{InvalidSignature} unless both component signatures verify.
        """
        if len(signature) != 2484:
            raise InvalidSignature
        message = _message(_COMPSIG_MLDSA44_ED25519_SHA512, data)
        self._ml.verify(signature[:2420], message, _COMPSIG_MLDSA44_ED25519_SHA512)
        self._ed.verify(signature[2420:], message)


@dataclass(frozen=True, repr=False)
class PrivateKey:
    """
    The ML-DSA-44 and Ed25519 private keys used to sign the same message.
    """

    _ml: mldsa.MLDSA44PrivateKey
    _ed: ed25519.Ed25519PrivateKey

    @classmethod
    def generate(cls) -> PrivateKey:
        """
        Generate independent private keys for the two signature algorithms.
        """
        return cls(
            mldsa.MLDSA44PrivateKey.generate(), ed25519.Ed25519PrivateKey.generate()
        )

    @classmethod
    def fromBytes(cls, data: bytes) -> PrivateKey:
        """
        Load the two 32-byte seeds, ML-DSA-44 first.
        """
        return cls(
            mldsa.MLDSA44PrivateKey.from_seed_bytes(data[:32]),
            ed25519.Ed25519PrivateKey.from_private_bytes(data[32:]),
        )

    def privateBytes(self) -> bytes:
        """
        Return the ML-DSA-44 seed followed by the Ed25519 seed.
        """
        return self._ml.private_bytes_raw() + self._ed.private_bytes_raw()

    # Key.public() expects cryptography's public_key() method on every private key.
    def public_key(self) -> PublicKey:
        """
        Return the public key for this composite identity.
        """
        return PublicKey(self._ml.public_key(), self._ed.public_key())

    def sign(self, data: bytes) -> bytes:
        """
        Return the ML-DSA-44 signature followed by the Ed25519 signature.
        """
        message = _message(_COMPSIG_MLDSA44_ED25519_SHA512, data)
        return self._ml.sign(message, _COMPSIG_MLDSA44_ED25519_SHA512) + self._ed.sign(
            message
        )
