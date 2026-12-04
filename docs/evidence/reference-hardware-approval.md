# Approved reference hardware — 16 GB

- Recorded: 4 December 2026.
- Approval basis: Ridwan reported in the project chat that the TA approved using
  his 16 GB machine, then instructed the project to use it instead.
- Scope: replace the 8 GB reference-hardware condition in SRS section 2.4 and
  NFR-P1 with this 16 GB reference machine for the submission. Timing thresholds,
  sample count, fixed fixtures, warm-ups and concurrency remain unchanged.
- Approved machine: Intel Core i7-13650HX, nominal 16 GB RAM, Windows 11 build
  26200, Python 3.12.16. CIM reported 16,849,256,448 bytes of installed memory.

The [4 December measurement record](ridwan-performance-2026-12-04.json) already
uses that machine: five warm-ups, 100 measured runs, 100 preloaded candidates and
one request at a time. All 100 ranking runs finished within two seconds (p95
0.006187 s); all 100 validation/quota runs finished within 0.5 seconds (p95
0.0000415 s). **NFR-P1 timing and approved reference-hardware criteria are met.**

This record documents the exception to the original SRS; it does not claim an
8 GB test occurred. Approval attribution is Ridwan's report of the TA's decision;
no separate written approval or TA identity was supplied. The measured values
are unchanged. Network/client latency remains separately documented in the
[2 December live evidence](live-public-2026-12-02.md).

Human evaluation, selected-client demonstration and other team acceptance items
remain tracked in the [current handoff](../workflow-session-14-handoff-kkshiteej.md).
