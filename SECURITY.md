# Security

BLACKBOX runs locally and never calls an external service (see "The engine cannot read the answers" in the README). The demo app in `sut/` is **deliberately vulnerable** (stored XSS, IDOR…): never expose it to a network.

To report a vulnerability in the engine itself, please use GitHub's private reporting: **Security › Report a vulnerability** on this repository. Please do not open a public issue.
