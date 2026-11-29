"""MCP resources: guidance, quota status, skills and account-scoped proposals."""

import json
from datetime import UTC, datetime

import anyio
import pytest
from mcp import Client

from youtube_mcp.infrastructure.quota import YOUTUBE_UNIT_COSTS, QuotaLedger
from youtube_mcp.models import AccessState, AccountContext, Availability, LiveStatus, Video
from youtube_mcp.playlists.constraints import PlaylistConstraints
from youtube_mcp.playlists.proposals import ProposalStore
from youtube_mcp.playlists.selection import select_playlist
from youtube_mcp.resources import (
    GUIDE_URI,
    PROPOSALS_URI,
    QUOTA_URI,
    SKILLS_URI,
    list_skills,
    register_core_resources,
    register_proposal_resources,
)
from youtube_mcp.server import create_server

ALICE = AccountContext(account_id="alice", access_state=AccessState.AUTHORISED)
BOB = AccountContext(account_id="bob", access_state=AccessState.AUTHORISED)
NOW = datetime(2026, 11, 29, 20, tzinfo=UTC)


def read(server, uri):
    async def go():
        async with Client(server) as client:
            result = await client.read_resource(uri)
            return result.contents[0].text

    return anyio.run(go)


def listing(server):
    async def go():
        async with Client(server) as client:
            resources = {str(r.uri) for r in (await client.list_resources()).resources}
            templates = {
                t.uri_template for t in (await client.list_resource_templates()).resource_templates
            }
            tools = (await client.list_tools()).tools
            return resources, templates, tools

    return anyio.run(go)


def core_server(tmp_path, ledger=None):
    skills = tmp_path / "skills"
    (skills / "local-check").mkdir(parents=True)
    (skills / "local-check" / "SKILL.md").write_text(
        "---\nname: local-check\ndescription: Build, test and start the server.\n---\n# Body\n"
    )
    (skills / "empty").mkdir()
    return create_server(
        resources=[
            lambda s: register_core_resources(s, ledger=ledger, skills_dir=skills),
        ]
    )


def test_core_resources_are_listed_and_add_no_tools(tmp_path):
    resources, _, tools = listing(core_server(tmp_path))
    assert {GUIDE_URI, QUOTA_URI, SKILLS_URI} <= resources
    assert tools == []


def test_usage_guide_warns_about_untrusted_metadata(tmp_path):
    text = read(core_server(tmp_path), GUIDE_URI)
    assert "untrusted" in text and "confirm" in text


def test_quota_status(tmp_path):
    ledger = QuotaLedger(YOUTUBE_UNIT_COSTS, budget_units=500, clock=lambda: NOW)
    with ledger.reserve(None, {"get_videos": 3}) as reservation:
        reservation.charge("get_videos")
    body = json.loads(read(core_server(tmp_path, ledger), QUOTA_URI))
    assert body["units"]["spent_units"] == 1
    assert body["units"]["available_units"] == 499
    assert body["units"]["quota_day"] == "2026-11-29"


def test_quota_status_without_ledger_is_a_defined_error(tmp_path):
    body = json.loads(read(core_server(tmp_path), QUOTA_URI))
    assert body["error"]["category"] == "insufficient_data"


def test_skill_listing_reads_frontmatter(tmp_path):
    body = json.loads(read(core_server(tmp_path), SKILLS_URI))
    assert body["skills"] == [
        {
            "folder": "local-check",
            "name": "local-check",
            "description": "Build, test and start the server.",
            "path": "skills/local-check/SKILL.md",
        }
    ]


def test_repository_skills_folder_is_readable():
    assert isinstance(list_skills(), list)


def test_playlist_skill_has_valid_mcp_resource_metadata():
    matches = [skill for skill in list_skills() if skill["folder"] == "video-to-playlist"]
    assert matches == [
        {
            "folder": "video-to-playlist",
            "name": "video-to-playlist",
            "description": (
                "Build a metadata-based playlist proposal; create it only through a verified "
                "human approval client."
            ),
            "path": "skills/video-to-playlist/SKILL.md",
        }
    ]


# Proposals


def selection():
    """A real preview from Aditya's selector, as the proposal tests build it."""
    video = Video(
        id="one",
        title="Python loops",
        channel_id="channel",
        channel_name="Fixture channel",
        duration_seconds=1200,
        declared_audio_language="en-US",
        availability=Availability.AVAILABLE,
        live_status=LiveStatus.NOT_LIVE,
    )
    constraints = PlaylistConstraints(
        topic="python", max_total_seconds=2400, max_video_seconds=1200, audio_language="en"
    )
    return select_playlist(constraints, [video])


@pytest.fixture
def store(tmp_path):
    with ProposalStore(tmp_path / "proposals.sqlite3") as proposals:
        yield proposals


def proposal_server(store, active):
    return create_server(resources=[lambda s: register_proposal_resources(s, store, active)])


def test_proposals_are_read_for_the_server_side_account_only(store):
    mine = store.create(ALICE, selection(), title="Alice mix")
    theirs = store.create(BOB, selection(), title="Bob mix")
    server = proposal_server(store, lambda: ALICE)

    body = json.loads(read(server, PROPOSALS_URI))
    assert [p["proposal_id"] for p in body["proposals"]] == [mine.proposal_id]
    assert body["proposals"][0]["write_marker"] == mine.write_marker
    assert body["proposals"][0]["confirmation"] == "not_recorded"

    one = json.loads(read(server, f"youtube://proposals/{mine.proposal_id}"))
    assert one["version"] == 1 and one["provider_description"] == mine.provider_description

    # Bob's proposal looks exactly like a missing one.
    other = json.loads(read(server, f"youtube://proposals/{theirs.proposal_id}"))
    missing = json.loads(read(server, "youtube://proposals/does-not-exist"))
    assert other == missing
    assert other["error"]["category"] == "unavailable_item"


def test_current_version_follows_revision_and_cancellation(store):
    created = store.create(ALICE, selection(), title="Mix")
    store.revise(ALICE, created.proposal_id, expected_version=1, title="Mix 2")
    server = proposal_server(store, lambda: ALICE)
    body = json.loads(read(server, f"youtube://proposals/{created.proposal_id}"))
    assert (body["version"], body["title"], body["state"]) == (2, "Mix 2", "ready")

    store.cancel(ALICE, created.proposal_id, expected_version=2)
    body = json.loads(read(server, f"youtube://proposals/{created.proposal_id}"))
    assert (body["version"], body["state"]) == (3, "cancelled")


@pytest.mark.parametrize(
    "active",
    [
        lambda: None,
        lambda: AccountContext(account_id="alice", access_state=AccessState.EXPIRED),
    ],
)
def test_proposals_need_an_authorised_active_account(store, active):
    server = proposal_server(store, active)
    body = json.loads(read(server, PROPOSALS_URI))
    assert body["error"]["category"] == "authorisation_required"


def test_proposal_resources_are_read_only_and_take_no_account(store):
    resources, templates, tools = listing(proposal_server(store, lambda: ALICE))
    assert PROPOSALS_URI in resources
    assert templates == {"youtube://proposals/{proposal_id}"}
    assert tools == []
