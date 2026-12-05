"""Which model provider and which models the agent layer uses: Claude or Gemini, chosen at start-up.

Three roles call a model:

    triage       the agent's brain (Pydantic AI), also used by report.py and rules_assistant.py
    video        the frame check behind ask_video (16 stills of a clip)
    second_look  the stronger frame check (second_look, and the escalation rule of agentlab.video_check)

Defaults: Joshua's evaluated set for Claude; for Gemini the perception chain's model for the first two
roles and gemini-4-hydrogen, the strongest Gemini of experiment 1 (83% correct, $0.012 a clip), for the
second look. Only the Claude set was evaluated with this agent (results/step4_*, 4 December runs).

Where a choice comes from, highest first:

    1. command-line options       --provider, --triage-model, --video-model, --second-look-model, --budget-usd
    2. environment variables      CCTV_PROVIDER, CCTV_TRIAGE_MODEL, CCTV_VIDEO_MODEL, CCTV_SECOND_LOOK_MODEL,
                                  CCTV_BUDGET_USD
    3. a small YAML file          --model-config FILE, or CCTV_MODEL_CONFIG, or models.yaml next to evaluate.py
    4. the defaults below

A model name applies to the provider it belongs to (claude-* or gemini-*): with --provider auto, a
--triage-model gemini-3.8-flash is used only if the choice falls on Gemini.

provider auto (the default) checks the Anthropic key first, with free calls only (list the models the key
can use), and checks that the three chosen models are in that list; if the key is missing or refused, or a
model is not listed, it checks Gemini the same way and uses Gemini; if neither works it stops before any
alert is read, saying which key or model failed. provider claude or gemini checks that provider only.
The check's client is closed at the end and never reused; scripts/check_provider.py runs the same check
on its own. Keys: ANTHROPIC_API_KEY;
GEMINI_API_KEY or GOOGLE_API_KEY. They are read from the shell or from cctv-playground/.env, never printed.
"""
from __future__ import annotations

import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parents[1]
PROVIDERS = ("claude", "gemini")
ROLES = ("triage", "video", "second_look")
DEFAULTS: dict[str, dict[str, str]] = {
    "claude": {"triage": "claude-haiku-5-5", "video": "claude-haiku-5-5", "second_look": "claude-sonnet-5-5"},
    "gemini": {"triage": "gemini-3.6-flash", "video": "gemini-3.6-flash", "second_look": "gemini-4-hydrogen"},
}
DEFAULT_BUDGET_USD = 0.30
ENV = {"provider": "CCTV_PROVIDER", "triage": "CCTV_TRIAGE_MODEL", "video": "CCTV_VIDEO_MODEL",
       "second_look": "CCTV_SECOND_LOOK_MODEL", "budget_usd": "CCTV_BUDGET_USD", "config": "CCTV_MODEL_CONFIG"}
# Gemini 3 models think by default at a high level; the perception chain runs them at LOW.
GEMINI_THINKING_LEVEL = "LOW"


class ProviderError(SystemExit):
    """No usable provider: raised before any alert is read, with a message for a person."""


def provider_of(model: str) -> str | None:
    """'claude' or 'gemini' from a model name (an optional Pydantic AI prefix is allowed)."""
    name = model.split(":", 1)[1] if ":" in model else model
    if name.startswith("claude"):
        return "claude"
    if name.startswith("gemini"):
        return "gemini"
    return None


@dataclass
class Request:
    """What was asked for, before any key check."""
    provider: str = "auto"
    models: dict[str, dict[str, str]] = field(default_factory=lambda: {p: dict(m) for p, m in DEFAULTS.items()})
    budget_usd: float = DEFAULT_BUDGET_USD
    sources: dict[str, str] = field(default_factory=dict)  # setting -> where it came from


@dataclass
class Choice:
    """What the run uses, after the key check. Written to the run folder (run.json, audit log)."""
    provider: str
    triage: str
    video: str
    second_look: str
    budget_usd: float
    key_check: dict = field(default_factory=dict)  # provider -> "ok" or the reason it was refused
    sources: dict[str, str] = field(default_factory=dict)
    evaluated: bool = False  # True only for Joshua's evaluated Claude set

    def as_dict(self) -> dict:
        return asdict(self)

    def line(self) -> str:
        return (f"Models: provider {self.provider} | triage {self.triage} | video check {self.video} | "
                f"second look {self.second_look} | budget {self.budget_usd:.2f} USD per run")


def _read_config(path: Path) -> dict:
    import yaml

    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise ProviderError(f"{path}: expected a mapping (provider, models, budget_usd).")
    unknown = set(data) - {"provider", "models", "budget_usd"}
    if unknown:
        raise ProviderError(f"{path}: unknown keys {sorted(unknown)}; use provider, models and budget_usd.")
    return data


def _set_model(req: Request, role: str, model: str, source: str) -> None:
    p = provider_of(model)
    if p is None:
        raise ProviderError(f"{role} model {model!r} ({source}): the name must start with claude or gemini.")
    req.models[p][role] = model.split(":", 1)[1] if ":" in model else model
    req.sources[f"{p}.{role}"] = source


def resolve(cli: dict | None = None, env: dict | None = None, config: str | Path | None = None) -> Request:
    """Merge defaults, the config file, the environment and the command line (highest last)."""
    cli = {k: v for k, v in (cli or {}).items() if v is not None}
    env = os.environ if env is None else env
    req = Request()

    path = cli.get("config") or config or env.get(ENV["config"])
    if path is None and (ROOT / "models.yaml").exists():
        path = ROOT / "models.yaml"
    layers: list[tuple[str, dict]] = []
    if path is not None:
        data = _read_config(Path(path))
        layer = {"provider": data.get("provider"), "budget_usd": data.get("budget_usd")}
        for p, roles in (data.get("models") or {}).items():
            if p not in PROVIDERS or not isinstance(roles, dict) or set(roles) - set(ROLES):
                raise ProviderError(f"{path}: models must be claude/gemini -> triage, video, second_look.")
            for role, model in roles.items():
                layer.setdefault("models", []).append((role, model))
        layers.append((f"config {path}", layer))
    layers.append(("environment", {"provider": env.get(ENV["provider"]), "budget_usd": env.get(ENV["budget_usd"]),
                                   "models": [(r, env[ENV[r]]) for r in ROLES if env.get(ENV[r])]}))
    layers.append(("command line", {"provider": cli.get("provider"), "budget_usd": cli.get("budget_usd"),
                                    "models": [(r, cli[r]) for r in ROLES if cli.get(r)]}))

    for source, layer in layers:
        if layer.get("provider") is not None:
            prov = str(layer["provider"]).strip().lower()
            if prov not in ("auto", *PROVIDERS):
                raise ProviderError(f"provider {prov!r} ({source}): use auto, claude or gemini.")
            req.provider, req.sources["provider"] = prov, source
        if layer.get("budget_usd") not in (None, ""):
            try:
                budget = float(layer["budget_usd"])
            except (TypeError, ValueError):
                raise ProviderError(f"budget {layer['budget_usd']!r} ({source}) is not a number.") from None
            if budget <= 0:
                raise ProviderError(f"budget {budget} ({source}) must be above 0.")
            req.budget_usd, req.sources["budget_usd"] = budget, source
        for role, model in layer.get("models") or []:
            _set_model(req, role, str(model), source)
    return req


# ---------- keys and the free start-up check ----------

def load_keys(env_file: Path = ROOT / ".env") -> None:
    """Keys from cctv-playground/.env (it overrides the shell, as before), stripped of stray whitespace."""
    if env_file.exists():
        from dotenv import load_dotenv

        load_dotenv(env_file, override=True)
    for name in ("ANTHROPIC_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"):
        if name in os.environ:
            os.environ[name] = os.environ[name].strip()


def anthropic_key() -> str:
    return os.environ.get("ANTHROPIC_API_KEY", "").strip()


def gemini_key() -> str:
    return (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or "").strip()


def _short(err: Exception) -> str:
    return f"{type(err).__name__}: {err}"[:200]


# The key checks build their own client, keep it in a variable for the whole check, and close it at the end.
# It is never reused: the run builds its own clients (video_client, brain_model). Never write
# genai.Client(...).models.list(...): `models` keeps only the client's inner connection, so the temporary
# Client is garbage-collected at once, its __del__ closes that connection, and the request fails with
# "Cannot send a request, as the client has been closed" (5 December 2026, G509 rehearsal replay).

def _close(client) -> None:
    try:
        client.close()
    except Exception:  # noqa: BLE001 - closing our own check client must never hide the check's answer
        pass


def missing_models(wanted: dict[str, str] | None, available: set[str]) -> str | None:
    """None when every chosen model is in the list the key can use, else a message for a person.

    wanted: role -> model. A dated id in the list (claude-haiku-5-5-20261001) counts for its short name."""
    import difflib

    missing = [(role, m) for role, m in (wanted or {}).items()
               if m not in available and not any(a.startswith(m + "-") for a in available)]
    if not missing:
        return None
    parts = []
    for role, m in missing:
        near = difflib.get_close_matches(m, sorted(available), n=3, cutoff=0.85)
        parts.append(f"{m} ({role.replace('_', ' ')})" + (f", did you mean {', '.join(near)}?" if near else ""))
    return (f"model not available to this key: {'; '.join(parts)} "
            f"({len(available)} models listed). Check the name or choose another with --{missing[0][0].replace('_', '-')}-model.")


def anthropic_models(client) -> set[str]:
    """Every model id this key can use (free; the list is paged automatically)."""
    return {m.id for m in client.models.list(limit=100)}


def gemini_models(client) -> set[str]:
    """Every model name this key can use, without the models/ prefix (free; paged automatically)."""
    return {m.name.removeprefix("models/") for m in client.models.list(config={"page_size": 100})}


def check_anthropic(key: str, wanted: dict[str, str] | None = None) -> str | None:
    """None when the key works and every wanted model is listed, else why not. Free: lists models only."""
    if not key:
        return "ANTHROPIC_API_KEY is not set"
    client = None
    try:
        import anthropic

        client = anthropic.Anthropic(api_key=key, max_retries=0, timeout=15.0)
        available = anthropic_models(client)
    except Exception as err:  # noqa: BLE001 - any failure means this provider cannot be used
        return _short(err)
    finally:
        if client is not None:
            _close(client)
    return missing_models(wanted, available)


def check_gemini(key: str, wanted: dict[str, str] | None = None) -> str | None:
    """None when the key works and every wanted model is listed, else why not. Free: lists models only."""
    if not key:
        return "GEMINI_API_KEY (or GOOGLE_API_KEY) is not set"
    client = None
    try:
        from google import genai

        client = genai.Client(api_key=key)
        available = gemini_models(client)
    except Exception as err:  # noqa: BLE001
        return _short(err)
    finally:
        if client is not None:
            _close(client)
    return missing_models(wanted, available)


CHECKS: dict[str, Callable[..., str | None]] = {
    "claude": lambda wanted=None: check_anthropic(anthropic_key(), wanted),
    "gemini": lambda wanted=None: check_gemini(gemini_key(), wanted),
}


def choose(req: Request, checks: dict[str, Callable[..., str | None]] | None = None) -> Choice:
    """Check the keys and the chosen models (free) and pick the provider. Raises ProviderError before any
    processing. Each check is given the provider's models (role -> name)."""
    checks = checks or CHECKS
    order = PROVIDERS if req.provider == "auto" else (req.provider,)
    refused: dict[str, str] = {}
    for p in order:
        why = checks[p](dict(req.models[p]))
        if why is None:
            m = req.models[p]
            refused[p] = "ok"
            return Choice(provider=p, triage=m["triage"], video=m["video"], second_look=m["second_look"],
                          budget_usd=req.budget_usd, key_check=refused, sources=dict(req.sources),
                          evaluated=(p == "claude" and m == DEFAULTS["claude"]))
        refused[p] = why
    detail = "; ".join(f"{p}: {why}" for p, why in refused.items())
    if req.provider == "auto":
        raise ProviderError(f"No model provider can be used ({detail}). Set ANTHROPIC_API_KEY or GEMINI_API_KEY "
                            "in the shell or in cctv-playground/.env. Nothing was processed.")
    if refused[req.provider].startswith("model not available"):
        raise ProviderError(f"--provider {req.provider}: the key works but a chosen model is missing ({detail}). "
                            "Nothing was processed.")
    raise ProviderError(f"--provider {req.provider}: the key does not work ({detail}). Nothing was processed.")


def start(cli: dict | None = None, *, checks=None, out=print) -> Choice:
    """resolve + load_keys + choose, and print the choice. What every script that calls a model runs first."""
    req = resolve(cli)
    load_keys()
    choice = choose(req, checks)
    out(choice.line())
    if req.provider == "auto" and choice.provider != "claude":
        out(f"  (auto: Claude not usable: {choice.key_check.get('claude')}; using Gemini)")
    return choice


def add_arguments(ap, *, roles: tuple[str, ...] = ROLES, budget: bool = True) -> None:
    """The shared command-line options. Every default is None, so the environment and config file apply."""
    ap.add_argument("--provider", choices=("auto", *PROVIDERS), default=None,
                    help="model provider (default auto: Claude if its key works, else Gemini; "
                         f"env {ENV['provider']})")
    names = {"triage": "--triage-model", "video": "--video-model", "second_look": "--second-look-model"}
    for role in roles:
        ap.add_argument(names[role], dest=f"{role}_model", default=None,
                        help=f"{role.replace('_', ' ')} model, e.g. {DEFAULTS['claude'][role]} or "
                             f"{DEFAULTS['gemini'][role]} (env {ENV[role]})")
    if budget:
        ap.add_argument("--budget-usd", dest="budget_usd", type=float, default=None,
                        help=f"agent spending cap per run in USD (default {DEFAULT_BUDGET_USD}; env {ENV['budget_usd']})")
    ap.add_argument("--model-config", dest="config", default=None,
                    help=f"YAML file with provider, models and budget_usd (env {ENV['config']})")


def cli_of(args) -> dict:
    """The settings given on the command line (None where not given), keyed as resolve() expects."""
    out = {k: getattr(args, k, None) for k in ("provider", "budget_usd", "config")}
    out.update({role: getattr(args, f"{role}_model", None) for role in ROLES})
    return out


# ---------- model objects ----------

def brain_model(provider: str, model: str):
    """The Pydantic AI model for the triage brain (and report and rules drafts)."""
    if provider == "claude":
        return f"anthropic:{model}"  # unchanged: Pydantic AI reads ANTHROPIC_API_KEY itself
    from pydantic_ai.models.google import GoogleModel
    from pydantic_ai.providers.google import GoogleProvider

    return GoogleModel(model, provider=GoogleProvider(api_key=gemini_key()),
                       settings={"google_thinking_config": {"thinking_level": GEMINI_THINKING_LEVEL}})


def video_client(provider: str):
    """The client of the frame check: anthropic.Anthropic or google.genai.Client."""
    if provider == "claude":
        import anthropic

        return anthropic.Anthropic(api_key=anthropic_key() or None)
    from google import genai

    return genai.Client(api_key=gemini_key())


def log_name(provider: str) -> str:
    """The provider name used in runs/usage.jsonl rows."""
    return {"claude": "anthropic", "gemini": "google"}[provider]

