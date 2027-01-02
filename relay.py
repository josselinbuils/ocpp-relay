#!/usr/bin/env python3
"""OCPP relay: charger <-> relay (logs) <-> Wellborne server.

Messages are forwarded unchanged, except the charger's server URL: Wellborne gets
its own address instead of the relay's. Two logs are written to LOG_DIR:
  messages-YYYY-MM-DD.jsonl  every message (idTag and secrets masked)
  events.log                 readable summary: states, starts/stops, commands
"""
import asyncio
import json
import logging
import os
import signal
from datetime import datetime
from pathlib import Path

from websockets.asyncio.client import connect
from websockets.asyncio.server import serve
from websockets.exceptions import ConnectionClosed

UPSTREAM = os.environ.get("UPSTREAM", "ws://charge.wellborneplus.com:80").rstrip("/")
CHARGER_ID = os.environ["CHARGER_ID"]
BASE_PATH = os.environ.get("BASE_PATH", "/ocpp/ws").rstrip("/")
HOST = os.environ.get("HOST", "0.0.0.0")
PORT = int(os.environ.get("PORT", "9000"))
LOG_DIR = Path(os.environ.get("LOG_DIR", "logs"))
MASKED = {"idtag", "parentidtag", "authorizationkey", "password"}

log = logging.getLogger("relay")
current = None  # active charger connection


def mask(value):
    if isinstance(value, dict):
        secret = any(s in str(value.get("key", "")).lower()
                     for s in ("password", "authorizationkey", "authkey"))
        return {k: "***" if k.lower() in MASKED or (secret and k == "value")
                else mask(v) for k, v in value.items()}
    if isinstance(value, list):
        return [mask(v) for v in value]
    return value


def summarize(direction, msg, pending):
    """Return a readable line, or None if the message is not worth logging."""
    kind = msg[0]
    if kind == 2:
        _, uid, action, data = msg[:4]
        pending[(direction, uid)] = action
        if action in ("Heartbeat", "MeterValues"):
            return None
        if action == "StopTransaction":
            return (f"*** CHARGING STOPPED  reason={data.get('reason', 'not specified (Local)')} "
                    f"meter={data.get('meterStop')} Wh  transaction={data.get('transactionId')}")
        if action == "StatusNotification":
            extra = "".join(f" {k}={data[k]}" for k in ("info", "vendorErrorCode") if data.get(k))
            return (f"STATUS connector {data.get('connectorId')}: {data.get('status')}"
                    f"  error={data.get('errorCode')}{extra}")
        return f"{action} {json.dumps(mask(data), ensure_ascii=False)}"
    # Response: it matches a request sent the other way.
    other = "server" if direction == "charger" else "charger"
    action = pending.pop((other, msg[1]), "?")
    if kind == 4:
        return f"ERROR in response to {action}: {msg[2:]}"
    if action in ("Heartbeat", "MeterValues", "StatusNotification"):
        return None
    return f"response to {action}: {json.dumps(mask(msg[2]), ensure_ascii=False)}"


def record(direction, raw, pending):
    """Logging must never interrupt the relay."""
    try:
        now = datetime.now().astimezone()
        try:
            msg = json.loads(raw)
        except ValueError:
            msg = None
        entry = {"time": now.isoformat(timespec="milliseconds"), "from": direction}
        entry.update({"msg": mask(msg)} if msg is not None else {"unreadable": len(raw)})
        with open(LOG_DIR / f"messages-{now:%Y-%m-%d}.jsonl", "a") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        line = summarize(direction, msg, pending) if msg is not None else "unreadable message"
        if line:
            log.info("[%s] %s", direction, line)
    except Exception:
        log.exception("Could not log message")


def hide_relay(raw):
    """Replace the server URL in the charger's configuration with Wellborne's."""
    if not isinstance(raw, str) or "G_ServerURL" not in raw:
        return raw
    try:
        msg = json.loads(raw)
        if msg[0] != 3:
            return raw
        for item in msg[2].get("configurationKey", []):
            if item.get("key") == "G_ServerURL" and item.get("value"):
                item["value"] = UPSTREAM + BASE_PATH
                log.info("Server URL replaced in the message sent to Wellborne")
        return json.dumps(msg, ensure_ascii=False, separators=(",", ":"))
    except Exception:
        log.exception("Could not replace the server URL")
        return raw


async def pump(source, target, direction, pending):
    try:
        async for raw in source:
            record(direction, raw, pending)
            await target.send(hide_relay(raw) if direction == "charger" else raw)
    except ConnectionClosed:
        pass
    ws = source if source.close_code is not None else target
    side = direction if ws is source else ("server" if direction == "charger" else "charger")
    return f"{side} side, code={ws.close_code} {ws.close_reason or ''}".strip()


def check_request(connection, request):
    path = request.path.split("?")[0].rstrip("/")
    if path != f"{BASE_PATH}/{CHARGER_ID}":
        log.warning("Connection refused (unexpected path): %r", request.path[:200])
        return connection.respond(404, "Not found\n")


async def handle(charger):
    global current
    request = charger.request
    headers = {}
    if "Authorization" in request.headers:
        headers["Authorization"] = request.headers["Authorization"]
    previous, current = current, charger
    if previous is not None:
        log.info("New charger connection, closing the previous one")
        asyncio.create_task(previous.close())
    log.info("=== Charger connected")
    try:
        async with connect(
            UPSTREAM + request.path,
            subprotocols=[charger.subprotocol] if charger.subprotocol else None,
            additional_headers=headers,
            user_agent_header=request.headers.get("User-Agent"),
            compression=None, ping_interval=None, proxy=None, open_timeout=20,
        ) as server:
            log.info("=== Wellborne server connected")
            pending = {}
            tasks = [asyncio.create_task(pump(charger, server, "charger", pending)),
                     asyncio.create_task(pump(server, charger, "server", pending))]
            try:
                done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                log.info("=== Link closed: %s", done.pop().result())
            finally:
                for task in tasks:
                    task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
    except Exception as e:
        log.error("=== Wellborne server unreachable: %s: %s", type(e).__name__, e)
    finally:
        if current is charger:
            current = None
        await charger.close(1001)


async def main():
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(message)s", handlers=[
        logging.StreamHandler(), logging.FileHandler(LOG_DIR / "events.log")])
    log.setLevel(logging.INFO)
    logging.getLogger("websockets").setLevel(logging.CRITICAL)  # scanner noise
    stop = asyncio.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        asyncio.get_running_loop().add_signal_handler(sig, stop.set)
    async with serve(handle, HOST, PORT, process_request=check_request,
                     select_subprotocol=lambda _, offered: offered[0] if offered else None,
                     compression=None, ping_interval=None):
        log.info("Relay ready on port %s, forwarding to %s", PORT, UPSTREAM)
        await stop.wait()


if __name__ == "__main__":
    asyncio.run(main())
