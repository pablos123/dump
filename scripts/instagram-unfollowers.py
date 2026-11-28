#!/usr/bin/env python3
"""List Instagram users who do not follow you back (optionally unfollow them).

Setup with uv:
    uv venv .venv-ig
    uv pip install --python .venv-ig/bin/python instagrapi

Run from the directory containing this script:
    .venv-ig/bin/python ig_un.py 'SESSIONID'                 # list only
    .venv-ig/bin/python ig_un.py 'SESSIONID' --unfollow      # confirm one by one
    .venv-ig/bin/python ig_un.py 'SESSIONID' --unfollow-all  # no prompts

To keep the session ID out of shell history, export IG_SESSIONID='SESSIONID'
and omit the positional argument.
"""

import argparse
import os
import sys
import time
from pathlib import Path

from instagrapi import Client

DELAY_BETWEEN_UNFOLLOWS = 2  # seconds; be gentle with Instagram's rate limits


def load_blacklist():
    """Read usernames to ignore from ~/.instagram_unfollowers_blacklist."""
    path = Path.home() / ".instagram_unfollowers_blacklist"
    blacklist = set()
    if path.is_file():
        with path.open() as fh:
            for line in fh:
                username = line.strip()
                if username:
                    blacklist.add(username)
    return blacklist


def parse_args():
    parser = argparse.ArgumentParser(
        description="List Instagram accounts that do not follow you back."
    )
    parser.add_argument(
        "sessionid",
        nargs="?",
        default=os.getenv("IG_SESSIONID"),
        help="Instagram sessionid cookie value (or set the IG_SESSIONID env var)",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "-u",
        "--unfollow",
        action="store_true",
        help="review each account one by one and confirm before unfollowing",
    )
    mode.add_argument(
        "-y",
        "--unfollow-all",
        action="store_true",
        help="unfollow every account without asking (no prompts)",
    )
    return parser.parse_args()


def ask_unfollow(index, total, link):
    """Return True to unfollow, False to skip, None to stop, or 'all'."""
    print(f"\n[{index}/{total}] {link}")
    while True:
        try:
            choice = input("Unfollow? [y/N/a=all/q=quit]: ").strip().lower()
        except EOFError:
            print()
            return None
        if choice in ("", "n", "no"):
            print("Skipped.")
            return False
        if choice in ("y", "yes"):
            return True
        if choice in ("a", "all"):
            print("Unfollowing all remaining accounts...")
            return "all"
        if choice in ("q", "quit", "exit"):
            print("Stopped.")
            return None
        print("Please answer y, n, a, or q.")


def main():
    args = parse_args()
    if not args.sessionid:
        print("Pass the session ID, or set IG_SESSIONID.")
        print("Get it with: F12 -> Application -> Storage -> Cookies -> sessionid")
        return 1

    cl = Client()
    cl.delay_range = [1, 3]

    if not cl.login_by_sessionid(args.sessionid):
        print("Login failed. Check that your sessionid cookie is still valid.")
        return 1

    blacklist = load_blacklist()

    print("Obtaining following...")
    following = {}
    for usershort in (cl.user_following(str(cl.user_id)) or {}).values():
        username = str(usershort.username)
        if username not in blacklist:
            following[username] = usershort.pk

    print("Obtaining followers...")
    followers = set()
    for usershort in (cl.user_followers(str(cl.user_id)) or {}).values():
        username = str(usershort.username)
        if username not in blacklist:
            followers.add(username)

    unfollowers = sorted(
        ((username, pk) for username, pk in following.items() if username not in followers),
        key=lambda item: item[0].lower(),
    )

    print(f"Found {len(unfollowers)} account(s) that do not follow you back.")

    if not args.unfollow and not args.unfollow_all:
        for username, _ in unfollowers:
            print(f"https://www.instagram.com/{username}/")
        print("\nTip: use --unfollow to review them one by one, or --unfollow-all.")
        return 0

    if not unfollowers:
        print("Nothing to do.")
        return 0

    unfollow_all = args.unfollow_all
    unfollowed_count = 0
    failed_count = 0

    for index, (username, pk) in enumerate(unfollowers, 1):
        link = f"https://www.instagram.com/{username}/"

        if not unfollow_all:
            choice = ask_unfollow(index, len(unfollowers), link)
            if choice is None:
                break
            if choice == "all":
                unfollow_all = True
            elif not choice:
                continue
        else:
            print(f"\n[{index}/{len(unfollowers)}] {link}")

        try:
            ok = cl.user_unfollow(str(pk))
        except Exception as exc:
            print(f"Error unfollowing {username}: {exc}")
            failed_count += 1
        else:
            if ok:
                print(f"Unfollowed {username}.")
                unfollowed_count += 1
            else:
                print(f"Instagram did not confirm the unfollow for {username}.")
                failed_count += 1

        if index < len(unfollowers):
            time.sleep(DELAY_BETWEEN_UNFOLLOWS)

    print(f"\nDone. Unfollowed: {unfollowed_count}, failed: {failed_count}.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        sys.exit(130)
