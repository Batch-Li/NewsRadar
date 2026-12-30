"""Account and model commands for the newsradar-chatgpt entry point."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys

from ..ai.chatgpt_auth import MANAGE_USAGE_URL, ChatGPTAuth
from ..models import AIConfig, AIProvider


def _arguments() -> argparse.Namespace:
    root = argparse.ArgumentParser(
        prog="newsradar-chatgpt", description="Manage NewsRadar access to a ChatGPT plan."
    )
    commands = root.add_subparsers(dest="command", required=True)
    commands.add_parser("init", help="Create or display this installation's host ID")
    commands.add_parser("accounts", help="Show saved registrations")
    select = commands.add_parser("select", help="Set the default registration")
    select.add_argument("account", help="Client ID from accounts")

    login = commands.add_parser("login", help="Authorize NewsRadar in the browser")
    login.add_argument("--account", help="Client ID to reconnect")
    login.add_argument("--new-account", action="store_true", help="Start a separate registration")
    login.add_argument("--enable-plan", action="store_true", help="Request plan usage permission")
    login.add_argument("--no-browser", action="store_true", help="Print the link for manual sign-in")

    for verb, description in (
        ("status", "Show connection and plan permission"),
        ("logout", "Revoke the selected session and clear local credentials"),
        ("models", "List models available to the selected account"),
        ("check", "Verify access with a small inference request"),
    ):
        cmd = commands.add_parser(verb, help=description)
        cmd.add_argument("--account", help="Client ID to use instead of the active account")
        if verb == "check":
            cmd.add_argument("--model", required=True, help="Model slug shown by models")
    return root.parse_args()


async def _check(auth: ChatGPTAuth, args: argparse.Namespace) -> None:
    from ..ai.chatgpt import ChatGPTClient

    settings = AIConfig(
        provider=AIProvider.OPENAI_CHATGPT, model=args.model, chatgpt_account=args.account
    )
    provider = ChatGPTClient(settings, auth=auth)
    try:
        output = await provider.complete(
            'Return only this JSON object, with no commentary: {"ok": true}.',
            "Test the connection.",
        )
        try:
            result = json.loads(output)
        except ValueError:
            result = None
        if not isinstance(result, dict) or set(result) != {"ok"} or result["ok"] is not True:
            raise RuntimeError("The ChatGPT check did not return the expected JSON object.")
    finally:
        await provider.client.close()
    print("ChatGPT plan usage verified. The model returned valid JSON.")


def _display(data: object) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))


def _run(args: argparse.Namespace, auth: ChatGPTAuth) -> None:
    match args.command:
        case "init":
            _display(auth.initialize())
        case "accounts":
            _display(auth.accounts())
        case "select":
            auth.select(args.account)
            print("Active account updated. Run newsradar-chatgpt models to refresh the model list.")
        case "models":
            _display(auth.models(args.account))
        case "check":
            asyncio.run(_check(auth, args))
        case "logout":
            confirmed = auth.sign_out(args.account)
            print("Signed out locally.")
            if not confirmed:
                print(f"Remote revocation was not confirmed. Review app access at {MANAGE_USAGE_URL}")
        case "login" | "status":
            if args.command == "login":
                print("Continue with ChatGPT in your browser.")
                options = {"open_browser": lambda _: False} if args.no_browser else {}
                info = auth.sign_in(
                    args.account, new_account=args.new_account, enable_plan=args.enable_plan, **options
                )
            else:
                info = auth.status(args.account)
            _display(info)
            if info.get("connected") and not info.get("plan_usage"):
                print("Enable plan usage with newsradar-chatgpt login --enable-plan.")
            print(f"Manage usage: {MANAGE_USAGE_URL}")


def main() -> None:
    args = _arguments()
    try:
        _run(args, ChatGPTAuth())
    except (ValueError, RuntimeError, OSError) as error:
        print(f"ChatGPT: {error}", file=sys.stderr)
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
