---
title: Declared audio language in playlist selection
author: Aditya Mittal
date: 2026-11-27
type: research
source:
  - https://developers.google.com/youtube/data/reference/rest/v3/videos#snippet.defaultAudioLanguage
  - https://www.rfc-editor.org/rfc/rfc4647.html#section-3.3.1
related_requirements: [FR-5.3, AT-05]
---

# Declared audio language in playlist selection

A translated title can describe a video whose audio is in a different language.
YouTube documents the default audio track's language separately from the title and
description language. For a strict playlist request, use the shared
`Video.declared_audio_language` field. A missing declaration leaves the spoken
language unknown. [YouTube video resource](https://developers.google.com/youtube/data/reference/rest/v3/videos#snippet.defaultAudioLanguage)

RFC 4647 basic filtering compares whole subtags without case sensitivity. Applied to
the supported tags, an `en` request can include a declared `en-US` video. A request
for `en-GB` cannot establish a regional match from `en` or `en-US`. This lets a
user choose how specific the constraint should be. [RFC 4647 §3.3.1](https://www.rfc-editor.org/rfc/rfc4647.html#section-3.3.1)

The playlist fixtures exercise an English title with missing audio language,
indeterminate tags, region-specific requests and unrestricted audio. These checks
verify the selector's use of declarations. Assessing their accuracy would require
independent information about the audio. [Eligibility tests](../../tests/playlists/test_eligibility.py)

The related fixture run is recorded in [[playlist-selection-session]].
