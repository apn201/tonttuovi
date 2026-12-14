"""Protocol tests against the real server with the fake engine. py -m pytest backend/tests"""
import asyncio
import csv
import json
import os
import struct
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from server import Backend, frame, T_JSON, T_PCM, T_PING, T_PONG  # noqa: E402
from stt.base import FakeEngine  # noqa: E402


def cfg(tmp, save_audio=False):
    return {
        "server": {"host": "127.0.0.1", "port": 0, "token": "t0k"},
        "match": {"passwords": ["ken sent me"], "variants": ["can sent me"], "threshold": 75},
        "logs": {"dir": tmp, "save_audio": save_audio},
    }


async def read_frame(r):
    t, n = struct.unpack("<BH", await r.readexactly(3))
    return t, (await r.readexactly(n) if n else b"")


async def with_server(text, body, save_audio=False):
    with tempfile.TemporaryDirectory() as tmp:
        b = Backend(cfg(tmp, save_audio), engine=FakeEngine(text))
        srv = await asyncio.start_server(b.handle, "127.0.0.1", 0)
        port = srv.sockets[0].getsockname()[1]
        try:
            r, w = await asyncio.open_connection("127.0.0.1", port)
            await body(r, w, tmp)
            w.close()
        finally:
            srv.close()
            await srv.wait_closed()


async def hello(r, w, token="t0k"):
    w.write(frame(T_JSON, json.dumps({"type": "hello", "token": token})))
    await w.drain()


async def utterance(r, w, session, seconds=1.0):
    w.write(frame(T_JSON, json.dumps({"type": "start", "session": session, "rate": 8000, "fmt": "s16le"})))
    for _ in range(int(seconds * 8000 * 2 / 1024)):
        w.write(frame(T_PCM, bytes(1024)))
    w.write(frame(T_JSON, json.dumps({"type": "end", "session": session, "reason": "vad"})))
    await w.drain()
    while True:
        t, p = await asyncio.wait_for(read_frame(r), 5)
        if t == T_JSON:
            m = json.loads(p)
            if m["type"] in ("verdict", "error"):
                return m


def test_match_verdict_and_log():
    async def body(r, w, tmp):
        await hello(r, w)
        t, p = await read_frame(r)
        assert json.loads(p)["ok"]
        v = await utterance(r, w, 7)
        assert v["type"] == "verdict" and v["session"] == 7 and v["match"] is True
        assert v["score"] == 100 and v["text"] == "Ken sent me."
        rows = list(csv.DictReader(open(os.path.join(tmp, "attempts.csv"), encoding="utf-8")))
        assert len(rows) == 1 and rows[0]["match"] == "1" and rows[0]["engine"] == "fake"
        assert not os.path.exists(os.path.join(tmp, "audio")), "audio saved with save_audio off"
    asyncio.run(with_server("Ken sent me.", body))


def test_no_match():
    async def body(r, w, tmp):
        await hello(r, w)
        await read_frame(r)
        v = await utterance(r, w, 8)
        assert v["match"] is False
    asyncio.run(with_server("Santa sent me.", body))


def test_save_audio():
    async def body(r, w, tmp):
        await hello(r, w)
        await read_frame(r)
        await utterance(r, w, 9)
        files = os.listdir(os.path.join(tmp, "audio"))
        assert len(files) == 1 and files[0].endswith("_9_1.wav")
    asyncio.run(with_server("ken sent me", body, save_audio=True))


def test_bad_token_closes():
    async def body(r, w, tmp):
        await hello(r, w, token="wrong")
        data = await asyncio.wait_for(r.read(), 5)
        assert data == b""
    asyncio.run(with_server("x", body))


def test_ping_pong_and_wrong_session():
    async def body(r, w, tmp):
        await hello(r, w)
        await read_frame(r)
        w.write(frame(T_PING))
        await w.drain()
        t, _ = await asyncio.wait_for(read_frame(r), 5)
        assert t == T_PONG
        w.write(frame(T_JSON, json.dumps({"type": "end", "session": 99})))
        await w.drain()
        t, p = await asyncio.wait_for(read_frame(r), 5)
        assert json.loads(p) == {"type": "error", "session": 99, "reason": "no such session"}
        # connection still usable after an error
        v = await utterance(r, w, 100)
        assert v["match"] is True
    asyncio.run(with_server("ken sent me", body))
