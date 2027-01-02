# Report a security issue

[//]: # (ATTENTION: This is the .MD version of docs/security.rst. Any changes should also be made in the RST version.)

We take security very seriously.
Your input and feedback on our security
is always appreciated.

**We don't use CVSS scores.**
Severity in general is hard to be defined for a library, because application might not use the affected code, or use the code in a way that mitigates the issue.
We will evaluate the severity and will select between low, medium, high and critical.

For DoS (Denial of Service) issues check the dedicated section below.

You can send urgent or sensitive reports via [GitHub Security Advisory](https://github.com/twisted/twisted/security/advisories/new).

Twisted is an all volunteer project and there may be some delay before
we can respond.

Feel free to follow up if you think an unreasonable amount of time has
elapsed without a response!

All releases, including security releases, are announced on the mailing
list. Consider subscribing to receive notification about the
availability of a security fix.

# Denial of service (DoS) as security issues

There is no expectation that Twisted will be able to run a single-threaded event loop uninterrupted if an attacker is flooding it.
Any DoS protection should be implemented outside of the Twisted loop,
or even outside of the Twisted application.

We do want to fix DoS issues and implement measures to increase the attackers' cost.
Handling them as security advisories and developing a fix under an embargo doesn't make much sense.

For DoS issues, please report them to the [Twisted GitHub Issues tracker](https://github.com/twisted/twisted/issues/new?template=denial-of-service.md) and we will work on a fix via the public GitHub Pull Request process.
This will allow us to run the automated tests.

Unauthenticated remote memory-exhaustion denial of service attacks should also be reported via GitHub Issues.

# Security Procedure for Developers

The goal of the normal Twisted development procedure is to make all
steps transparent and record all information at all times in a public
location - either the issue tracker or a branch.

The goal of the security variation of the Twisted development procedure
is to keep track of progress resolving security issues while minimizing
the window of time where information useful to attackers is available
before a fix for the issue is available to Twisted users.

This process is intended as a helpful recommendation. Elements of it may
be followed more or less strictly depending on the severity of the issue
in question:

1.  Begin by filing a ticket which does not describe the issue and
    simply says 'security issue, description pending' and has the
    'security' keyword.
2.  Create a security advisory in GitHub using the [GitHub
    UI](https://github.com/twisted/twisted/security/advisories/new).
    This will trigger the creation of a private repository that can be
    use for developing a patch. This automatically created private
    repository is also used to review the PR in private.
3.  Make the required changes to fix the security issue in the new
    private repository.
4.  Create a new PR using the GitHub security advisory UI. This will
    generate a private PR. Request the review and get the approval for
    the PR. Don't merge the PR after approval. In the PR description
    define the desired merge commit message. The PR will be merged by
    the release manager at the same time with the first release
    candidate.
5.  Automated notifications for the private repository and private PR
    are limited. Try to communicate over IRC, gitter or other means to
    find a person to review the new PR. Coordinate with the release
    manager. More info about the release process can be found on the
    [release process](docs/development/release-process.rst) dedicated page.
6.  We are not aware of a way to securely transmit our code to our
    public continuous integration systems. Reviewers should manually run
    the automated tests on their local forks of the new private
    repository.

Aside from hiding the details of the issue while development is ongoing,
all of the normal policies apply. Security fixes require unit tests,
code review, etc.
