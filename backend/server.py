"""Ken Sent Me backend: audio in, verdict out (spec 7). Never drives the door.

    py backend/server.py --config backend/config.toml

Plain TCP, framing: type u8 | length u16 LE | payload.
    1 JSON text   2 PCM s16le   3 ping   4 pong
First frame must be {"type":"hello","token":...} within 3 s.
"""
import argparse
import asyncio
import csv
import json
import logging
import os
import struct
import sys
import time
import tomllib
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from match import Matcher  # noqa: E402
from stt.factory import make_engine  # noqa: E402

T_JSON, T_PCM, T_PING, T_PONG = 1, 2, 3, 4
HELLO_TIMEOUT_S = 3
MAX_UTTERANCE_S = 8  # Echo caps at 5 s; anything longer is a bug, not speech

log = logging.getLogger("ksm")


def frame(t, payload=b""):
    if isinstance(payload, str):
        payload = payload.encode()
    return struct.pack("<BH", t, len(payload)) + payload


async def read_frame(reader):
    hdr = await reader.readexactly(3)
    t, n = struct.unpack("<BH", hdr)
    payload = await reader.readexactly(n) if n else b""
    return t, payload


class Backend:
    def __init__(self, cfg, engine=None):
        self.cfg = cfg
        srv = cfg.get("server", {})
        self.token = srv.get("token", "")
        self.host = srv.get("host", "0.0.0.0")
        self.port = int(srv.get("port", 8765))
        m = cfg.get("match", {})
        self.matcher = Matcher(m.get("passwords", ["ken sent me"]), m.get("variants", []),
                               int(m.get("threshold", 75)))
        stt_cfg = cfg.get("stt", {})
        self.engine = engine or make_engine(stt_cfg, m)
        logs = cfg.get("logs", {})
        self.log_dir = os.path.join(HERE, logs.get("dir", "logs"))
        self.save_audio = bool(logs.get("save_audio", False))  # kids' voices: off by default
        os.makedirs(self.log_dir, exist_ok=True)
        self.csv_path = os.path.join(self.log_dir, "attempts.csv")
        self.lock = asyncio.Lock()  # one STT job at a time on a small machine

    # ---------- logging
    def log_attempt(self, session, dur_s, text, score, ok, ms, rate):
        new = not os.path.exists(self.csv_path)
        with open(self.csv_path, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["time", "session", "duration_s", "text", "score", "match",
                            "engine", "processing_ms", "rate"])
            w.writerow([time.strftime("%Y-%m-%d %H:%M:%S"), session, f"{dur_s:.2f}", text,
                        score, int(ok), self.engine.name, ms, rate])

    def save_wav(self, session, pcm, rate, ok):
        d = os.path.join(self.log_dir, "audio")
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, f"{time.strftime('%Y%m%d_%H%M%S')}_{session}_{int(ok)}.wav")
        with wave.open(p, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(pcm)

    # ---------- one utterance
    async def judge(self, session, pcm, rate):
        t0 = time.perf_counter()
        async with self.lock:
            text = await asyncio.to_thread(self.engine.transcribe, pcm, rate)
        ok, score = self.matcher.check(text)
        ms = int((time.perf_counter() - t0) * 1000)
        dur = len(pcm) / 2 / rate
        log.info("session %s: %.2f s audio -> %r score %d %s (%d ms)",
                 session, dur, text, score, "MATCH" if ok else "no", ms)
        self.log_attempt(session, dur, text, score, ok, ms, rate)
        if self.save_audio:
            self.save_wav(session, pcm, rate, ok)
        return {"type": "verdict", "session": session, "match": ok, "text": text,
                "score": score, "ms": ms}

    # ---------- connection
    async def handle(self, reader, writer):
        peer = writer.get_extra_info("peername")
        log.info("connect %s", peer)
        try:
            t, p = await asyncio.wait_for(read_frame(reader), HELLO_TIMEOUT_S)
            hello = json.loads(p) if t == T_JSON else {}
            if hello.get("type") != "hello" or hello.get("token") != self.token:
                log.warning("bad hello from %s, closing", peer)
                return
            writer.write(frame(T_JSON, json.dumps({"type": "hello", "ok": True})))
            await writer.drain()
            session = None
            rate = 8000
            buf = bytearray()
            while True:
                t, p = await read_frame(reader)
                if t == T_PING:
                    writer.write(frame(T_PONG))
                elif t == T_PCM:
                    if session is not None and len(buf) < MAX_UTTERANCE_S * rate * 2:
                        buf += p
                elif t == T_JSON:
                    msg = json.loads(p)
                    kind = msg.get("type")
                    if kind == "start":
                        session = msg.get("session")
                        rate = int(msg.get("rate", 8000))
                        if msg.get("fmt", "s16le") != "s16le":
                            writer.write(frame(T_JSON, json.dumps(
                                {"type": "error", "session": session, "reason": "fmt"})))
                            session = None
                        buf = bytearray()
                    elif kind == "end":
                        s = msg.get("session")
                        if session is None or s != session:
                            writer.write(frame(T_JSON, json.dumps(
                                {"type": "error", "session": s, "reason": "no such session"})))
                        else:
                            pcm = bytes(buf)
                            buf = bytearray()
                            session = None
                            try:
                                verdict = await self.judge(s, pcm, rate)
                            except Exception as e:  # engine failure is a verdict, not a crash
                                log.exception("stt failed")
                                verdict = {"type": "error", "session": s, "reason": str(e)[:80]}
                            writer.write(frame(T_JSON, json.dumps(verdict)))
                    elif kind == "hello":
                        pass
                    else:
                        log.info("unknown json %r", kind)
                await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        except asyncio.TimeoutError:
            log.warning("no hello from %s in %d s", peer, HELLO_TIMEOUT_S)
        except (ValueError, json.JSONDecodeError) as e:
            log.warning("bad frame from %s: %s", peer, e)
        finally:
            log.info("disconnect %s", peer)
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass

    async def serve(self):
        srv = await asyncio.start_server(self.handle, self.host, self.port)
        log.info("listening on %s:%d, engine %s, threshold %d",
                 self.host, self.port, self.engine.name, self.matcher.threshold)
        async with srv:
            await srv.serve_forever()
        return srv


def load_config(path):
    with open(path, "rb") as f:
        return tomllib.load(f)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=os.path.join(HERE, "config.toml"))
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    cfg = load_config(args.config)
    b = Backend(cfg)
    try:
        asyncio.run(b.serve())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
