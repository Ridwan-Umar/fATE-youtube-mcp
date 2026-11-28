---
title: MCP elicitation and playlist approval
author: Aditya Mittal
date: 2026-11-28
type: research
source:
  - https://modelcontextprotocol.io/specification/2025-11-25/client/elicitation
  - https://github.com/modelcontextprotocol/python-sdk/blob/main/docs/handlers/elicitation.md
related_requirements: [FR-5.5, FR-5.6, AT-06, NFR-SA1, NFR-S2]
---

# MCP elicitation and playlist approval

MCP elicitation carries a server request for user input through the connected client. The
protocol defines accept, decline and cancel responses. Its security section says that client
implementations choose their own interaction interface. The server therefore needs to select
and test the actual client before calling an elicitation response verified human approval.
[MCP elicitation specification](https://modelcontextprotocol.io/specification/2025-11-25/client/elicitation)

The official Python SDK's elicitation guide says a client can answer through an elicitation
callback and warns that an agent may decide how to handle the request. That callback can
represent a user-facing control, but its existence alone does not show that a human used it.
A server-supplied confirmation form must present the exact account, playlist title, privacy,
items and constraints; missing capability or an untested client must stop the write.
[Python SDK elicitation guide](https://github.com/modelcontextprotocol/python-sdk/blob/main/docs/handlers/elicitation.md)

In the locked project environment, package mcp 2.3.0 exposes Context.elicit. That local API
check establishes availability in the installed package, not behavior in a real desktop
client. The next verification requires a chosen MCP client that visibly renders the exact
proposal and returns explicit user approval. [[playlist-proposal-lifecycle-session]]
