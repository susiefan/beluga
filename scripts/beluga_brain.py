"""The model behind Beluga, interchangeable: your own Claude Code (`claude -p`) or your own Codex (`codex exec`).

Everything in Beluga that needs a model goes through this file, and only this file knows which one it is:

  job(prompt, system, server)      a task on the Mac: the command to start, and how to read what it prints
  ask(system, content, size)       one question with words and pictures, no tools, one answer as text

Both run with your own sign-in, may use Beluga's tools and nothing else, and save no conversation of their own.
Beluga reads one kind of message, the one Claude Code prints; Codex's events are turned into it here, so memory,
history, workflows and the panel never need to know the difference.

To add another backend: make a class with the same five methods (find, job, ask, model, trouble) and put it in BRAINS.

The choice is in STATE/brain.json, made in Beluga's menu under "Runs on", or BELUGA_BRAIN=claude|codex for one run.
Without a choice, it's the first one installed. Beluga never switches by itself after you chose: that would send your
screen to another company.
"""
import base64
import glob
import json
import os
import re
import shutil
import subprocess
import tempfile

STATE = os.environ.get("BELUGA_STATE") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "memory")
CHOICE = os.path.join(STATE, "brain.json")


def clean_env():
    """Without what a parent Claude or Codex app may have set: each one must use its own sign-in. An app opened from the Finder doesn't know where
    Homebrew and npm put programs, and a command-line Codex needs the Node.js beside it."""
    mine = ("CLAUDE", "ANTHROPIC_", "OPENAI_", "CODEX_")
    env = {k: v for k, v in os.environ.items() if not k.startswith(mine) or k == "CODEX_HOME"}
    path = env.get("PATH", "/usr/bin:/bin:/usr/sbin:/sbin").split(":")
    env["PATH"] = ":".join(path + [p for p in ("/opt/homebrew/bin", "/usr/local/bin", os.path.expanduser("~/.local/bin")) if p not in path])
    return env


def _first(override, places, command):
    if os.environ.get(override):
        return os.environ[override]
    for place in places:
        found = [p for p in glob.glob(os.path.expanduser(place)) if os.access(p, os.X_OK)]
        if found:
            return max(found, key=os.path.getmtime)
    return shutil.which(command)


def _short(text, n=200):
    text = " ".join(str(text or "").split())
    return text if len(text) <= n else text[:n - 1] + "…"


class Job(object):
    """One task: what to start, what to give it, and how to read each line it prints."""

    def __init__(self, cmd, cwd, feed=b"", read=None, files=()):
        self.cmd, self.cwd, self.feed, self.files, self.error = cmd, cwd, feed, list(files), ""
        self._read = read or (lambda job, msg: [msg])

    def start(self):
        os.makedirs(self.cwd, exist_ok=True)
        self.proc = subprocess.Popen(self.cmd, cwd=self.cwd, env=clean_env(), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, start_new_session=True)
        try:
            self.proc.stdin.write(self.feed)
            self.proc.stdin.close()
        except OSError:
            pass                                            # it stopped at once; its own message says why
        return self.proc

    def read(self, line):
        """One printed line -> the messages it stands for."""
        try:
            msg = json.loads(line)
        except ValueError:
            return []
        return self._read(self, msg) if isinstance(msg, dict) else []

    def done(self):
        for path in self.files:
            try:
                os.remove(path)
            except OSError:
                pass


def _private(text, suffix=".md"):
    """A file only this user can read, for instructions that hold memory. Removed when the job is done."""
    fd, path = tempfile.mkstemp(suffix=suffix, prefix="beluga-")
    with os.fdopen(fd, "wb") as f:
        f.write(text if isinstance(text, bytes) else text.encode())
    return path


class Claude(object):
    name, title, company = "claude", "Claude Code", "Anthropic"

    @staticmethod
    def find():
        return _first("BELUGA_CLAUDE_BIN", ["~/Library/Application Support/Claude/claude-code/*/*/claude.app/Contents/MacOS/claude",
                                            "~/.local/bin/claude", "~/.claude/local/claude", "/usr/local/bin/claude", "/opt/homebrew/bin/claude"], "claude")

    @staticmethod
    def model(size="main"):
        return "haiku" if size == "quick" else os.environ.get("BELUGA_MODEL", "sonnet")

    def job(self, prompt, system, server):
        config = os.path.join(STATE, "mcp.json")
        with open(config, "w") as f:
            json.dump({"mcpServers": {"beluga": server}}, f, indent=2)
        return Job([self.find(), "-p", "\n" + prompt if prompt.startswith("-") else prompt,      # a pasted list isn't an option
                   
                    "--no-session-persistence",              # it keeps nothing: the conversation lives in Beluga's memory
                    "--output-format", "stream-json", "--verbose",
                    "--model", self.model(),
                    "--tools", "",
                    "--mcp-config", config, "--strict-mcp-config",
                    "--allowedTools", "mcp__beluga",
                    "--permission-mode", "dontAsk",
                    "--system-prompt", system], os.path.join(STATE, "claude-cwd"))

    def ask(self, system, content, size="main", seconds=180):
        message = {"type": "user", "message": {"role": "user", "content": content}}
        run = subprocess.run([self.find(), "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
                              "--tools", "", "--system-prompt", system, "--model", self.model(size), "--no-session-persistence"],
                             input=(json.dumps(message) + "\n").encode(), env=clean_env(), timeout=seconds,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=tempfile.gettempdir())
        why = run.stderr.decode("utf-8", "replace")
        for line in run.stdout.decode("utf-8", "replace").splitlines():
            m = json.loads(line) if line.startswith("{") else {}
            if m.get("type") == "result":
                if not m.get("is_error") and m.get("result"):
                    return m["result"].strip()
                why = m.get("result") or why
        raise RuntimeError(self.trouble(why) or "Claude Code didn't answer.")

    @staticmethod
    def trouble(text):
        if re.search(r"Not logged in|no_credential|/login|auth login|Failed to authenticate|authentication_error|OAuth (token|session)|Login expired", text or "", re.I):
            return "Claude Code isn't signed in. In the Beluga menu, choose Runs on, then Claude Code."
        return _short(text)


class Codex(object):
    name, title, company = "codex", "Codex", "OpenAI"
    # Codex is a coding agent, so its own ways of acting are switched off: what is left is Beluga's tools.
    OFF = ("shell_tool", "unified_exec", "apps", "plugins", "remote_plugin", "multi_agent", "view_image", "image_generation", "browser_use",
           "browser_use_external", "in_app_browser", "computer_use", "sleep_tool", "tool_suggest", "goals", "hooks", "shell_snapshot",
           "skill_mcp_dependency_install", "workspace_dependencies")
    MODELS = {"main": ("gpt-6.1-terra", "gpt-5.6-terra"), "quick": ("gpt-6-luna", "gpt-5.6-luna")}   # first one the account has
    _known = {}

    @staticmethod
    def find():
        return _first("BELUGA_CODEX_BIN", ["/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin/codex",
                                           "/Applications/Codex.app/Contents/Resources/codex", "~/.local/bin/codex", "/usr/local/bin/codex",
                                           "/opt/homebrew/bin/codex"], "codex")

    @classmethod
    def model(cls, size="main"):
        """The model for this size that the account offers. Empty means Codex's own default."""
        chosen = os.environ.get("BELUGA_CODEX_MODEL")
        if chosen and size == "main":
            return chosen
        try:
            with open(os.path.join(os.environ.get("CODEX_HOME") or os.path.expanduser("~/.codex"), "models_cache.json")) as f:
                offered = {m.get("slug") for m in json.load(f).get("models", [])}
        except (OSError, ValueError):
            return ""
        return next((m for m in cls.MODELS[size] if m in offered), "")

    def _switches(self):
        """The switches this version of Codex knows: an unknown one would stop it."""
        path = self.find()
        key = (path, os.path.getmtime(path))
        if key not in self._known:
            def said(*args):
                r = subprocess.run([path] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, env=clean_env(), timeout=20)
                if r.returncode in (126, 127):
                    raise RuntimeError("Codex couldn't start: %s" % _short(r.stderr.decode("utf-8", "replace"), 120))
                return r.stdout.decode("utf-8", "replace")
            options = said("exec", "--help")
            missing = [o for o in ("--ignore-user-config", "--ephemeral") if o not in options]
            if missing:
                raise RuntimeError("This Codex is too old for Beluga. Update Codex, then try again.")
            features = {line.split()[0] for line in said("features", "list").splitlines() if line.strip()}
            self._known[key] = ["--no-subagents"] * ("--no-subagents" in options) + [x for f in self.OFF if f in features for x in ("--disable", f)]
        return self._known[key]

    def _cmd(self, instructions, size, extra=()):
        q = lambda value: json.dumps(value, ensure_ascii=False)      # a JSON string or list is also valid TOML
        model = self.model(size)
        return ([self.find(), "exec", "--json",
                 "--ephemeral",                              # it keeps nothing: the conversation lives in Beluga's memory
                 "--ignore-user-config", "--ignore-rules",   # none of your other Codex tools, plugins or rules
                 "--skip-git-repo-check", "-s", "read-only"] + self._switches() + (["-m", model] if model else []) +
                ["-c", "approval_policy=" + q("never"), "-c", "web_search=" + q("disabled"), "-c", "project_doc_max_bytes=0",
                 "-c", "model_reasoning_effort=" + q("low"), "-c", "model_instructions_file=" + q(instructions)] + list(extra))

    def job(self, prompt, system, server):
        q = lambda value: json.dumps(value, ensure_ascii=False)
        instructions = _private(system)
        tools = ["command=" + q(server["command"]), "args=" + q(server["args"]), "required=true", "startup_timeout_sec=30",
                 "tool_timeout_sec=300", "default_tools_approval_mode=" + q("approve")]
        tools += ["env.%s=%s" % (k, q(v)) for k, v in server.get("env", {}).items()]
        extra = [x for t in tools for x in ("-c", "mcp_servers.beluga." + t)]
        job = Job(self._cmd(instructions, "main", extra + ["-"]), os.path.join(STATE, "codex-cwd"), prompt.encode(), self._message, [instructions])
        job.said, job.calls = "", set()
        return job

    @staticmethod
    def _message(job, ev):
        """One Codex event -> the messages Claude Code would have printed for it."""
        kind, item = ev.get("type"), ev.get("item") or {}
        does = lambda block: {"type": "assistant", "message": {"content": [block]}}
        if kind == "thread.started":
            return [{"type": "system", "subtype": "init", "tools": []}]
        if kind == "error" or item.get("type") == "error":
            if item.get("severity") != "warning":
                job.error = ev.get("message") or item.get("message") or ""
            return []
        if kind == "turn.failed":
            return [{"type": "result", "subtype": "error", "is_error": True, "result": (ev.get("error") or {}).get("message") or job.error}]
        if kind == "turn.completed":
            return [{"type": "result", "subtype": "success", "is_error": False, "result": job.said, "usage": ev.get("usage")}]
        if item.get("type") == "agent_message" and kind == "item.completed" and (item.get("text") or "").strip():
            job.said = item["text"].strip()
            return [does({"type": "text", "text": job.said})]
        if item.get("type") == "reasoning" and kind == "item.completed" and (item.get("text") or "").strip():
            return [does({"type": "thinking", "thinking": item["text"].replace("**", "")})]
        if item.get("type") != "mcp_tool_call":
            return []
        out = []
        if item["id"] not in job.calls:
            job.calls.add(item["id"])
            out.append(does({"type": "tool_use", "id": item["id"], "name": "mcp__%s__%s" % (item.get("server"), item.get("tool")),
                             "input": item.get("arguments") or {}}))
        if kind == "item.completed":
            content = [{"type": "image", "source": {"type": "base64", "media_type": c.get("mimeType"), "data": c.get("data")}} if c.get("type") == "image"
                       else {"type": "text", "text": c.get("text", "")} for c in (item.get("result") or {}).get("content") or []]
            wrong = item.get("status") == "failed" or bool(item.get("error"))
            if wrong and not content:
                content = [{"type": "text", "text": (item.get("error") or {}).get("message") or "That step failed."}]
            out.append({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": item["id"], "is_error": wrong, "content": content}]}})
        return out

    def ask(self, system, content, size="main", seconds=180):
        files, words = [_private(system)], []
        pictures = []
        for c in content:
            if c["type"] == "image":                         # Codex takes pictures beside the words, so the words say which is which
                pictures.append(_private(base64.b64decode(c["source"]["data"]), ".jpg"))
                words.append("[picture %d]" % len(pictures))
            else:
                words.append(c["text"])
        job = Job([], tempfile.gettempdir(), read=self._message, files=files + pictures)
        job.said, job.calls = "", set()
        try:
            run = subprocess.run(self._cmd(files[0], size, [x for p in pictures for x in ("-i", p)] + ["-"]), input="\n".join(words).encode(),
                                 env=clean_env(), timeout=seconds, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=tempfile.gettempdir())
        finally:
            job.done()
        for line in run.stdout.decode("utf-8", "replace").splitlines():
            for m in job.read(line):
                if m["type"] == "result" and not m["is_error"] and m["result"]:
                    return m["result"]
                if m["type"] == "result":
                    job.error = m["result"]
        raise RuntimeError(self.trouble(job.error or run.stderr.decode("utf-8", "replace")) or "Codex didn't answer.")

    @staticmethod
    def trouble(text):
        if re.search(r"not logged in|codex login|401 Unauthorized|refresh token|session has expired|sign in again", text or "", re.I):
            return "Codex isn't signed in. In the Beluga menu, choose Runs on, then Codex."
        try:
            text = json.loads(text)["error"]["message"]      # the service's own words, without the wrapping
        except (ValueError, KeyError, TypeError):
            pass
        return _short(text)


BRAINS = {b.name: b for b in (Claude(), Codex())}


def chosen():
    """What the user picked, or None."""
    name = os.environ.get("BELUGA_BRAIN")
    if not name:
        try:
            with open(CHOICE) as f:
                name = json.load(f).get("use")
        except (OSError, ValueError, AttributeError):
            name = None
    return name if name in BRAINS else None


def current():
    name = chosen() or next((b.name for b in BRAINS.values() if b.find()), "claude")
    return BRAINS[name]


def choose(name):
    if name not in BRAINS:
        raise KeyError("I don't know that one.")
    if not BRAINS[name].find():
        raise RuntimeError("I can't find %s on this Mac. Install it and sign in first." % BRAINS[name].title)
    os.makedirs(STATE, exist_ok=True)
    with open(CHOICE + ".new", "w") as f:
        json.dump({"use": name}, f)
    os.replace(CHOICE + ".new", CHOICE)
    return status()


def status():
    now = current()
    return {"use": now.name, "title": now.title, "company": now.company, "model": now.model(), "ready": bool(now.find()),
            "all": [{"name": b.name, "title": b.title, "company": b.company, "installed": bool(b.find())} for b in BRAINS.values()]}


def ask(system, content, size="main", seconds=180):
    """One answer, without tools. content: words, or a list of text and picture parts."""
    now = current()
    if not now.find():
        raise RuntimeError("I can't find %s on this Mac." % now.title)
    return now.ask(system, [{"type": "text", "text": content}] if isinstance(content, str) else content, size, seconds)
