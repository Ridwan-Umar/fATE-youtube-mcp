---
title: MCP protocol errors and tool execution failures
author: Ridwan Umar (with AI assistance)
date: 2026-11-30
type: research
source:
  - https://modelcontextprotocol.io/specification/2025-11-25/server/tools
related_requirements: [FR-1, FR-3, FR-5]
accessed: 2026-11-30
source_publisher: Model Context Protocol
ingestion_run: ING-2026-11-30-09
---

# MCP protocol errors and tool execution failures

**Question/context:** How does MCP distinguish a failed operation from an invalid protocol request?

**Provenance:** Read the official web reference, section "Error Handling",
on 30 November 2026. Original publication date not established.

## Source findings

The specification separates JSON-RPC protocol errors from tool execution failures. Unknown tools and malformed requests are protocol-level cases; execution failures can return a tool result with `isError: true` and actionable feedback.
[Official reference](https://modelcontextprotocol.io/specification/2025-11-25/server/tools)

## Project implications and limits

Design implication: review adapters at the MCP boundary as well as their service return values. A readable business-error message alone does not prove correct protocol signalling. This note is guidance for review, not a claim that every adapter error path has been independently audited here.

## Connections

[[mcp-stdio-provider-boundary]] covers the transport and shared service boundary.

