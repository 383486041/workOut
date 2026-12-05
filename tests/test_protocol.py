# -*- coding: utf-8 -*-
"""线协议单元测试。"""
from __future__ import annotations

import json
import random

import pytest

from app.link import protocol as proto


def test_frame_roundtrip():
    data = proto.frame(proto.T_JSON, b"hello")
    reader = proto.FrameReader()
    frames = reader.feed(data)
    assert frames == [(proto.T_JSON, b"hello")]
    assert reader.pending == 0


def test_frame_reader_incremental():
    payload = json.dumps({"t": "hello", "name": "设备"}).encode("utf-8")
    data = proto.frame(proto.T_JSON, payload)
    reader = proto.FrameReader()
    out = []
    for index in range(len(data)):
        out.extend(reader.feed(data[index:index + 1]))
    assert len(out) == 1
    assert json.loads(out[0][1].decode("utf-8"))["name"] == "设备"


def test_frame_reader_random_splits():
    rng = random.Random(7)
    payloads = []
    blob = b""
    for index in range(200):
        msg = proto.encode_json({"t": "ping", "i": index, "pad": "x" * rng.randint(0, 500)})
        blob += msg
        payloads.append(index)
    reader = proto.FrameReader()
    seen = []
    offset = 0
    while offset < len(blob):
        step = rng.randint(1, 97)
        for msg_type, payload in reader.feed(blob[offset:offset + step]):
            assert msg_type == proto.T_JSON
            seen.append(json.loads(payload.decode("utf-8"))["i"])
        offset += step
    assert seen == payloads


def test_frame_too_large_rejected():
    with pytest.raises(ValueError):
        proto.frame(proto.T_BINARY, b"x" * (proto.MAX_PAYLOAD + 1))


def test_reader_rejects_oversized_header():
    reader = proto.FrameReader(max_payload=16)
    bad = proto.HEADER.pack(1024, proto.T_JSON) + b"x" * 32
    with pytest.raises(proto.ProtocolError):
        reader.feed(bad)


def test_mouse_frame():
    data = proto.encode_mouse(-1920, 1080)
    reader = proto.FrameReader()
    (msg_type, payload), = reader.feed(data)
    assert msg_type == proto.T_MOUSE
    assert proto.decode_mouse(payload) == (-1920, 1080)


def test_chunk_frame():
    data = proto.encode_chunk(42, 7, b"binary-data")
    reader = proto.FrameReader()
    (msg_type, payload), = reader.feed(data)
    assert msg_type == proto.T_BINARY
    transfer_id, index, body = proto.decode_chunk(payload)
    assert (transfer_id, index, body) == (42, 7, b"binary-data")


def test_message_builders():
    assert proto.hello(role="client", name="A", device_id="x", screen=proto.screen_dict(0, 0, 1, 1))["v"] == proto.PROTOCOL_VERSION
    assert proto.hello_ack(ok=False, reason="bad_pin")["reason"] == "bad_pin"
    assert proto.enter("left", 0.5)["side"] == "left"
    assert proto.button(1, True)["d"] == 1
    assert proto.wheel(0, 120)["dy"] == 120
    assert proto.key(65, 30, 0, False)["d"] == 0
    assert proto.file_offer(1, "a.txt", 10)["name"] == "a.txt"
    assert proto.file_complete(1, True, path="/x")["ok"] is True
    assert proto.bye("x")["reason"] == "x"


def test_unicode_json_is_utf8():
    data = proto.encode_json({"t": "clip", "data": "下班啦 🎉"})
    reader = proto.FrameReader()
    (_, payload), = reader.feed(data)
    assert json.loads(payload.decode("utf-8"))["data"] == "下班啦 🎉"
