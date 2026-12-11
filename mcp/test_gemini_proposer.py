#!/usr/bin/env python3
"""The kitchen proposer against a stub Gemini (M-254): one reply shape, one
429 with a hint, transport exhausted, no key, and the record line. No
network, no credential — the stub is a local HTTP server.

    python3 mcp/test_gemini_proposer.py       exit 0 all pass, 1 otherwise
"""
import io
import json
import os
import re
import socket
import sys
import threading
import urllib.error
from datetime import datetime, timezone
from email.utils import format_datetime
from unittest.mock import patch
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "lyric-harness"))
import gemini_proposer as GP  # noqa: E402
from quality import corpus_lines as CL  # noqa: E402

# Every text here that stands for writing is drawn by seed from the song
# collection (the owner's rule, 1 Dec 2026: no typed writing in tests): each
# reply a stub model sends, each prompt sent to it, and each line of a draft.
# The explanation before a reply's LINE is drawn lines run together, long
# enough to pass the old 816-byte cap. A reply whose SIZE is the point (one
# byte past an old cap, one character past the line limit) is that same text
# repeated and cut to the size (`run_together`). The wide line is drawn lines
# of the collection's Chinese files run together and cut. An error's message
# is a drawn line too, and a made-up name (a finish reason the provider does
# not have, a function, a header value that is no number) is a drawn nonword.
# What stays typed is the provider's own protocol and this file's settings:
# its finish reasons, numbers, the model names and the key.
# A drawn line that repeats one already taken is passed over, so a repeat in
# the draw (a chorus line) cannot fail a check; the count is printed.
_N_DRAWN = 60
_ALL_DRAWN = CL.lines(_N_DRAWN + 30, "gemini-proposer/lines",
                      where=CL.filter_from(words="3-8", plain=True))
_DRAWN = list(dict.fromkeys(_ALL_DRAWN))
if len(_DRAWN) < _N_DRAWN:
    raise SystemExit(f"PREMISE: the draw must give {_N_DRAWN} different sung lines, got "
                     f"{len(_DRAWN)} different of {len(_ALL_DRAWN)} (seed {CL.seed()})")
if len(_DRAWN) != len(_ALL_DRAWN):
    print(f"passed over {len(_ALL_DRAWN) - len(_DRAWN)} drawn lines that repeat one "
          f"taken (seed {CL.seed()})")
(VERBATIM_REPLY, SHORT_REPLY, LONG_LINE, WAITED_REPLY, FIRST_REPLY,
 SECOND_REPLY, USAGE_REPLY, NO_USAGE_REPLY, USAGE_CASE_REPLY, ARRIVED_REPLY,
 REFUSED_ONCE_REPLY, BOUNDARY_REPLY, THOUGHT_TEXT, ANSWER_REPLY, READ_REPLY,
 BRIEF_ONE, BRIEF_TWO, PROMPT, ERROR_TEXT, *_REST) = _DRAWN
DRAFT = _REST[:2]
EXPLANATION = " ".join(_REST[2:])
if len(EXPLANATION.encode("utf-8")) <= 200 * 4 + 16:
    raise SystemExit("PREMISE: the drawn explanation must pass the old 816-byte "
                     f"cap, got {len(EXPLANATION.encode('utf-8'))} bytes")


def run_together(n):
    """-> n characters of the drawn explanation, repeated as often as it
    takes, at one byte a character.

    CUT WHERE NEITHER END IS A SPACE. A reply's ends are stripped before its
    line is measured, so a cut that began or ended on a space would be read
    one character short; the cut starts at the first place that avoids it."""
    text = " ".join([EXPLANATION] * (n // len(EXPLANATION) + 2))
    for start in range(len(EXPLANATION)):
        cut = text[start:start + n]
        if not cut[0].isspace() and not cut[-1].isspace():
            break
    else:
        raise SystemExit(f"PREMISE: no cut of {n} characters has a letter at both ends")
    if len(cut) != n or len(cut.encode("utf-8")) != n:
        raise SystemExit(f"PREMISE: the cut must be {n} characters at one byte each, "
                         f"got {len(cut)} characters, {len(cut.encode('utf-8'))} bytes")
    return cut


# A line of 300 characters at three bytes each: drawn lines of the Chinese
# files, each character of them three bytes in UTF-8, run together without
# their spaces and cut.
_WIDE_CHARS = 300
_WIDE_DRAWN = CL.lines(
    60, "gemini-proposer/wide", language="ltc",
    where=lambda line: all(len(c.encode("utf-8")) == 3 for c in line if not c.isspace()))
WIDE_LINE = "".join("".join(_WIDE_DRAWN).split())[:_WIDE_CHARS]
if len(WIDE_LINE) != _WIDE_CHARS or len(WIDE_LINE.encode("utf-8")) != 3 * _WIDE_CHARS:
    raise SystemExit(f"PREMISE: the wide line must be {_WIDE_CHARS} characters at three "
                     f"bytes each, got {len(WIDE_LINE)} characters, "
                     f"{len(WIDE_LINE.encode('utf-8'))} bytes")

KNOWN_FINISHES = ("STOP", "MAX_TOKENS", "SAFETY", "RECITATION")
UNKNOWN_FINISH = CL.nonword("gemini-proposer/finish").upper()
FUNCTION_NAME = CL.nonword("gemini-proposer/function")
NO_NUMBER = CL.nonword("gemini-proposer/hint")
if UNKNOWN_FINISH in KNOWN_FINISHES:
    raise SystemExit(f"PREMISE: the drawn finish reason {UNKNOWN_FINISH} must be none "
                     f"of {', '.join(KNOWN_FINISHES)}")
try:
    float(NO_NUMBER)
    raise SystemExit(f"PREMISE: the drawn header value {NO_NUMBER} must not read as a number")
except ValueError:
    pass

FAILURES = []


def check(msg, ok, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'}  {msg}" + (f"\n          {detail}" if detail and not ok else ""))
    if not ok:
        FAILURES.append(msg)


class Script:
    """Replies in order; each entry is (status, headers, body)."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.seen = []


def serve(script):
    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            n = int(self.headers.get("content-length", 0))
            body = json.loads(self.rfile.read(n) or b"{}")
            body["_path"] = self.path
            script.seen.append(body)
            status, headers, body = script.replies.pop(0) if script.replies else (500, {}, {})
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(data)))
            for k, v in headers.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def ok_body(text, t_in=100, t_out=8, finish="STOP"):
    return {"candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": finish}],
            "usageMetadata": {"promptTokenCount": t_in, "candidatesTokenCount": t_out}}


def env(**kw):
    for k in ("GEMINI_API_KEY", "LYRIC_PROPOSER_MODEL", "GEMINI_MODEL",
              "LYRIC_PROPOSER_API_BASE", "LYRIC_PROPOSER_WAIT_BUDGET_S",
              "LYRIC_REQUEST_DEADLINE_MS", "LYRIC_BUDGET_URL", "LYRIC_BUDGET_TOKEN",
              "LYRIC_PROPOSER_MAX_TOKENS"):
        os.environ.pop(k, None)
    os.environ.update({k: v for k, v in kw.items() if v is not None})


def main():
    GP.time.sleep = lambda s: None          # the waits are the policy's; not paid here
    print("1. the reply shape, the record line, the totals")
    sc = Script([(200, {}, ok_body(VERBATIM_REPLY, 300, 7)),
                 (200, {}, ok_body("", 310, 0, "STOP"))])
    srv = serve(sc)
    env(GEMINI_API_KEY="k", LYRIC_PROPOSER_MODEL="stub-model",
        LYRIC_PROPOSER_API_BASE=f"http://127.0.0.1:{srv.server_port}")
    call = GP.make()
    buf = io.StringIO()
    with redirect_stdout(buf):
        got = call(BRIEF_ONE)
        got2 = call(BRIEF_TWO)
    check("the factory returns callable(prompt) -> str and the text comes back verbatim",
          got == VERBATIM_REPLY and got2 == "", repr((got, got2)))
    body = dict(sc.seen[0])
    body.pop("_path", None)
    check("the request carries the fixed system instruction, the prompt as the one user part, "
          "and the declared generation config",
          body["systemInstruction"]["parts"][0]["text"] == GP.SYSTEM_INSTRUCTION
          and body["contents"] == [{"role": "user", "parts": [{"text": BRIEF_ONE}]}]
          and body["generationConfig"]["temperature"] == 0.8
          and body["generationConfig"]["maxOutputTokens"] == GP.OUTPUT_TOKENS_PER_LINE, json.dumps(body)[:200])
    lines = [l for l in buf.getvalue().splitlines() if "PROPOSER CALL" in l]
    pat = re.compile(r"PROPOSER CALL (\d+): (\S+) (\d+) ms in=(\d+) out=(\d+)(?: finish=(\S+))? \| kitchen model=(\S+) calls=(\d+) ms=(\d+) in=(\d+) out=(\d+) empty=(\d+) retries=(\d+)")
    m1, m2 = pat.search(lines[0]), pat.search(lines[1])
    check("one record line per call, in the shape lyric_tools.js reads, totals on every line",
          len(lines) == 2 and m1 and m2 and m1.group(2) == "ok" and m2.group(2) == "empty"
          and m2.group(6) is None and m2.group(7) == "stub-model"
          and m2.group(8) == "2" and m2.group(10) == "610" and m2.group(11) == "7"
          and m2.group(12) == "1", "\n".join(lines))
    srv.shutdown()

    print("\n2. a 429 is waited out on the hint or a doubling backoff, inside the run's wait budget (M-255)")
    slept = []
    GP.time.sleep = lambda s: slept.append(s)
    sc = Script([(429, {"Retry-After": "20"}, {"error": {"message": ERROR_TEXT}}),
                 (429, {}, {"error": {"message": ERROR_TEXT}}),
                 (429, {}, {"error": {"message": ERROR_TEXT}}),
                 (200, {}, ok_body(WAITED_REPLY))])
    srv = serve(sc)
    env(GEMINI_API_KEY="k", GEMINI_MODEL="from-gemini-model",
        LYRIC_PROPOSER_API_BASE=f"http://127.0.0.1:{srv.server_port}",
        LYRIC_PROPOSER_WAIT_BUDGET_S="100")
    call = GP.make()
    buf = io.StringIO()
    with redirect_stdout(buf):
        got = call(PROMPT)
    check("a hinted 429 waits the HINT (20 s, past the old eight-second ceiling), "
          "hintless 429s back off along the ladder by retry count (4 s, 8 s), and "
          "the answer arrives",
          got == WAITED_REPLY and slept == [20.0, 4.0, 8.0] and call.retries == 3
          and len(sc.seen) == 4, f"slept {slept} retries {call.retries}")
    check("...the wait is on the record line as a running total, and GEMINI_MODEL is "
          "the fallback model name",
          "wait=32" in buf.getvalue() and call.waited_s == 32.0
          and "/models/from-gemini-model:generateContent" in sc.seen[0]["_path"],
          buf.getvalue().strip()[-120:])
    srv.shutdown()
    slept.clear()
    sc = Script([(429, {"Retry-After": "30"}, {}), (200, {}, ok_body(FIRST_REPLY)),
                 (429, {"Retry-After": "30"}, {}), (200, {}, ok_body(SECOND_REPLY))])
    srv = serve(sc)
    env(GEMINI_API_KEY="k", LYRIC_PROPOSER_MODEL="m",
        LYRIC_PROPOSER_API_BASE=f"http://127.0.0.1:{srv.server_port}",
        LYRIC_PROPOSER_WAIT_BUDGET_S="45")
    call = GP.make()
    with redirect_stdout(io.StringIO()):
        first = call(BRIEF_ONE)
    try:
        with redirect_stdout(io.StringIO()):
            call(BRIEF_TWO)
        raised = None
    except GP.ProposerUnavailable as e:
        raised = str(e)
    check("the budget is PER RUN, cumulative: a 30 s hint fits a 45 s budget once, and the "
          "second is refused naming the budget, the spend and the next wait",
          first == FIRST_REPLY and raised is not None and "wait budget is spent" in raised
          and "30s waited of 45s" in raised and "would be 30s" in raised
          and slept == [30.0], raised)
    srv.shutdown()
    sc = Script([(429, {"Retry-After": "600"}, {"error": {"message": ERROR_TEXT}})])
    srv = serve(sc)
    env(GEMINI_API_KEY="k", LYRIC_PROPOSER_MODEL="m",
        LYRIC_PROPOSER_API_BASE=f"http://127.0.0.1:{srv.server_port}",
        LYRIC_PROPOSER_WAIT_BUDGET_S="1000")
    call = GP.make()
    try:
        with redirect_stdout(io.StringIO()):
            call(PROMPT)
        raised = None
    except GP.ProposerUnavailable as e:
        raised = str(e)
    check("a hint past the hint cap is refused AT ONCE even inside a large budget — "
          "a far-off quota reset is a stopping place (M-249), not a wait",
          raised is not None and "past the" in raised and "hint cap" in raised
          and "stopping place" in raised and len(sc.seen) == 1, raised)
    srv.shutdown()
    GP.time.sleep = lambda s: None

    print("\n3. transport exhausted, and no key at all")
    sc = Script([(503, {}, {"error": {"message": ERROR_TEXT}})] * 4)
    srv = serve(sc)
    env(GEMINI_API_KEY="k", LYRIC_PROPOSER_MODEL="m",
        LYRIC_PROPOSER_API_BASE=f"http://127.0.0.1:{srv.server_port}")
    call = GP.make()
    try:
        with redirect_stdout(io.StringIO()):
            call(PROMPT)
        raised = None
    except GP.ProposerUnavailable as e:
        raised = str(e)
    check("four 503s (one call, three retries) end in ProposerUnavailable naming the status and the retries",
          raised is not None and "503" in raised and "3 transient" in raised and len(sc.seen) == 4, raised)
    srv.shutdown()
    env(LYRIC_PROPOSER_MODEL="m")
    call = GP.make()                        # the factory must NOT raise
    try:
        call(PROMPT)
        raised = None
    except GP.ProposerUnavailable as e:
        raised = str(e)
    check("no key: the factory returns quietly and the FIRST CALL raises, naming GEMINI_API_KEY",
          raised is not None and "GEMINI_API_KEY" in raised, raised)
    check("...and the class IS the harness's own (quality/propose.ProposerUnavailable), so the verb's clause catches it",
          GP.ProposerUnavailable.__module__ == "quality.propose", GP.ProposerUnavailable.__module__)

    print("\n4. terminal records, retry ceilings and complete usage survive")
    sc = Script([(429, {"Retry-After": "30"}, {}),
                 *[(503, {}, {})] * 4])
    srv = serve(sc)
    env(GEMINI_API_KEY="k", LYRIC_PROPOSER_MODEL="m",
        LYRIC_PROPOSER_API_BASE=f"http://127.0.0.1:{srv.server_port}")
    call = GP.make()
    buf = io.StringIO()
    try:
        with redirect_stdout(buf):
            call(PROMPT)
    except GP.ProposerUnavailable:
        pass
    events = [json.loads(line.split("proposer event: ", 1)[1])
              for line in buf.getvalue().splitlines() if "proposer event:" in line]
    final = events[-1]
    check("terminal transport failure emits cumulative attempts, retries and waits",
          final["status"] == "failed" and final["attempts"] == 5
          and final["retries"] == 4 and final["wait_s"] == 30
          and not final["in_flight"], final)
    srv.shutdown()

    sc = Script([(429, {"Retry-After": "0"}, {})] * (GP.RATE_RETRIES + 2))
    srv = serve(sc)
    env(GEMINI_API_KEY="k", LYRIC_PROPOSER_MODEL="m",
        LYRIC_PROPOSER_API_BASE=f"http://127.0.0.1:{srv.server_port}")
    call = GP.make()
    try:
        with redirect_stdout(io.StringIO()):
            call(PROMPT)
        raised = None
    except GP.ProposerUnavailable as error:
        raised = str(error)
    check("zero-second hints hit the independent paced retry cap",
          raised is not None and "retry cap" in raised
          and len(sc.seen) == GP.RATE_RETRIES + 1
          and call.waited_s == GP.RATE_RETRIES * GP.MIN_RATE_WAIT_S, raised)
    srv.shutdown()
    check("invalid and non-finite retry hints use bounded backoff",
          all(GP._retry_after_s({"Retry-After": value}, {}) is None
              for value in ("NaN", "Infinity", "-2", NO_NUMBER)))

    reply = ok_body(USAGE_REPLY, 300, 7)
    reply["usageMetadata"].update(thoughtsTokenCount=900,
        cachedContentTokenCount=200, totalTokenCount=1207)
    sc = Script([(200, {}, reply)])
    srv = serve(sc)
    env(GEMINI_API_KEY="k", LYRIC_PROPOSER_MODEL="m",
        LYRIC_PROPOSER_API_BASE=f"http://127.0.0.1:{srv.server_port}")
    call = GP.make()
    buf = io.StringIO()
    with redirect_stdout(buf):
        call(PROMPT)
    final = [json.loads(line.split("proposer event: ", 1)[1])
             for line in buf.getvalue().splitlines() if "proposer event:" in line][-1]
    check("thinking, cache and provider total tokens reach the terminal record",
          final["tokens_in"] == 300 and final["tokens_out"] == 7
          and final["tokens_thoughts"] == 900 and final["tokens_cached"] == 200
          and final["tokens_total"] == 1207 and not final["usage_unknown"], final)
    srv.shutdown()

    sc = Script([(200, {}, {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": NO_USAGE_REPLY}]}}]})])
    srv = serve(sc)
    env(GEMINI_API_KEY="k", LYRIC_PROPOSER_MODEL="m",
        LYRIC_PROPOSER_API_BASE=f"http://127.0.0.1:{srv.server_port}")
    call = GP.make()
    with redirect_stdout(io.StringIO()):
        call(PROMPT)
    check("a successful response without provider usage is explicitly unknown",
          call.unknown_attempts == 1 and call.calls == 1)
    srv.shutdown()

    env(GEMINI_API_KEY="k", LYRIC_PROPOSER_MODEL="m",
        LYRIC_REQUEST_DEADLINE_MS="1")
    call = GP.make()
    try:
        with redirect_stdout(io.StringIO()):
            call(PROMPT)
        raised = None
    except GP.ProposerUnavailable as error:
        raised = str(error)
    check("expired request refuses before starting a paid HTTP attempt",
          raised is not None and "deadline" in raised and call.attempts == 0, raised)

    print("\n5. malformed provider protocol and truncated proposals refuse before lyric parsing")
    malformed = [None, [], [USAGE_CASE_REPLY], {"candidates": {}}, {"candidates": [None]},
                 {"candidates": [{"finishReason": "STOP", "content": {"parts": {}}}]},
                 ok_body(123), ok_body(USAGE_CASE_REPLY, USAGE_CASE_REPLY), ok_body(USAGE_CASE_REPLY, -1),
                 ok_body(USAGE_CASE_REPLY, True), ok_body(USAGE_CASE_REPLY, 1.5),
                 {**ok_body(USAGE_CASE_REPLY), "usageMetadata": []}]
    for index, payload in enumerate(malformed):
        sc = Script([(200, {}, payload)])
        srv = serve(sc)
        env(GEMINI_API_KEY="k", LYRIC_PROPOSER_MODEL="m",
            LYRIC_PROPOSER_API_BASE=f"http://127.0.0.1:{srv.server_port}")
        call = GP.make()
        try:
            with redirect_stdout(io.StringIO()):
                call(PROMPT)
            failure = None
        except GP.ProposerUnavailable as error:
            failure = error
        check(f"malformed provider case {index} is a typed refusal after exactly one dispatch",
              failure is not None and getattr(failure, "code", None) == ("PROVIDER_PROTOCOL" if index < 7 else "PROVIDER_USAGE")
              and len(sc.seen) == 1 and not call.in_flight)
        srv.shutdown()

    for finish in KNOWN_FINISHES[1:]:
        sc = Script([(200, {}, ok_body(SHORT_REPLY, finish=finish))])
        srv = serve(sc)
        env(GEMINI_API_KEY="k", LYRIC_PROPOSER_MODEL="m",
            LYRIC_PROPOSER_API_BASE=f"http://127.0.0.1:{srv.server_port}")
        call = GP.make()
        buf = io.StringIO()
        # The real ModelProposer parser would accept these complete-looking
        # words, but the provider's completion policy must run before it.
        from quality.propose import ModelProposer
        check("PREMISE: the truncated text is superficially a valid line", ModelProposer(lambda prompt: prompt).parse(SHORT_REPLY) is not None)
        try:
            with redirect_stdout(buf):
                ModelProposer(lambda prompt: prompt).parse(call(PROMPT))
            failure = None
        except GP.ProposerUnavailable as error:
            failure = error
        final = [json.loads(line.split("proposer event: ", 1)[1])
                 for line in buf.getvalue().splitlines() if "proposer event:" in line][-1]
        check(f"{finish} is refused before parsing with its exact structured reason and known usage",
              failure is not None and final["finish_reason"] == finish
              and final["failure_code"] == ("PROVIDER_TRUNCATED" if finish == "MAX_TOKENS" else "PROVIDER_REFUSAL")
              and final["tokens_in"] == 100 and not final["usage_unknown"])
        srv.shutdown()

    print("\n6. both Retry-After representations obey the same policy")
    now = 1800000000
    with patch.object(GP.time, "time", return_value=now):
        for delay in (110, 130, -10):
            date = format_datetime(datetime.fromtimestamp(now + delay, timezone.utc), usegmt=True)
            check(f"HTTP-date {delay}s is normalized with a controlled clock",
                  GP._retry_after_s({"rEtRy-AfTeR": date}, {}) == max(0, delay))
        for delay in (110, 130):
            slept = []
            GP.time.sleep = lambda seconds: slept.append(seconds)
            date = format_datetime(datetime.fromtimestamp(now + delay, timezone.utc), usegmt=True)
            sc = Script([(429, {"Retry-After": date}, {}), (200, {}, ok_body(ARRIVED_REPLY))])
            srv = serve(sc)
            env(GEMINI_API_KEY="k", LYRIC_PROPOSER_MODEL="m",
                LYRIC_PROPOSER_WAIT_BUDGET_S="240",
                LYRIC_PROPOSER_API_BASE=f"http://127.0.0.1:{srv.server_port}")
            try:
                with redirect_stdout(io.StringIO()):
                    GP.make()(PROMPT)
                refused = False
            except GP.ProposerUnavailable:
                refused = True
            check(f"HTTP-date {delay}s honors wait and hint cap before another dispatch",
                  (delay == 110 and not refused and slept == [110] and len(sc.seen) == 2)
                  or (delay == 130 and refused and not slept and len(sc.seen) == 1))
            srv.shutdown()

    print("\n7. provider capacity is declared before spending and bounded before journaling")
    # No line ceiling (D7 on #519): 135 lines is a planner-sized group, and
    # past 64 lines the allowance is the provider's 65536-token ceiling.
    # REPINNED 2026-11-21 (bug hunt 2026-11-20, finding 27): ~~a reply one
    # byte over `width * GP.MAX_PROPOSAL_BYTES_PER_LINE` (816 a line) is
    # refused as PROVIDER_PROPOSAL_TOO_LARGE~~. That cap counted the whole
    # reply, any explanation included, and a refusal here ends the run. The
    # reply now comes back whole; the LINE in it is what is bounded, by the
    # parser that reads it (the second half of this section).
    old_raw_cap = 200 * 4 + 16
    for width in (1, 31, 135):
        over_cap = run_together(width * old_raw_cap + 1)
        sc = Script([(200, {}, ok_body(SHORT_REPLY)),
                     (200, {}, ok_body(over_cap))])
        srv = serve(sc)
        env(GEMINI_API_KEY="k", LYRIC_PROPOSER_MODEL="m",
            LYRIC_PROPOSER_API_BASE=f"http://127.0.0.1:{srv.server_port}")
        writer = GP.make()
        settlements = []
        writer._budget = lambda action, **fields: settlements.append((action, fields)) or {}
        with redirect_stdout(io.StringIO()):
            writer.with_capacity(BRIEF_ONE, max_lines=width)
            try:
                long_reply = writer.with_capacity(BRIEF_TWO, max_lines=width)
                failure = None
            except GP.ProposerUnavailable as error:
                long_reply, failure = None, error
        check(f"{width}-line capacity is reserved, and a reply longer than the old cap comes back whole",
              len(sc.seen) == 2 and sc.seen[0]["generationConfig"]["maxOutputTokens"] == min(width * GP.OUTPUT_TOKENS_PER_LINE, GP.MAX_OUTPUT_TOKENS)
              and settlements[0][1]["maxOutputTokens"] == min(width * GP.OUTPUT_TOKENS_PER_LINE, GP.MAX_OUTPUT_TOKENS)
              and settlements[-1][0] == "settle" and settlements[-1][1]["status"] == "success"
              and failure is None and long_reply == over_cap
              and not writer.unknown_attempts,
              repr(failure))
        srv.shutdown()
    # THE LINE IS BOUNDED, NOT THE REPLY AROUND IT (finding 27). The question
    # says a line may be 512 characters and that an explanation may come
    # first, with the line last. Either one could pass 816 bytes, and the
    # run ended on the first such reply with a good line thrown away.
    from quality.propose import ModelProposer, UnreadReply, parse_line
    from quality.revise import Brief
    draft = DRAFT
    line = LONG_LINE
    explained = EXPLANATION + "\nLINE: " + line
    wide = WIDE_LINE
    for name, reply, want in (
            ("an explanation and then the line", explained, line),
            ("a 300-character line at three bytes a character", wide, wide)):
        sc = Script([(200, {}, ok_body(reply))])
        srv = serve(sc)
        env(GEMINI_API_KEY="k", LYRIC_PROPOSER_MODEL="m",
            LYRIC_PROPOSER_API_BASE=f"http://127.0.0.1:{srv.server_port}")
        with redirect_stdout(io.StringIO()):
            try:
                got = ModelProposer(GP.make()).propose(Brief(2, draft[1]), draft, 0)
            except GP.ProposerUnavailable as error:
                got = error
        check(f"{name}, {len(reply.encode('utf-8'))} bytes in all: the line is read "
              "and the run goes on",
              len(reply.encode("utf-8")) > old_raw_cap and got == want, repr(got)[:160])
        srv.shutdown()
    line_limit = ModelProposer.MAX_LINE_CHARS
    over_limit = run_together(line_limit + 1)
    check("PREMISE: the text one character past the limit is read as one line, whole",
          parse_line(over_limit, line_no=2) == over_limit and len(over_limit) == line_limit + 1,
          repr(parse_line(over_limit, line_no=2))[:160])
    sc = Script([(200, {}, ok_body(over_limit))])
    srv = serve(sc)
    env(GEMINI_API_KEY="k", LYRIC_PROPOSER_MODEL="m",
        LYRIC_PROPOSER_API_BASE=f"http://127.0.0.1:{srv.server_port}")
    with redirect_stdout(io.StringIO()):
        try:
            got = ModelProposer(GP.make()).propose(Brief(2, draft[1]), draft, 0)
        except GP.ProposerUnavailable as error:
            got = error
    check("a line past the 512-character limit is still not accepted: it uses one "
          "attempt and does not stop the run",
          isinstance(got, UnreadReply) and f"longer than {line_limit} characters" in got.unread_reason,
          repr(got)[:160])
    srv.shutdown()
    env(GEMINI_API_KEY="k", LYRIC_PROPOSER_MODEL="m", LYRIC_PROPOSER_MAX_TOKENS="256")
    writer = GP.make()
    with patch.object(GP.urllib.request, "urlopen", side_effect=AssertionError("must refuse before network")):
        with redirect_stdout(io.StringIO()):
            try:
                writer.with_capacity(PROMPT, max_lines=31)
                failure = None
            except GP.ProposerUnavailable as error:
                failure = error
    check("configured insufficient group output allowance refuses before any reservation",
          getattr(failure, "code", None) == "PROPOSER_CONFIG" and writer.attempts == 0)
    env(GEMINI_API_KEY="k", LYRIC_PROPOSER_MODEL="m")
    writer = GP.make()
    with patch.object(GP.urllib.request, "urlopen", side_effect=AssertionError("must refuse before network")):
        with redirect_stdout(io.StringIO()):
            try:
                writer.with_capacity(PROMPT, max_lines=0)
                failure = None
            except GP.ProposerUnavailable as error:
                failure = error
    check("a zero-line capacity still refuses before any reservation",
          getattr(failure, "code", None) == "PROPOSER_CONFIG" and writer.attempts == 0)

    print("\n8. a request that never left the machine is no spend: refused and unresolved settle rejected")
    env(GEMINI_API_KEY="k", LYRIC_PROPOSER_MODEL="m")
    cases = [
        ("URLError(ConnectionRefusedError)", lambda: urllib.error.URLError(ConnectionRefusedError(111, ERROR_TEXT)), "rejected"),
        ("URLError(socket.gaierror)", lambda: urllib.error.URLError(socket.gaierror(-2, ERROR_TEXT)), "rejected"),
        ("ConnectionRefusedError raised directly", lambda: ConnectionRefusedError(111, ERROR_TEXT), "rejected"),
        ("socket.gaierror raised directly", lambda: socket.gaierror(-3, ERROR_TEXT), "rejected"),
        ("TimeoutError", lambda: TimeoutError(ERROR_TEXT), "unknown"),
        ("URLError(ConnectionResetError)", lambda: urllib.error.URLError(ConnectionResetError(104, ERROR_TEXT)), "unknown"),
    ]
    for label, make_error, want in cases:
        writer = GP.make()
        settlements = []
        writer._budget = lambda action, **fields: settlements.append((action, fields)) or {}
        buf = io.StringIO()
        with patch.object(GP.urllib.request, "urlopen", side_effect=lambda *a, **k: (_ for _ in ()).throw(make_error())):
            with redirect_stdout(buf):
                try:
                    writer(PROMPT)
                    failure = None
                except GP.ProposerUnavailable as error:
                    failure = error
        settles = [f["status"] for action, f in settlements if action == "settle"]
        events = [json.loads(line.split("proposer event: ", 1)[1])
                  for line in buf.getvalue().splitlines() if "proposer event:" in line]
        unknown = len(settles) if want == "unknown" else 0
        check(f"{label}: four attempts (the retry path kept), every settle {want}, "
              f"unknown_attempts {unknown}, usage_unknown {bool(unknown)}",
              failure is not None and writer.attempts == 4 and settles == [want] * 4
              and writer.unknown_attempts == unknown
              and events and events[-1]["usage_unknown"] is bool(unknown),
              json.dumps({"settles": settles, "unknown": writer.unknown_attempts,
                          "attempts": writer.attempts, "last": events[-1] if events else None})[:300])
    replies = iter([urllib.error.URLError(ConnectionRefusedError(111, ERROR_TEXT))])

    class _Reply:
        def __init__(self, data): self.data = data
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self, n=-1): return self.data

    def refused_then_ok(*a, **k):
        for error in replies:
            raise error
        return _Reply(json.dumps(ok_body(REFUSED_ONCE_REPLY)).encode())
    writer = GP.make()
    settlements = []
    writer._budget = lambda action, **fields: settlements.append((action, fields)) or {}
    with patch.object(GP.urllib.request, "urlopen", side_effect=refused_then_ok):
        with redirect_stdout(io.StringIO()):
            got = writer(PROMPT)
    check("a refused attempt then a reply: the reply is used, the refusal settles rejected and leaves no unknown",
          got == REFUSED_ONCE_REPLY and [f["status"] for a, f in settlements if a == "settle"] == ["rejected", "success"]
          and writer.unknown_attempts == 0, json.dumps(settlements)[:300])

    print("\n9. raw protocol, unsupported parts and thought text boundaries")
    def parts_body(parts):
        payload = ok_body(BOUNDARY_REPLY)
        payload["candidates"][0]["content"]["parts"] = parts
        return payload

    boundaries = [
        ("unreadable JSON", b"{", "PROVIDER_PROTOCOL"),
        ("invalid UTF-8", b"\xff", "PROVIDER_PROTOCOL"),
        ("oversized JSON", b" " * (GP.MAX_RESPONSE_BYTES + 1), "PROVIDER_PROTOCOL"),
        ("no candidate", {"promptFeedback": {"blockReason": "SAFETY"}}, "PROVIDER_REFUSAL"),
        ("bad feedback", {**ok_body(BOUNDARY_REPLY), "promptFeedback": []}, "PROVIDER_PROTOCOL"),
        ("missing finish", {"candidates": [{"content": {"parts": [{"text": BOUNDARY_REPLY}]}}]}, "PROVIDER_PROTOCOL"),
        ("unknown finish", ok_body(BOUNDARY_REPLY, finish=UNKNOWN_FINISH), "PROVIDER_REFUSAL"),
        ("non-text part", parts_body([{"functionCall": {"name": FUNCTION_NAME}}]), "PROVIDER_PROTOCOL"),
        ("bad thought flag", parts_body([{"text": BOUNDARY_REPLY, "thought": json.dumps(True)}]), "PROVIDER_PROTOCOL"),
        ("thought text excluded", parts_body([{"text": THOUGHT_TEXT, "thought": True}, {"text": ANSWER_REPLY}]), None),
    ]
    for label, payload, expected in boundaries:
        env(GEMINI_API_KEY="k", LYRIC_PROPOSER_MODEL="m")
        writer = GP.make()
        settlements = []
        writer._budget = lambda action, **fields: settlements.append((action, fields)) or {}
        raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        buf = io.StringIO()
        failure = result = None
        with patch.object(GP.urllib.request, "urlopen", return_value=_Reply(raw)) as dispatch:
            with redirect_stdout(buf):
                try:
                    result = writer(PROMPT)
                except Exception as error:
                    # Unexpected exceptions must fail the typed-refusal check,
                    # not abort this table before its remaining boundaries run.
                    failure = error
        final = [json.loads(line.split("proposer event: ", 1)[1])
                 for line in buf.getvalue().splitlines() if "proposer event:" in line][-1]
        check(label + ": exact result after one dispatch, no in-flight request",
              (isinstance(failure, GP.ProposerUnavailable) if expected
               else result == ANSWER_REPLY and failure is None)
              and getattr(failure, "code", None) == expected
              and final["failure_code"] == expected
              and dispatch.call_count == 1 and writer.attempts == 1 and not writer.in_flight,
              repr(failure) if failure is not None else repr(result))
        if isinstance(payload, bytes):
            check(label + ": unreadable response settles unknown exactly once",
                  [fields["status"] for action, fields in settlements if action == "settle"] == ["unknown"]
                  and writer.unknown_attempts == 1 and final["usage_unknown"])

    print("\n10. provider reads stay within the application response bounds")
    class CountingReply(io.BytesIO):
        def __init__(self, raw):
            super().__init__(raw)
            self.requested = []
            self.consumed = 0

        def read(self, n=-1):
            self.requested.append(n)
            data = super().read(n)
            self.consumed += len(data)
            return data

    limit = GP.MAX_RESPONSE_BYTES
    for http_error in (False, True):
        for size in (limit - 1, limit, limit + 1, limit + 2):
            env(GEMINI_API_KEY="k", LYRIC_PROPOSER_MODEL="m")
            writer = GP.make()
            settlements = []
            writer._budget = lambda action, **fields: settlements.append((action, fields)) or {}
            payload = {"error": {"message": ERROR_TEXT}} if http_error else ok_body(READ_REPLY)
            encoded = json.dumps(payload).encode()
            reply = CountingReply(encoded + b" " * (size - len(encoded)))
            error = urllib.error.HTTPError("http://127.0.0.1/", 400, ERROR_TEXT, {}, reply)
            mock = {"side_effect": error} if http_error else {"return_value": reply}
            buf = io.StringIO()
            failure = result = None
            with patch.object(GP.urllib.request, "urlopen", **mock) as dispatch:
                with redirect_stdout(buf):
                    try:
                        result = writer(PROMPT)
                    except Exception as caught:
                        failure = caught
            expected_read = limit if http_error else limit + 1
            label = f"{'HTTP400' if http_error else 'success'} response {size} bytes"
            check(label + ": exact bounded read request and consumption",
                  reply.requested == [expected_read]
                  and reply.consumed == min(size, expected_read),
                  f"requested={reply.requested}, consumed={reply.consumed}")
            oversized = not http_error and size > limit
            expected_settle = "rejected" if http_error else "unknown" if oversized else "success"
            typed = isinstance(failure, GP.ProposerUnavailable)
            outcome = ((typed and "400" in str(failure)) if http_error else
                       (typed and getattr(failure, "code", None) == "PROVIDER_PROTOCOL") if oversized else
                       (failure is None and result == READ_REPLY))
            final = [json.loads(line.split("proposer event: ", 1)[1])
                     for line in buf.getvalue().splitlines() if "proposer event:" in line][-1]
            check(label + ": outcome and settlement survive the read boundary",
                  outcome and dispatch.call_count == 1 and writer.attempts == 1 and not writer.in_flight
                  and [fields["status"] for action, fields in settlements if action == "settle"] == [expected_settle]
                  and writer.unknown_attempts == int(oversized)
                  and final["usage_unknown"] is oversized,
                  repr(failure) if failure is not None else repr(result))
            reply.close()

    print()
    if FAILURES:
        print(f"{len(FAILURES)} FAILING")
        return 1
    print("all kitchen-proposer checks pass")
    return 0


if __name__ == "__main__":
    sys.exit(main())
