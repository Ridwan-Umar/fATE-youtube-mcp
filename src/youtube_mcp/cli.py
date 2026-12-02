"""``youtube-mcp-auth``: authorise, inspect and disconnect accounts from a terminal.

    youtube-mcp-auth login <account> [--write]
    youtube-mcp-auth status [<account>]
    youtube-mcp-auth logout <account> [--keep-remote]

Output never includes token content.
"""

import argparse
import sys

from youtube_mcp.errors import YouTubeMcpError
from youtube_mcp.infrastructure.auth import Access
from youtube_mcp.runtime import Settings, build_runtime

LOCAL_DELETION_NOTE = (
    "Only data stored on this computer was deleted. Playlists, likes, subscriptions and "
    "anything else in the YouTube account are unchanged; manage them on YouTube. "
    "Remove the app's access at https://myaccount.google.com/permissions."
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="youtube-mcp-auth")
    commands = parser.add_subparsers(dest="command", required=True)
    login = commands.add_parser("login", help="run the consent flow in a browser")
    login.add_argument("account")
    login.add_argument("--write", action="store_true", help="also allow playlist creation")
    status = commands.add_parser("status", help="show access state without network calls")
    status.add_argument("account", nargs="?")
    logout = commands.add_parser("logout", help="revoke and delete local data")
    logout.add_argument("account")
    logout.add_argument("--keep-remote", action="store_true", help="skip Google revocation")
    args = parser.parse_args(argv)

    runtime = build_runtime(Settings.from_env())
    try:
        if args.command == "login":
            access = Access.WRITE if args.write else Access.READ
            context = runtime.auth.authorise(args.account, access)
            print(f"{context.account_id}: {context.access_state.value}")
            return 0 if context.access_state.value == "authorised" else 1
        if args.command == "status":
            accounts = [args.account] if args.account else runtime.auth.tokens.accounts()
            for account_id in accounts:
                context = runtime.auth.account_context(account_id)
                granted = ", ".join(
                    sorted(a.value for a in runtime.auth.granted_access(account_id))
                )
                print(f"{account_id}: {context.access_state.value} [{granted or 'none'}]")
            if not accounts:
                print("No accounts are stored.")
            return 0
        report = runtime.disconnect(args.account, revoke_remote=not args.keep_remote)
        print(report.model_dump_json(indent=2))
        # NFR-S3: local deletion is not deletion of anything held by YouTube.
        print(LOCAL_DELETION_NOTE, file=sys.stderr)
        return 0 if report.verified else 1
    except YouTubeMcpError as error:
        print(
            f"{error.info.category.value}: {error.info.message} {error.info.recovery}",
            file=sys.stderr,
        )
        return 2
    finally:
        runtime.close()


if __name__ == "__main__":
    sys.exit(main())
