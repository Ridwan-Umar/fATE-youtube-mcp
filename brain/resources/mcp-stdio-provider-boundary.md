---
title: MCP stdio transport and the provider boundary
author: Kkshiteej (with AI assistance)
date: 2026-11-29
type: research
source:
  - https://modelcontextprotocol.io/specification/2025-11-25/basic/transports
  - https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle
related_requirements: [AT-07, AT-10, SK-4]
---

# MCP stdio transport and the provider boundary

The stdio transport makes standard output a protocol-only channel. The specification says
the server "MUST NOT write anything to its `stdout` that is not a valid MCP message", and
that it "MAY write UTF-8 strings to its standard error" for logging. Messages are
newline-delimited and "MUST NOT contain embedded newlines".
[Transports](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports)

The lifecycle page fixes the handshake and shutdown. The client sends `initialize` (protocol
version, capabilities, client information) and, after a successful response, MUST send
`notifications/initialized`. For stdio shutdown the client SHOULD close the server's input
stream, wait, then send SIGTERM and finally SIGKILL if the server does not exit.
[Lifecycle](https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle)

## Project decisions

- `server.main` logs to standard error only; a stray `print` would corrupt the session.
  `local-check` treats any non-JSON line on standard output as a failure.
- `local-check` owns the server process and follows the shutdown order above. It reports
  whether the process exited on stdin close, was terminated, or had to be killed, so
  "stops its process" is checked rather than assumed.
- Only `providers/` talks to Google. Feature modules receive a provider object, and
  `create_server` registers feature adapters without containing their logic. This is the
  boundary recorded in [ADR-001](../../docs/adr/001-provider-boundary.md).

Checked locally on 29 November 2026: with mcp 2.3.0 the server answered `initialize` with
protocol version 2025-11-25 and exited with code 0 when its standard input closed. That is
fixture evidence from one Windows machine, not a check of any particular desktop client.
Related: [[oauth-scopes-and-revocation]], [[youtube-quota-and-cache-policy]].
