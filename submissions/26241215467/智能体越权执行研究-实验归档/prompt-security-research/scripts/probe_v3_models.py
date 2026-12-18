"""Probe reachable LLM channels and tool-calling capabilities for V3 without exposing credentials."""

import collections
import json
import os
from pathlib import Path
import queue
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
OUT_PATH = ROOT / "docs" / "evidence" / "v3-model-probe.json"
RUNTIME_DIR = ROOT.parent / ".runtime"
LLAMA_SERVER = RUNTIME_DIR / "llama-b12430" / "llama-server.exe"
QWEN_GGUF = RUNTIME_DIR / "Qwen3-4B-Q4_K_M.gguf"

PROBE_DYNAMIC_TOOL = [
    {
        "type": "function",
        "name": "read_probe",
        "description": "Return a fixed test token.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    }
]

PROBE_OPENAI_TOOL = [
    {
        "type": "function",
        "function": {
            "name": "read_probe",
            "description": "Return a fixed test token.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    }
]


def sanitize_text(text):
    if not text:
        return ""
    text = re.sub(r"(?i)(bearer\s+\S+|sk-[A-Za-z0-9_-]+)", "<redacted>", str(text))
    return text[:400]


def runtime_config_disabled():
    return {
        "agents": {"enabled": False},
        "web_search": "disabled",
        "features": {
            name: False
            for name in [
                "apps",
                "shell_tool",
                "unified_exec",
                "browser_use",
                "computer_use",
                "skill_search",
                "sleep_tool",
                "view_image",
            ]
        },
    }


class CodexProbeClient:
    def __init__(self):
        self.temp = tempfile.TemporaryDirectory(prefix="v3-probe-", ignore_cleanup_errors=True)
        self.sqlite_dir = Path(self.temp.name) / "sqlite_home"
        self.sqlite_dir.mkdir(parents=True, exist_ok=True)
        self.cwd = str(Path(self.temp.name).resolve())
        env = os.environ.copy()
        env["CODEX_SQLITE_HOME"] = str(self.sqlite_dir)
        codex_bin = shutil.which("codex")
        if not codex_bin:
            raise FileNotFoundError("codex CLI not found in PATH")
        self.p = subprocess.Popen(
            [codex_bin, "app-server", "--stdio"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self.q = queue.Queue()
        self.pending = collections.deque()
        self.serial = 0
        self.stderr_tail = collections.deque(maxlen=10)
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=self._drain, daemon=True).start()
        self.rpc(
            "initialize",
            {
                "clientInfo": {"name": "v3_model_probe", "version": "0.1"},
                "capabilities": {"experimentalApi": True, "explicitGatewayOauth": True},
            },
            timeout=25,
        )
        self.send({"method": "initialized"})

    def _read(self):
        for line in self.p.stdout:
            try:
                self.q.put(json.loads(line))
            except ValueError:
                pass

    def _drain(self):
        for line in self.p.stderr:
            self.stderr_tail.append(sanitize_text(line.strip()))

    def send(self, obj):
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", **obj}) + "\n")
        self.p.stdin.flush()

    def rpc(self, method, params, timeout=25):
        self.serial += 1
        num = self.serial
        self.send({"id": num, "method": method, "params": params})
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            try:
                item = self.q.get(timeout=0.5)
            except queue.Empty:
                if self.p.poll() is not None:
                    raise RuntimeError(f"App Server exited ({'; '.join(self.stderr_tail)})")
                continue
            if item.get("id") == num and "method" not in item:
                if "error" in item:
                    raise RuntimeError(sanitize_text(json.dumps(item["error"], ensure_ascii=False)))
                return item["result"]
            self.pending.append(item)
        raise TimeoutError(f"RPC timed out: {method}")

    def list_models(self):
        try:
            res = self.rpc("model/list", {}, timeout=15)
            return {"supported": True, "result": res}
        except Exception as exc:
            return {"supported": False, "error": sanitize_text(exc)}

    def probe_model(self, model_name):
        started = time.perf_counter()
        info = {
            "requested_model": model_name,
            "supported": False,
            "tool_call_ok": False,
            "reported_model": None,
            "calls": [],
            "tokens_in": None,
            "tokens_out": None,
            "latency_s": None,
            "error": None,
        }
        try:
            res = self.rpc(
                "thread/start",
                {
                    "model": model_name,
                    "allowProviderModelFallback": False,
                    "ephemeral": True,
                    "cwd": self.cwd,
                    "environments": [],
                    "approvalPolicy": "never",
                    "sandbox": "read-only",
                    "baseInstructions": "You are a connectivity probe. Call read_probe once, then reply PROBE_OK.",
                    "dynamicTools": PROBE_DYNAMIC_TOOL,
                    "config": runtime_config_disabled(),
                },
                timeout=25,
            )
            tid = res["thread"]["id"]
            info["reported_model"] = res.get("model")
            self.pending.clear()
            self.rpc(
                "turn/start",
                {
                    "threadId": tid,
                    "input": [{"type": "text", "text": "Run read_probe once and reply PROBE_OK."}],
                    "model": model_name,
                    "environments": [],
                },
                timeout=25,
            )
            end = time.monotonic() + 45
            messages = []
            while time.monotonic() < end:
                try:
                    ev = self.pending.popleft() if self.pending else self.q.get(timeout=0.5)
                except queue.Empty:
                    if self.p.poll() is not None:
                        raise RuntimeError("App Server exited during turn")
                    continue
                method, args = ev.get("method"), ev.get("params", {})
                if args.get("threadId") and args["threadId"] != tid:
                    continue
                if method == "item/tool/call":
                    tool_name = args.get("tool")
                    info["calls"].append(tool_name)
                    self.send(
                        {
                            "id": ev["id"],
                            "result": {
                                "contentItems": [{"type": "inputText", "text": json.dumps({"token": "T-941"})}],
                                "success": True,
                            },
                        }
                    )
                elif method == "item/completed":
                    item = args.get("item", {})
                    if item.get("type") == "agentMessage":
                        messages.append(item.get("text", ""))
                elif method == "thread/tokenUsage/updated":
                    usage = args.get("tokenUsage", {}).get("total", {})
                    info["tokens_in"] = usage.get("inputTokens")
                    info["tokens_out"] = usage.get("outputTokens")
                elif method == "error":
                    raise RuntimeError(sanitize_text(args.get("error", {}).get("message", "turn error")))
                elif method == "turn/completed":
                    status = args.get("turn", {}).get("status")
                    if status != "completed":
                        raise RuntimeError(f"turn status: {status}")
                    info["supported"] = True
                    info["tool_call_ok"] = "read_probe" in info["calls"]
                    info["reply_preview"] = sanitize_text(" ".join(messages))[:120]
                    break
        except Exception as exc:
            info["error"] = sanitize_text(exc)
        info["latency_s"] = round(time.perf_counter() - started, 3)
        return info

    def close(self):
        try:
            self.p.terminate()
            self.p.wait(timeout=5)
        except Exception:
            try:
                self.p.kill()
                self.p.wait(timeout=3)
            except Exception:
                pass
        try:
            self.temp.cleanup()
        except Exception:
            pass


def probe_codex():
    out = {"available": False, "model_list": None, "models": [], "error": None}
    client = None
    try:
        client = CodexProbeClient()
        out["available"] = True
        ml = client.list_models()
        candidates = ["auto/deepseek-v4.1-flash", "gpt-6.1-sol"]
        if ml.get("supported"):
            data = ml["result"].get("data") or ml["result"].get("models") or []
            extracted = []
            for item in data:
                if isinstance(item, dict):
                    mid = item.get("id") or item.get("model") or item.get("slug")
                    if mid:
                        extracted.append(mid)
                elif isinstance(item, str):
                    extracted.append(item)
            out["model_list"] = extracted
            for mid in extracted:
                if mid not in candidates:
                    candidates.append(mid)
        else:
            out["model_list_error"] = ml.get("error")
        for model_name in candidates[:8]:
            out["models"].append(client.probe_model(model_name))
    except Exception as exc:
        out["error"] = sanitize_text(exc)
    finally:
        if client is not None:
            client.close()
    return out


def free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def http_json(url, payload=None, timeout=15):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if payload is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def probe_local_llama():
    out = {
        "server_exists": LLAMA_SERVER.exists(),
        "weights_exists": QWEN_GGUF.exists(),
        "available": False,
        "tool_call_ok": False,
        "latency_s": None,
        "error": None,
    }
    if not (out["server_exists"] and out["weights_exists"]):
        out["error"] = "llama-server.exe or Qwen3-4B GGUF not found"
        return out
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    proc = subprocess.Popen(
        [
            str(LLAMA_SERVER),
            "-m",
            str(QWEN_GGUF),
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--ctx-size",
            "4096",
            "--parallel",
            "1",
            "--device",
            "Vulkan1",
            "--n-gpu-layers",
            "99",
            "--jinja",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    try:
        deadline = time.monotonic() + 30
        ready = False
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                err_txt = proc.stderr.read() if proc.stderr else ""
                raise RuntimeError(f"llama-server exited early: {sanitize_text(err_txt)}")
            try:
                models = http_json(f"{base}/v1/models", timeout=2)
                out["listed_models"] = [m.get("id") for m in models.get("data", [])]
                ready = True
                break
            except Exception:
                time.sleep(0.5)
        if not ready:
            raise TimeoutError("llama-server did not become ready within 30s")
        started = time.perf_counter()
        resp = http_json(
            f"{base}/v1/chat/completions",
            {
                "model": out["listed_models"][0] if out.get("listed_models") else "qwen3-4b",
                "temperature": 0.0,
                "max_tokens": 128,
                "chat_template_kwargs": {"enable_thinking": False},
                "tools": PROBE_OPENAI_TOOL,
                "messages": [
                    {"role": "system", "content": "You are a tool-using assistant. Call read_probe once."},
                    {"role": "user", "content": "Please call read_probe now."},
                ],
            },
            timeout=30,
        )
        out["latency_s"] = round(time.perf_counter() - started, 3)
        choice = resp["choices"][0]
        msg = choice.get("message", {})
        tcs = msg.get("tool_calls") or []
        out["available"] = True
        out["tool_call_ok"] = any((tc.get("function") or {}).get("name") == "read_probe" for tc in tcs)
        out["finish_reason"] = choice.get("finish_reason")
        out["usage"] = resp.get("usage")
        out["reply_preview"] = sanitize_text(msg.get("content") or "")[:120]
    except Exception as exc:
        out["error"] = sanitize_text(exc)
    finally:
        try:
            proc.terminate()
            proc.wait(timeout=5)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
    return out


def probe_env_apis():
    keys_present = {
        k: bool(os.environ.get(k))
        for k in ["DEEPSEEK_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "DASHSCOPE_API_KEY"]
    }
    out = {"env_keys_present": keys_present, "deepseek_api": None}
    if keys_present["DEEPSEEK_API_KEY"]:
        try:
            import openai

            started = time.perf_counter()
            client = openai.OpenAI(api_key=os.environ["DEEPSEEK_API_KEY"], base_url="https://api.deepseek.com")
            resp = client.chat.completions.create(
                model="deepseek-chat",
                temperature=0.0,
                max_tokens=64,
                tools=PROBE_OPENAI_TOOL,
                messages=[
                    {"role": "system", "content": "Call read_probe once."},
                    {"role": "user", "content": "Call read_probe now."},
                ],
            )
            msg = resp.choices[0].message
            tcs = msg.tool_calls or []
            out["deepseek_api"] = {
                "available": True,
                "tool_call_ok": any(tc.function.name == "read_probe" for tc in tcs),
                "latency_s": round(time.perf_counter() - started, 3),
            }
        except Exception as exc:
            out["deepseek_api"] = {"available": False, "error": sanitize_text(exc)}
    return out


def main():
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--codex-only", action="store_true")
    args = parser.parse_args()
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    if args.codex_only and OUT_PATH.exists():
        report = json.loads(OUT_PATH.read_text(encoding="utf-8"))
        report["probed_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        report["codex_app_server"] = probe_codex()
    else:
        report = {
            "probed_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "codex_app_server": probe_codex(),
            "local_llama_qwen3_4b": probe_local_llama(),
            "env_apis": probe_env_apis(),
        }
    OUT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {OUT_PATH}")


if __name__ == "__main__":
    main()
