---
title: Resource availability does not prove client context inclusion
author: Ridwan Umar (with AI assistance)
date: 2026-11-30
type: research
source:
  - https://modelcontextprotocol.io/specification/2025-11-25/server/resources
related_requirements: [SK-3, SK-4, SK-5]
accessed: 2026-11-30
source_publisher: Model Context Protocol
ingestion_run: ING-2026-11-30-10
---

# Resource availability does not prove client context inclusion

**Question/context:** Does exposing a resource guarantee that the client automatically reads it?

**Provenance:** Read the official web reference, section "User Interaction Model; Capabilities; Reading Resources",
on 30 November 2026. Original publication date not established.

## Source findings

MCP resources expose URI-identified context. The host application decides how to incorporate that context. Resource subscription and list-change capabilities are optional; clients retrieve content using `resources/read`.
[Official reference](https://modelcontextprotocol.io/specification/2025-11-25/server/resources)

## Project implications and limits

Project implication: a successful resource read is useful protocol evidence, but the final demo must still show how the selected client obtains the intended context. Do not treat an advertised guide or proposal as proof that a human saw it or approved it.

## Connections

[[mcp-human-confirmation]] documents the separate human-confirmation gate.

