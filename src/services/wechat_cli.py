"""Manage the iLink account and preview or test WeChat delivery."""

import argparse
import asyncio
import io
import sys
from datetime import datetime, timezone
from getpass import getpass
from urllib.parse import urlsplit

from dotenv import load_dotenv
from rich.console import Console
from rich.panel import Panel
from rich.text import Text

from ..ai.localization import get_labels
from ..cli.arguments import add_data_dir_arguments, add_log_level_argument
from ..cli.icons import get_icons
from ..cli.logging import configure_logging
from ..models import WeChatConfig
from ..storage.manager import ConfigError, StorageManager
from .wechat import (
    CONTEXT_MESSAGE_BUDGET,
    ILINK_BASE_URL,
    LONG_POLL_TIMEOUT,
    SESSION_FILE,
    ILinkClient,
    ILinkError,
    WeChatNotifier,
    WeChatSession,
    plan_chunks,
)

console = Console(stderr=True)
QR_LOGIN_TIMEOUT = 480.0
MAX_QR_REFRESHES = 3
FIRST_MESSAGE_WAIT = 300.0


def _render_qr(content: str) -> None:
    import qrcode

    qr = qrcode.QRCode(border=2)
    qr.add_data(content)
    output = io.StringIO()
    qr.print_ascii(out=output, invert=True)
    console.print(output.getvalue(), markup=False, soft_wrap=True, end="")


def _login_origin(host: str) -> str:
    address = urlsplit(host if "://" in host else "https://" + host)
    if (address.scheme != "https" or not address.hostname or address.username is not None
            or address.path.strip("/") or address.query or address.fragment):
        raise ValueError("Invalid iLink login host")
    return f"https://{address.netloc}"


async def _wait_for_login(
    client: ILinkClient, local_tokens: list[str], *, render_qr=None, request_code=None,
) -> dict | None:
    """Each replacement QR starts a new challenge with its own host and code."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + QR_LOGIN_TIMEOUT
    display = render_qr or _render_qr
    for _ in range(MAX_QR_REFRESHES + 1):
        if loop.time() >= deadline:
            break
        challenge = await client.get_bot_qrcode(local_tokens)
        image = challenge.get("qrcode_img_content")
        ticket = challenge.get("qrcode")
        if not ticket or not image:
            raise ValueError("WeChat did not return a login QR code")
        console.print("Scan the QR code in WeChat and approve the login.")
        display(image)
        origin = ILINK_BASE_URL
        verification = None
        scanned = False
        while loop.time() < deadline:
            reply = await client.get_qrcode_status(ticket, verify_code=verification, base_url=origin)
            match reply.get("status"):
                case "confirmed":
                    return reply
                case "expired":
                    break
                case "verify_code_blocked":
                    console.print("WeChat blocked further verification attempts.", style="red")
                    return None
                case "scaned_but_redirect" if reply.get("redirect_host"):
                    origin = _login_origin(reply["redirect_host"])
                case "scaned" if not scanned:
                    scanned = True
                    console.print("Scanned. Confirm on your phone.")
                case "need_verifycode":
                    if request_code is not None:
                        value = await request_code()
                    else:
                        prompt = getpass if sys.stdin.isatty() else input
                        value = prompt("WeChat verification code: ")
                    verification = (value or "").strip() or None
            await asyncio.sleep(1)
    return None


def _stop(message: str) -> None:
    console.print(Text(message, style="red"))
    raise SystemExit(1)


async def _run_login(config: WeChatConfig, storage: StorageManager, force: bool) -> None:
    existing = None if force else WeChatSession.load(storage.data_dir / SESSION_FILE)
    if existing and existing.ready:
        console.print("Connected. Use login --force to replace this session.")
        return

    reply = await _wait_for_login(ILinkClient(), [existing.bot_token] if existing else [])
    if not reply or not reply.get("bot_token"):
        _stop("WeChat login was not completed. Run 'newsradar-wechat login' to retry.")

    session = WeChatSession(
        bot_token=reply["bot_token"],
        bot_id=reply.get("ilink_bot_id") or "",
        user_id=reply.get("ilink_user_id") or "",
        base_url=_login_origin(reply.get("baseurl") or ILINK_BASE_URL),
        logged_in_at=datetime.now(timezone.utc).isoformat(),
    )
    session.save(storage.data_dir / SESSION_FILE)
    console.print("Signed in. Send the bot a message in WeChat to enable replies.")
    notifier = WeChatNotifier(config, storage, console=console)
    loop = asyncio.get_running_loop()
    deadline = loop.time() + FIRST_MESSAGE_WAIT
    while (left := deadline - loop.time()) > 0:
        try:
            await notifier.refresh_context(timeout=min(left, LONG_POLL_TIMEOUT))
        except ILinkError as exc:
            if not exc.session_timeout:
                raise
            console.print(exc.hint(), style="yellow", markup=False)
            break
        if notifier.session and notifier.session.ready:
            console.print("Connected. WeChat can now receive briefings.", style="green")
            return
        await asyncio.sleep(1)
    console.print("Session saved. Message the bot and run 'newsradar-wechat status --refresh'.")


async def _run_status(config: WeChatConfig, storage: StorageManager, refresh: bool) -> None:
    notifier = WeChatNotifier(config, storage, console=console)
    if not notifier.session:
        _stop("Run 'newsradar-wechat login' to connect WeChat.")
    if refresh:
        try:
            await notifier.refresh_context()
        except ILinkError as exc:
            if not exc.session_timeout:
                raise
            console.print(exc.hint(), style="yellow", markup=False)

    session = notifier.session
    console.print(Text(
        f"Session file: {notifier.session_path}\n"
        f"Enabled: {config.enabled}\n"
        f"User: {session.user_id or 'unbound'}\n"
        f"Context: {session.context_updated_at or ('available' if session.ready else 'missing')}\n"
        f"Replies left: {session.remaining_budget}/{CONTEXT_MESSAGE_BUDGET} (estimated)"
    ))
    if session.ready:
        console.print("Ready to deliver.", style="green")
    else:
        console.print("Send the bot a message, then run 'newsradar-wechat status --refresh'.")


async def _run_test(
    config: WeChatConfig, storage: StorageManager, lang: str, dry_run: bool, icons=None,
) -> None:
    if config.languages and lang not in config.languages:
        console.print(Text(f"Language '{lang}' is filtered out by wechat.languages."))
        return
    sample = get_labels(lang)["wechat_test_message"]
    if dry_run:
        for index, part in enumerate(plan_chunks(sample, config.chunk_size, lang), start=1):
            console.print(Panel(Text(part), title=f"Message {index}", border_style="green"))
        console.print("Preview complete. No message was sent.")
        return
    if not config.enabled:
        _stop("Enable wechat.enabled before sending a test message.")
    notifier = WeChatNotifier(config, storage, console=console, icons=icons)
    if not (await notifier.send_daily_summary(sample, lang)).sent:
        raise SystemExit(1)


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="newsradar-wechat", description=__doc__)
    add_data_dir_arguments(parser)
    add_log_level_argument(parser)
    commands = parser.add_subparsers(dest="action", required=True)
    login = commands.add_parser("login", help="Authorize the bot in WeChat")
    login.add_argument("--force", action="store_true", help="Start with a new login")
    status = commands.add_parser("status", help="Inspect the saved session")
    status.add_argument("--refresh", action="store_true", help="Check for a message from the user")
    test = commands.add_parser("test", help="Preview or send a sample briefing")
    test.add_argument("--lang", help="Language code, defaulting to the first AI language")
    test.add_argument("--dry-run", action="store_true", help="Render locally without contacting WeChat")
    return parser.parse_args()


def main() -> None:
    options = _arguments()
    try:
        configure_logging(console, level=options.log_level)
        load_dotenv()
        storage = StorageManager(data_dir=options.data_dir, config_path=options.config)
        settings = storage.load_config()
        config = settings.wechat or WeChatConfig()
        match options.action:
            case "status":
                task = _run_status(config, storage, options.refresh)
            case "login":
                task = _run_login(config, storage, options.force)
            case "test":
                language = options.lang or next(iter(settings.ai.languages), "zh")
                task = _run_test(config, storage, language, options.dry_run, get_icons(settings.display.icon_style))
        asyncio.run(task)
    except KeyboardInterrupt:
        raise SystemExit(130) from None
    except ConfigError as exc:
        _stop(f"Error loading configuration: {exc}")
    except ILinkError as exc:
        _stop(exc.hint())
    except Exception as exc:
        _stop(f"WeChat {options.action} failed ({type(exc).__name__}). Check your session and connection.")


if __name__ == "__main__":
    main()
