# Copyright (c) Twisted Matrix Laboratories.
# See LICENSE for details.

"""
Unit tests for ssh/factory.py.

We have integration and end to end tests as part of transport and general SSH tests.
"""

from __future__ import annotations

from twisted.python.reflect import requireModule
from twisted.trial.unittest import TestCase

cryptography = requireModule("cryptography")

dependencySkip: str | None
if cryptography:
    dependencySkip = None

    from twisted.conch import error
    from twisted.conch.ssh import keys
    from twisted.conch.ssh.factory import SSHFactory
else:
    dependencySkip = "can't run without cryptography"


class SSHFactoryTests(TestCase):
    """
    Base class for transport test cases.
    """

    skip = dependencySkip

    def test_startFactoryPrimesAlreadyDefined(self) -> None:
        """
        It will keep primes that are already defined on the instance.
        """

        class SSHFactoryWithPrimes(SSHFactory):
            primes = {2048: [(2, 123456789)]}

            def getPrivateKeys(self) -> dict[bytes, keys.Key]:
                return {b"ssh-rsa": keys.Key(None)}

        factory = SSHFactoryWithPrimes()
        factory.startFactory()
        self.assertEqual(factory.primes, {2048: [(2, 123456789)]})

    def test_startFactoryEmptyPrivateKeys(self) -> None:
        """
        It will fail to start without private keys.
        """

        class SSHFactoryWithoutKeys(SSHFactory):
            def getPrivateKeys(self) -> dict[bytes, keys.Key]:
                return {}

        factory = SSHFactoryWithoutKeys()
        result = self.assertRaises(error.ConchError, factory.startFactory)
        self.assertEqual(result.args[0], "no host keys, failing")
