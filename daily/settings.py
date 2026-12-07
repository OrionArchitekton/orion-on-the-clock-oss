"""The config layer: where the private config and state live, and the operator's settings.toml.

The config dir is `$ORION_CLOCK_CONFIG` (default `~/.config/orion-on-the-clock`) and the state dir `$ORION_CLOCK_STATE`
(default `~/.local/state/orion-on-the-clock`); daily.paths resolves both. The config dir holds:

- settings.toml: the pluggable pieces (this module): time zone, show names, which sources run, the GitHub owner,
  the text checks, the writer, the voice and render toolchain (TTS and Whisper interpreters, an optional remote TTS
  host, the media kit, the HyperFrames command) and the pieces the release stages use (channel, browser endpoint,
  notify command);
- voices.json: who speaks each line and how (daily.voiceconf; the host's reference recording is yours, never shipped);
- lanes.json and embargo.json: what may appear and how (daily.config);
- publish.json: private or public uploads (read by the publish stage, daily.publish).

Loading is strict and fails closed: a missing or unreadable file, an unknown key (a typo must never be ignored), a value
of the wrong type or shape, or a required key left out raises SettingsError with a short code (`missing:show.series`,
`bad:github.owner`, `unknown:show.serie`). The code names a key, never a value. Keys that only a later stage needs
(channel id, say) may be absent here; that stage asks for them with `require`, which raises the same way and names the
key as settings.toml spells it (`missing:channel.id`), so nothing ever falls back to a default that publishes.
"""
from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from daily import paths

FILE = "settings.toml"
BUILTIN_HARNESSES = ("claude_code", "codex")
DEFAULT_PREFIXES = (("claude/", "claude_code"), ("codex/", "codex"))
DEFAULT_PUBLIC_HOSTS = ("youtube.com", "www.youtube.com")
DEFAULT_BROWSER = "http://127.0.0.1:9222"
DEFAULT_MODEL = "sonnet"
DEFAULT_BUDGET_USD = 2.0
_HARNESS_ID = re.compile(r"[a-z][a-z0-9_]{0,31}\Z")
_OWNER = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})\Z")  # a GitHub user or organization name
_CHANNEL = re.compile(r"UC[A-Za-z0-9_-]{22}\Z")  # a YouTube channel id
_HOST = re.compile(r"[A-Za-z0-9][A-Za-z0-9._@-]{0,252}\Z")  # an ssh destination: host, user@host or an alias
# A Chrome DevTools endpoint on this machine only: http://127.0.0.1:9222 (the remote debugging port) or the browser's
# own ws://127.0.0.1:9222/devtools/browser/<id>. A DevTools port is full control of the signed-in browser, so an
# address off the loopback is refused here and again by the Studio driver (release/studio.py).
LOOPBACK_ENDPOINT = re.compile(r"(?:http|ws)://(?:127\.0\.0\.1|localhost|\[::1\]):[0-9]{2,5}"
                               r"(?:/|/devtools/browser/[A-Za-z0-9-]{1,100})?\Z")
_MODEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,63}\Z")
_PUBLIC_HOST = re.compile(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+\Z")
_HANDLE = re.compile(r"@[A-Za-z0-9._-]{3,30}\Z")  # a YouTube handle, as the out card shows it
# A path on the remote TTS host. ssh hands its command to the remote shell as one string, so every remote path is held
# to plain characters that the shell never reads as syntax; "." and ".." segments are refused separately.
_REMOTE_PATH = re.compile(r"/(?:[A-Za-z0-9._-]+/)*[A-Za-z0-9._-]+/?\Z")
_PROCESS = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z")  # a GPU process name as nvidia-smi prints it
_WHISPER_MODEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,127}\Z")
TTS_TARGETS = ("auto", "local", "remote")
DEFAULT_HYPERFRAMES = ("hyperframes",)
DEFAULT_WHISPER_MODEL = "small.en"


# Field name -> the key as settings.toml spells it, so a missing-setting code names what the operator writes.
TOML_KEYS = {
    "series": "show.series", "host_name": "show.host_name", "disclosure": "show.disclosure", "handle": "show.handle",
    "claude_projects": "sources.claude_projects", "codex_db": "sources.codex_db", "tracker": "sources.tracker",
    "github_owner": "github.owner", "checks_dir": "checks.dir", "channel_id": "channel.id",
    "channel_name": "channel.name", "home_channel_id": "channel.home_id", "browser_endpoint": "browser.endpoint",
    "browser_lease": "browser.lease", "browser_release": "browser.release", "notify_command": "notify.command",
    "tts_python": "tts.python", "tts_lock": "tts.lock", "tts_host": "tts.host", "tts_remote_python": "tts.remote_python",
    "tts_remote_dir": "tts.remote_dir", "whisper_python": "whisper.python", "render_kit": "render.kit",
}


class SettingsError(Exception):
    """settings.toml is missing, unreadable or invalid. The message is a short code naming a key, never a value."""


@dataclass(frozen=True)
class Adapter:
    """A counts-only source the operator supplies (docs/sources.md): a Python file exposing scan()."""

    harness: str
    display: str
    module: Path


@dataclass(frozen=True)
class Settings:
    timezone: str
    series: str
    host_name: str
    disclosure: str
    claude_code: bool = True
    codex: bool = True
    github: bool = True
    claude_projects: Path = field(default_factory=lambda: paths.DEFAULT_CLAUDE_PROJECTS.expanduser())
    codex_db: Path = field(default_factory=lambda: paths.DEFAULT_CODEX_DB.expanduser())
    github_owner: str | None = None
    harness_prefixes: tuple = DEFAULT_PREFIXES
    adapters: tuple = ()
    tracker: Path | None = None
    checks_dir: Path | None = None
    public_hosts: tuple = DEFAULT_PUBLIC_HOSTS
    redact_patterns: tuple = ()  # (name, compiled pattern)
    writer_model: str = DEFAULT_MODEL
    writer_budget_usd: float = DEFAULT_BUDGET_USD
    voice_style: tuple = ()
    voice_samples: tuple = ()
    voice_tags: tuple = ()
    avoid_words: tuple | None = None  # None: the built-in list (daily.voicelint.WRITERLY)
    channel_id: str | None = None
    channel_name: str | None = None
    home_channel_id: str | None = None
    browser_endpoint: str = DEFAULT_BROWSER
    browser_lease: tuple = ()
    browser_release: tuple = ()
    notify_command: tuple = ()
    handle: str | None = None
    tts_python: Path | None = None
    tts_lock: Path | None = None
    tts_target: str = "auto"
    tts_host: str | None = None
    tts_remote_python: str | None = None
    tts_remote_dir: str | None = None
    tts_remote_gpu_allow: tuple = ()
    whisper_python: Path | None = None
    whisper_model: str = DEFAULT_WHISPER_MODEL
    render_kit: Path | None = None
    render_command: tuple = DEFAULT_HYPERFRAMES
    render_sandbox: tuple = ()

    def require(self, key: str):
        """The value of an optional key a stage cannot run without (`channel_id`, say), or SettingsError
        `missing:<the key as settings.toml spells it>` (`missing:channel.id`). A stage calls this instead of supplying
        a default of its own."""
        value = getattr(self, key, None)
        if value is None or value == "" or value == ():
            raise SettingsError(f"missing:{TOML_KEYS.get(key, key)}")
        return value

    def harness_display(self) -> dict:
        """Harness id -> display name, built-ins first, then the adapters in their configured order."""
        out = {h: name for h, name in (("claude_code", "Claude Code"), ("codex", "Codex")) if getattr(self, h)}
        out.update({a.harness: a.display for a in self.adapters})
        return out


# ---- reading and validating ----

class _Table:
    """One TOML table read key by key: every key taken is recorded, and `done` refuses any key left untaken."""

    def __init__(self, data: dict, where: str):
        self.data, self.where, self.taken = data, where, set()

    def key(self, name: str) -> str:
        return f"{self.where}.{name}" if self.where else name

    def get(self, name: str, default=None):
        self.taken.add(name)
        return self.data.get(name, default)

    def has(self, name: str) -> bool:
        return name in self.data

    def table(self, name: str) -> "_Table":
        value = self.get(name, {})
        if not isinstance(value, dict):
            raise SettingsError(f"bad:{self.key(name)}")
        return _Table(value, self.key(name))

    def done(self) -> None:
        extra = sorted(set(self.data) - self.taken)
        if extra:
            raise SettingsError(f"unknown:{self.key(extra[0])}")


def _text(t: _Table, name: str, *, required: bool = False, pattern: re.Pattern | None = None, cap: int = 400):
    value = t.get(name)
    if value is None:
        if required:
            raise SettingsError(f"missing:{t.key(name)}")
        return None
    if not isinstance(value, str) or not value.strip() or len(value) > cap or "\n" in value:
        raise SettingsError(f"bad:{t.key(name)}")
    if pattern is not None and not pattern.match(value):
        raise SettingsError(f"bad:{t.key(name)}")
    return value


def _flag(t: _Table, name: str, default: bool) -> bool:
    value = t.get(name, default)
    if not isinstance(value, bool):
        raise SettingsError(f"bad:{t.key(name)}")
    return value


def _path(t: _Table, name: str) -> Path | None:
    value = _text(t, name, cap=4096)
    if value is None:
        return None
    path = Path(value).expanduser()
    if not path.is_absolute():
        raise SettingsError(f"bad:{t.key(name)}")  # a relative path would resolve against wherever the timer runs
    return path


def _texts(t: _Table, name: str, *, cap: int = 300, pattern: re.Pattern | None = None) -> tuple | None:
    value = t.get(name)
    if value is None:
        return None
    if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() and len(v) <= cap for v in value):
        raise SettingsError(f"bad:{t.key(name)}")
    if pattern is not None and not all(pattern.match(v) for v in value):
        raise SettingsError(f"bad:{t.key(name)}")
    return tuple(value)


def _remote_path(t: _Table, name: str) -> str | None:
    """An absolute path on the remote host in plain characters, kept without a trailing slash."""
    value = _text(t, name, pattern=_REMOTE_PATH, cap=1024)
    if value is None:
        return None
    value = value.rstrip("/")
    if any(seg in (".", "..") for seg in value.split("/")):
        raise SettingsError(f"bad:{t.key(name)}")
    return value


def _argv(t: _Table, name: str) -> tuple | None:
    """A command as a list of arguments (never a shell string); a leading "~/" in an argument expands."""
    value = _texts(t, name, cap=4096)
    if value is None:
        return None
    if any("\n" in v or "\0" in v for v in value):
        raise SettingsError(f"bad:{t.key(name)}")
    return tuple(str(Path(v).expanduser()) if v.startswith("~/") else v for v in value)


_FONTCONFIG_SET = re.compile(r"FONTCONFIG\w*=")
# Variables fontconfig reads to find its configuration and the user's fonts: setting or unsetting one moves the font
# environment.
_FONT_LOOKUP_VARS = ("HOME", "XDG_DATA_HOME", "XDG_DATA_DIRS", "XDG_CONFIG_HOME", "XDG_CONFIG_DIRS")


def _font_var(name: str) -> bool:
    return name.startswith("FONTCONFIG") or name in _FONT_LOOKUP_VARS


def _env_changes_fonts(args: tuple) -> tuple[bool, int]:
    """Read one `env` invocation's own arguments: (whether it changes the font environment, the index in args of the
    command it runs). It does when it clears the environment (-i, --ignore-environment, a bare -), unsets or sets a
    variable fontconfig reads, or takes an option this check does not know (-S would split a string into more
    arguments), which counts as a change because it cannot be judged. `--` ends the options, but GNU env still reads a
    lone - right after it as clearing the environment, so a lone - before the command counts in any position."""
    i, options = 0, True
    while i < len(args):
        a = args[i]
        if a == "-":
            return True, i
        if options and a == "--":
            options = False
        elif options and a in ("-i", "--ignore-environment", "-"):
            return True, i
        elif options and a in ("-u", "--unset"):
            if i + 1 >= len(args) or _font_var(args[i + 1]):
                return True, i
            i += 1
        elif options and a.startswith("--unset="):
            if _font_var(a[len("--unset="):]):
                return True, i
        elif options and a.startswith("-u") and len(a) > 2:
            if _font_var(a[2:]):
                return True, i
        elif options and a.startswith("-"):
            return True, i
        elif "=" in a and not a.startswith("="):
            options = False
            if _font_var(a.partition("=")[0]):
                return True, i
        else:
            return False, i  # the command env runs
        i += 1
    return False, i


def _changes_font_env(argv: tuple) -> bool:
    """True for a HyperFrames command that visibly changes the font environment: a FONTCONFIG variable set anywhere in
    its arguments, or any `env` in its launcher chain (env A=1 env HOME=/x ...) that clears the environment, sets or
    unsets a variable fontconfig reads to find fonts, or takes an option this check does not know. An `env` that only
    sets or unsets other variables, such as HYPERFRAMES_BROWSER_PATH or DISPLAY, is fine. The render stage's font
    preflight runs fc-list behind render.sandbox only, so a launcher that changes the font environment would let it
    count other fonts than the browser gets. A wrapper script that changes it internally cannot be seen here;
    docs/media-kit.md says the command must not."""
    if any(_FONTCONFIG_SET.search(a) for a in argv):
        return True
    rest = tuple(argv)
    while rest and Path(rest[0]).name == "env":
        changes, at = _env_changes_fonts(rest[1:])
        if changes:
            return True
        rest = rest[1 + at:]
    return False


def _read(dir_: Path) -> dict:
    try:
        raw = (Path(dir_) / FILE).read_bytes()
    except FileNotFoundError:
        raise SettingsError("settings_missing") from None
    except OSError as e:
        raise SettingsError("settings_unreadable") from e
    try:
        return tomllib.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as e:
        raise SettingsError("settings_unreadable") from e  # TOML itself refuses a repeated key


def _timezone(value) -> str:
    from daily import day  # the one place a zone name is judged
    if not isinstance(value, str):
        raise SettingsError("missing:timezone" if value is None else "bad:timezone")
    saved = day.zone_name()
    try:
        day.use_timezone(value)
    except ValueError:
        raise SettingsError("bad:timezone") from None
    finally:
        day.use_timezone(saved)
    return value


def _adapters(t: _Table, taken: set) -> tuple:
    value = t.get("adapters", [])
    if not isinstance(value, list):
        raise SettingsError("bad:sources.adapters")
    out = []
    for n, raw in enumerate(value):
        if not isinstance(raw, dict):
            raise SettingsError(f"bad:sources.adapters[{n}]")
        a = _Table(raw, f"sources.adapters[{n}]")
        harness = _text(a, "harness", required=True, pattern=_HARNESS_ID)
        display = _text(a, "display", required=True, cap=40)
        module = _path(a, "module")
        if module is None:
            raise SettingsError(f"missing:sources.adapters[{n}].module")
        a.done()
        if harness in taken:
            raise SettingsError(f"duplicate:sources.adapters[{n}].harness")
        taken.add(harness)
        out.append(Adapter(harness, display, module))
    return tuple(out)


def _patterns(t: _Table) -> tuple:
    value = t.get("redact_patterns", [])
    if not isinstance(value, list):
        raise SettingsError("bad:checks.redact_patterns")
    out = []
    for n, raw in enumerate(value):
        if not isinstance(raw, dict):
            raise SettingsError(f"bad:checks.redact_patterns[{n}]")
        p = _Table(raw, f"checks.redact_patterns[{n}]")
        name = _text(p, "name", required=True, pattern=_HARNESS_ID)
        regex = _text(p, "regex", required=True, cap=500)
        p.done()
        try:
            out.append((name, re.compile(regex, re.IGNORECASE)))
        except re.error:
            raise SettingsError(f"bad:checks.redact_patterns[{n}].regex") from None
    return tuple(out)


def _prefixes(t: _Table) -> tuple:
    value = t.get("harness_prefixes")
    if value is None:
        return DEFAULT_PREFIXES
    if not isinstance(value, dict) or not value:
        raise SettingsError("bad:github.harness_prefixes")
    out = []
    for prefix, harness in value.items():
        if not prefix.strip() or not isinstance(harness, str) or harness not in BUILTIN_HARNESSES:
            raise SettingsError("bad:github.harness_prefixes")  # only a transcript harness can own a PR quote
        out.append((prefix, harness))
    return tuple(out)


def _budget(t: _Table) -> float:
    value = t.get("budget_usd", DEFAULT_BUDGET_USD)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 < value <= 50:
        raise SettingsError("bad:writer.budget_usd")
    return float(value)


def load_settings(dir_: Path | None = None) -> Settings:
    """settings.toml from the config dir (paths.config_dir() when dir_ is None), validated. Raises SettingsError."""
    top = _Table(_read(paths.config_dir() if dir_ is None else Path(dir_)), "")
    timezone = _timezone(top.get("timezone"))
    show = top.table("show")
    series = _text(show, "series", required=True, cap=80)
    host_name = _text(show, "host_name", required=True, cap=40)
    disclosure = _text(show, "disclosure", required=True, cap=200)
    handle = _text(show, "handle", pattern=_HANDLE, cap=31)
    show.done()

    src = top.table("sources")
    claude_code, codex, github = (_flag(src, k, True) for k in ("claude_code", "codex", "github"))
    claude_projects = _path(src, "claude_projects") or paths.DEFAULT_CLAUDE_PROJECTS.expanduser()
    codex_db = _path(src, "codex_db") or paths.DEFAULT_CODEX_DB.expanduser()
    adapters = _adapters(src, set(BUILTIN_HARNESSES))
    tracker = _path(src, "tracker")
    src.done()
    if not (claude_code or codex or adapters):
        raise SettingsError("bad:sources")  # with no agent log at all there is no show

    gh = top.table("github")
    owner = _text(gh, "owner", pattern=_OWNER, cap=39)
    prefixes = _prefixes(gh)
    gh.done()
    if github and owner is None:
        raise SettingsError("missing:github.owner")

    checks = top.table("checks")
    checks_dir = _path(checks, "dir")
    hosts = _texts(checks, "public_hosts", cap=253, pattern=_PUBLIC_HOST)
    redact = _patterns(checks)
    checks.done()

    wr = top.table("writer")
    model = _text(wr, "model", pattern=_MODEL, cap=64) or DEFAULT_MODEL
    budget = _budget(wr)
    style = _texts(wr, "voice_style") or ()
    samples = _texts(wr, "voice_samples") or ()
    tags = _texts(wr, "voice_tags", cap=40) or ()
    avoid = _texts(wr, "avoid_words", cap=40)
    wr.done()

    ch = top.table("channel")
    channel_id = _text(ch, "id", pattern=_CHANNEL)
    channel_name = _text(ch, "name", cap=100)
    home_channel_id = _text(ch, "home_id", pattern=_CHANNEL)
    ch.done()

    br = top.table("browser")
    endpoint = _text(br, "endpoint", pattern=LOOPBACK_ENDPOINT, cap=200) or DEFAULT_BROWSER
    lease = _argv(br, "lease") or ()
    release = _argv(br, "release") or ()
    br.done()
    if bool(lease) != bool(release):  # a lease that is never given back, or a release with nothing leased
        raise SettingsError("missing:browser.release" if lease else "missing:browser.lease")

    nt = top.table("notify")
    command = _argv(nt, "command") or ()
    nt.done()

    tts = top.table("tts")
    tts_python = _path(tts, "python")
    tts_lock = _path(tts, "lock")
    tts_target = _text(tts, "target", cap=10) or "auto"
    if tts_target not in TTS_TARGETS:
        raise SettingsError("bad:tts.target")
    tts_host = _text(tts, "host", pattern=_HOST, cap=253)
    remote_python = _remote_path(tts, "remote_python")
    remote_dir = _remote_path(tts, "remote_dir")
    gpu_allow = _texts(tts, "remote_gpu_allow", cap=64, pattern=_PROCESS) or ()
    tts.done()
    if tts_host is not None:  # a remote host is useless without the two paths it runs from: name the one left out
        for key, value in (("remote_python", remote_python), ("remote_dir", remote_dir)):
            if value is None:
                raise SettingsError(f"missing:tts.{key}")
    elif tts_target == "remote":
        raise SettingsError("missing:tts.host")

    wh = top.table("whisper")
    whisper_python = _path(wh, "python")
    whisper_model = _text(wh, "model", pattern=_WHISPER_MODEL, cap=128) or DEFAULT_WHISPER_MODEL
    wh.done()

    rd = top.table("render")
    render_kit = _path(rd, "kit")
    render_command = _argv(rd, "hyperframes")
    if render_command == ():
        raise SettingsError("bad:render.hyperframes")
    if render_command and _changes_font_env(render_command):
        raise SettingsError("bad:render.hyperframes:font_env")
    render_sandbox = _argv(rd, "sandbox") or ()
    rd.done()
    top.done()

    return Settings(
        timezone=timezone, series=series, host_name=host_name, disclosure=disclosure,
        claude_code=claude_code, codex=codex, github=github, claude_projects=claude_projects, codex_db=codex_db,
        github_owner=owner, harness_prefixes=prefixes, adapters=adapters, tracker=tracker,
        checks_dir=checks_dir, public_hosts=hosts if hosts is not None else DEFAULT_PUBLIC_HOSTS,
        redact_patterns=redact, writer_model=model, writer_budget_usd=budget, voice_style=style,
        voice_samples=samples, voice_tags=tags, avoid_words=avoid, channel_id=channel_id, channel_name=channel_name,
        home_channel_id=home_channel_id, browser_endpoint=endpoint, browser_lease=lease, browser_release=release,
        notify_command=command, handle=handle,
        tts_python=tts_python, tts_lock=tts_lock, tts_target=tts_target, tts_host=tts_host,
        tts_remote_python=remote_python, tts_remote_dir=remote_dir, tts_remote_gpu_allow=gpu_allow,
        whisper_python=whisper_python, whisper_model=whisper_model, render_kit=render_kit,
        render_command=render_command or DEFAULT_HYPERFRAMES, render_sandbox=render_sandbox,
    )
