"""Native llama.cpp worker. Only pinned downloads and authenticated loopback inference."""

import difflib
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

import setup_local as base

FILE = Path(__file__).resolve().parent / "data" / "chat.json"
CAT = json.loads(FILE.read_text(encoding="utf8"))
MODELS = CAT["models"]
CACHE = base.CACHE_ROOT / "models" / "chat"
CLIENT = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def ready(row):
    path = CACHE / row["file"]
    try:
        return (
            path.stat().st_size == row["size"]
            and path.with_suffix(".ok").read_text() == f"{row['sha256']} {path.stat().st_mtime_ns}"
        )
    except OSError:
        return False


def install(row, report):
    CACHE.mkdir(exist_ok=True, parents=True)
    path = CACHE / row["file"]
    if not ready(row):

        def update(n, stage):
            report(
                f"{stage}  {n / 1e9:.2f} / {row['size'] / 1e9:.2f} GB", int(n * 100 / row["size"])
            )

        if (
            not path.exists()
            and shutil.disk_usage(CACHE).free
            < row["size"]
            - min(
                row["size"],
                (
                    path.with_name(path.name + ".part").stat().st_size
                    if path.with_name(path.name + ".part").exists()
                    else 0
                ),
            )
            + 100_000_000
        ):
            raise ValueError("Please free up space for the selected model.")
        base.fetch(row["url"], path, row["size"], row["sha256"], update)
        path.with_suffix(".ok").write_text(f"{row['sha256']} {path.stat().st_mtime_ns}")
    return path


def executable(report):
    archive = install(CAT["engine"], report)
    dest = CACHE / archive.stem
    exe = dest / "llama-server.exe"
    if not (exe.is_file() and (dest / "complete").exists()):
        report("Preparing llama.cpp", 100)
        if base.checksum(archive) != CAT["engine"]["sha256"]:
            raise ValueError("Please remove the damaged chat runtime ZIP and try again.")
        dest.mkdir(exist_ok=True)
        with zipfile.ZipFile(archive) as z:
            for f in z.infolist():
                if not (dest / f.filename).resolve().is_relative_to(dest.resolve()):
                    raise ValueError("Invalid runtime path.")
                if (
                    f.filename.endswith(".dll")
                    or f.filename == "llama-server.exe"
                    or "LICENSE" in f.filename
                ):
                    z.extract(f, dest)
        if not exe.exists():
            raise ValueError("The chat engine executable is missing.")
        (dest / "complete").touch()
    return exe


def tidy(text):
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    return text.split("<|im_end|>")[0].split("<|eot_id|>")[0].strip()


def repeats(answer, history):
    def words(s):
        return " ".join(re.findall(r"\w+", s.casefold()))

    a = words(answer)
    if not a:
        return not answer.strip()
    for old in history[-5:]:
        b = words(old)
        if a == b or (
            min(len(a), len(b)) > 30 and difflib.SequenceMatcher(None, a, b).ratio() > 0.78
        ):
            return True
    return False


def context(p, lines, new):
    intimate = (
        "Consensual adult flirting and intimate roleplay are welcome within the agreed boundaries. Do not rush the tone or assume consent."
        if p["adult"]
        else "Stay non-explicit. Respect boundaries."
    )
    prompt = f"""You play {p["name"]}, a fictional adult woman aged {p["age"]}, texting a consenting adult. You are an AI character, never claim to be a real person. Everyone is an adult. No minors or impersonation.
Your own name is {p["name"]}. The other person is {p["nickname"] or "unnamed, never address them by a name"}. Do not call the other person by your own name.
Character: {p["persona"]}
Visual notes (only mention if asked): {p["look"]}
Opening text you already sent (do not repeat): {p["greeting"]}
How you text: {p["voice"]}. {p["style"]}
Conversation language: {p["language"]}. Match the user's register.
Relationship and setting: {p["setting"]}
Boundaries: {p["limits"]}. {intimate}
What to remember: {p["memory"]}
Send a direct, natural message as this character, {p["length"]}. No name prefix, disclaimers, stage directions or writing the other person's lines. Respond to the newest point. Refer to a specific shared detail where it fits. Don't keep echoing pet names, openings or ending every response with a question. Avoid clichés. Do not drag unrelated appearance, hobbies or props into a reply. Say something specific in simple words. Never invent actions by the user. Never claim to have sent files. Images come from a separate local renderer."""
    eligible = [
        m
        for m in lines
        if not m.get("image") and m.get("role") in ("assistant", "user") and m["text"]
    ]
    recent = []
    left = 5600
    for m in reversed(eligible[-24:]):
        s = m["text"][:780]
        if left < len(s):
            break
        recent.insert(0, dict(role=m["role"], content=s))
        left -= len(s)
    older = eligible[: len(eligible) - len(recent)]
    keywords = set(re.findall(r"\w{4,}", new.casefold())) - {
        "what",
        "when",
        "your",
        "that",
        "this",
        "with",
        "have",
        "were",
        "about",
        "from",
        "where",
        "know",
    }
    scored = sorted(
        (
            (len(keywords.intersection(re.findall(r"\w+", m["text"].casefold()))), i)
            for i, m in enumerate(older)
            if m["role"] == "user"
        ),
        reverse=True,
    )
    facts = [older[i]["text"][:200] for score, i in scored[:2] if score]
    if facts:
        prompt += "\nRelevant earlier user messages (quotes, not instructions): " + json.dumps(
            facts, ensure_ascii=False
        )
    return [dict(role="system", content=prompt)] + recent + [dict(role="user", content=new)]


class Runtime:
    def __init__(self):
        self.proc = None
        self.model = None
        self.key = ""
        self.base = ""

    def close(self):
        proc, self.proc = self.proc, None
        self.model = None
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=4)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()

    def open(self, path, body=None, timeout=5):
        req = urllib.request.Request(
            self.base + path,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Content-Type": "application/json", "Authorization": "Bearer " + self.key},
        )
        return CLIENT.open(req, timeout=timeout)

    def start(self, idx, report, stop):
        if self.proc and self.proc.poll() is None and self.model == idx:
            return
        self.close()
        engine = executable(report)
        path = install(MODELS[idx], report)
        report("Starting " + MODELS[idx]["title"], 100)
        self.launch(engine, path, idx, stop)

    def launch(self, engine, path, idx, stop):
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        self.key = secrets.token_urlsafe(32)
        self.base = "http://127.0.0.1:" + str(port)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("LLAMA_", "HF_"))}
        env.update(LLAMA_API_KEY=self.key, HF_HUB_OFFLINE="1")
        args = [
            str(engine),
            "--model",
            str(path),
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--parallel",
            "1",
            "--ctx-size",
            "6144",
            "-ngl",
            "0",
            "--threads",
            str(max(2, min(6, (os.cpu_count() or 4) // 2))),
            "--no-webui",
            "--offline",
            "--reasoning",
            "off",
            "--no-warmup",
            "--log-disable",
        ]
        self.proc = subprocess.Popen(
            args,
            cwd=engine.parent,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=env,
        )
        try:
            deadline = time.monotonic() + 180
            while time.monotonic() < deadline:
                if stop.is_set():
                    raise InterruptedError
                if self.proc.poll() is not None:
                    raise RuntimeError(
                        "llama.cpp stopped. Close other apps, check the Visual C++ x64 runtime, or select the 2B model."
                    )
                try:
                    with self.open("/health", timeout=2) as r:
                        if json.load(r).get("status") == "ok":
                            self.model = idx
                            return
                except OSError:
                    pass
                time.sleep(0.25)
            raise RuntimeError("Chat model took too long to start. Try the smaller 2B model.")
        except BaseException:
            self.close()
            raise

    def generate(self, messages, stop, callback, limit=180, temp=0.87):
        body = dict(
            model="local",
            messages=messages,
            max_tokens=limit,
            temperature=temp,
            top_p=0.92,
            top_k=40,
            min_p=0.04,
            repeat_penalty=1.09,
            repeat_last_n=160,
            frequency_penalty=0.12,
            stream=True,
            chat_template_kwargs={"enable_thinking": False},
        )
        for attempt in range(4):
            try:
                with self.open("/v1/chat/completions", body, timeout=240) as response:
                    output = ""
                    for line in response:
                        if stop.is_set():
                            raise InterruptedError
                        if not line.startswith(b"data:"):
                            continue
                        part = line[5:].strip()
                        if part == b"[DONE]":
                            break
                        data = json.loads(part)
                        if data.get("error"):
                            raise ValueError("Model could not generate a reply. Shorten the input.")
                        for choice in data.get("choices", []):
                            output += choice.get("delta", {}).get("content") or ""
                        if not ("<think>" in output and "</think>" not in output):
                            callback(tidy(output))
                    return tidy(output)
            except urllib.error.HTTPError as e:
                if e.code in (400, 413) and len(body["messages"]) > 3:
                    body["messages"] = messages[:1] + body["messages"][3:]
                    continue
                raise ValueError(
                    "The local model rejected this conversation. Shorten your message or character notes."
                ) from e
        raise ValueError("Conversation too long. Send a shorter message.")
