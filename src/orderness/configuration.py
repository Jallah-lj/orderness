"""Configuration models and TOML loading (Pydantic v2 + stdlib ``tomllib``).

Precedence for locating the config file:

1. explicit path argument (``orderness config --file ...``)
2. ``ORDERNESS_CONFIG`` environment variable
3. ``./.orderness.toml`` (project-local)
4. ``~/.orderness/config.toml`` (user-global; ``$ORDERNESS_HOME/config.toml``)

Merge semantics: when a top-level section (``categories``, ``rules``) is
present in the user file it **replaces** the built-in defaults for that
section; ``general`` keys are merged individually over the defaults.
"""

from __future__ import annotations

import os
import tomllib
from pathlib import Path
from typing import Any

import tomli_w
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from orderness.exceptions import ConfigError

DEFAULT_EXCLUDE_DIRS = (
    ".git",
    ".hg",
    ".svn",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".tox",
    ".cache",
    "dist",
    "build",
)

DEFAULT_CATEGORIES: tuple[dict[str, Any], ...] = (
    {
        "name": "Images",
        "folder": "Images",
        "extensions": [
            ".png",
            ".jpg",
            ".jpeg",
            ".gif",
            ".webp",
            ".svg",
            ".heic",
            ".bmp",
            ".tif",
            ".tiff",
            ".ico",
            ".avif",
        ],
        "priority": 10,
    },
    {
        "name": "Documents",
        "folder": "Documents",
        "extensions": [
            ".pdf",
            ".docx",
            ".doc",
            ".txt",
            ".md",
            ".xlsx",
            ".xls",
            ".csv",
            ".pptx",
            ".ppt",
            ".odt",
            ".ods",
            ".odp",
            ".rtf",
            ".epub",
        ],
        "priority": 10,
    },
    {
        "name": "Audio",
        "folder": "Audio",
        "extensions": [".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a", ".opus", ".wma"],
        "priority": 10,
    },
    {
        "name": "Video",
        "folder": "Video",
        "extensions": [".mp4", ".mkv", ".mov", ".avi", ".webm", ".m4v", ".wmv", ".mpg", ".mpeg"],
        "priority": 10,
    },
    {
        "name": "Archives",
        "folder": "Archives",
        "extensions": [".zip", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".7z", ".rar"],
        "priority": 10,
    },
    {
        "name": "Installers",
        "folder": "Installers",
        "extensions": [
            ".exe",
            ".msi",
            ".msix",
            ".iso",
            ".img",
            ".dmg",
            ".pkg",
            ".deb",
            ".rpm",
            ".apk",
            ".appimage",
        ],
        "priority": 10,
    },
    {
        "name": "Code",
        "folder": "Code",
        "extensions": [
            ".py",
            ".ipynb",
            ".js",
            ".ts",
            ".jsx",
            ".tsx",
            ".html",
            ".css",
            ".json",
            ".xml",
            ".yaml",
            ".yml",
            ".toml",
            ".sql",
            ".java",
            ".go",
            ".rs",
            ".c",
            ".cpp",
            ".h",
            ".cs",
            ".php",
            ".rb",
            ".sh",
            ".ps1",
            ".bat",
        ],
        "priority": 10,
    },
)

_CONFIG_FILENAMES = ("config.toml",)


def _clean_folder(value: str) -> str:
    """Validate a folder name: non-empty, no separators, no traversal."""
    name = value.strip()
    if not name:
        raise ValueError("must not be empty")
    if name in {".", ".."}:
        raise ValueError(f"invalid folder name: {name!r}")
    if "/" in name or "\\" in name:
        raise ValueError(f"folder name must not contain path separators: {name!r}")
    if any(ch in '<>:"|?*' for ch in name) or any(ord(ch) < 32 for ch in name):
        raise ValueError(f"folder name contains characters invalid on Windows: {name!r}")
    return name


class Category(BaseModel):
    """A file category: which extensions it owns and where they go."""

    model_config = ConfigDict(extra="forbid")

    name: str
    folder: str
    extensions: list[str]
    priority: int = Field(default=10, ge=0, le=1_000_000)

    @field_validator("name")
    @classmethod
    def _name_nonempty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("category name must not be empty")
        return cleaned

    @field_validator("folder")
    @classmethod
    def _folder_valid(cls, value: str) -> str:
        return _clean_folder(value)

    @field_validator("extensions")
    @classmethod
    def _normalize_extensions(cls, value: list[str]) -> list[str]:
        if not value:
            raise ValueError("category must declare at least one extension")
        normalized: list[str] = []
        seen: set[str] = set()
        for raw in value:
            ext = raw.strip().lower()
            if not ext:
                raise ValueError("extensions must not be empty strings")
            if not ext.startswith("."):
                ext = f".{ext}"
            if len(ext) < 2 or "/" in ext or "\\" in ext or "*" in ext:
                raise ValueError(f"invalid extension: {raw!r}")
            if ext not in seen:
                seen.add(ext)
                normalized.append(ext)
        return normalized


class OrgRule(BaseModel):
    """An explicit glob rule evaluated before category extension matching."""

    model_config = ConfigDict(extra="forbid")

    match: str
    target: str
    priority: int = Field(default=10, ge=0, le=1_000_000)
    enabled: bool = True

    @field_validator("match")
    @classmethod
    def _match_nonempty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("rule match pattern must not be empty")
        return cleaned

    @field_validator("target")
    @classmethod
    def _target_valid(cls, value: str) -> str:
        return _clean_folder(value)


class GeneralSettings(BaseModel):
    """General behaviour switches."""

    model_config = ConfigDict(extra="forbid")

    exclude_dirs: list[str] = Field(
        default_factory=lambda: list(DEFAULT_EXCLUDE_DIRS),
    )
    include_hidden: bool = False
    other_folder: str = "Other"

    @field_validator("exclude_dirs")
    @classmethod
    def _clean_excludes(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        seen: set[str] = set()
        for raw in value:
            name = raw.strip()
            if not name:
                continue
            if "/" in name or "\\" in name:
                raise ValueError(f"exclude_dirs entries must be plain directory names: {raw!r}")
            if name not in seen:
                seen.add(name)
                cleaned.append(name)
        return cleaned

    @field_validator("other_folder")
    @classmethod
    def _other_valid(cls, value: str) -> str:
        return _clean_folder(value)


class AppConfig(BaseModel):
    """The full effective Orderness configuration."""

    model_config = ConfigDict(extra="forbid")

    general: GeneralSettings = Field(default_factory=GeneralSettings)
    categories: list[Category] = Field(
        default_factory=lambda: [Category.model_validate(dict(c)) for c in DEFAULT_CATEGORIES],
    )
    rules: list[OrgRule] = Field(default_factory=list)

    @model_validator(mode="after")
    def _unique_folders(self) -> AppConfig:
        seen: dict[str, str] = {}
        entries = [("category", c.folder) for c in self.categories]
        entries.append(("general.other_folder", self.general.other_folder))
        for kind, folder in entries:
            key = folder.casefold()
            if key in seen:
                raise ValueError(
                    f"duplicate destination folder {folder!r} used by {seen[key]} and {kind}"
                )
            seen[key] = kind
        return self

    @model_validator(mode="after")
    def _unique_category_names(self) -> AppConfig:
        seen: set[str] = set()
        for category in self.categories:
            key = category.name.casefold()
            if key in seen:
                raise ValueError(f"duplicate category name: {category.name!r}")
            seen.add(key)
        return self


def default_config() -> AppConfig:
    """Return a fresh copy of the built-in configuration."""
    return AppConfig()


def orderness_home() -> Path:
    """Return the Orderness home directory (``$ORDERNESS_HOME`` or ``~/.orderness``)."""
    env = os.environ.get("ORDERNESS_HOME")
    if env:
        return Path(env).expanduser()
    return Path.home() / ".orderness"


def default_config_path() -> Path:
    """Return the conventional user config path (whether or not it exists)."""
    return orderness_home() / "config.toml"


def find_config_file(explicit: Path | None = None) -> Path | None:
    """Locate the config file per the documented precedence, if any exists."""
    if explicit is not None:
        candidate = explicit.expanduser()
        if not candidate.is_file():
            raise ConfigError(f"config file not found: {explicit}")
        return candidate

    env = os.environ.get("ORDERNESS_CONFIG")
    if env:
        candidate = Path(env).expanduser()
        if not candidate.is_file():
            raise ConfigError(f"config file not found: {env} (ORDERNESS_CONFIG)")
        return candidate

    project = Path.cwd() / ".orderness.toml"
    if project.is_file():
        return project

    home = default_config_path()
    if home.is_file():
        return home

    return None


def _format_validation_error(exc: ValidationError, source: Path | None) -> str:
    where = f" in {source}" if source is not None else ""
    issues = "; ".join(
        f"{'.'.join(str(part) for part in error['loc'])}: {error['msg']}" for error in exc.errors()
    )
    return f"invalid configuration{where}: {issues}"


def _build_config(data: dict[str, Any], *, source: Path | None) -> AppConfig:
    unknown = set(data) - {"general", "categories", "rules"}
    if unknown:
        where = f" in {source}" if source is not None else ""
        raise ConfigError(f"unknown top-level keys{where}: {', '.join(sorted(unknown))}")

    merged: dict[str, Any] = default_config().model_dump()

    if "general" in data:
        general = data["general"]
        if not isinstance(general, dict):
            raise ConfigError("[general] must be a table")
        merged["general"] = {**merged["general"], **general}

    for key in ("categories", "rules"):
        if key in data:
            value = data[key]
            if not isinstance(value, list):
                raise ConfigError(f"[[{key}]] must be an array of tables")
            merged[key] = value

    try:
        return AppConfig.model_validate(merged)
    except ValidationError as exc:
        raise ConfigError(_format_validation_error(exc, source)) from exc


def load_config(explicit: Path | None = None) -> AppConfig:
    """Load and validate the effective configuration.

    Falls back to built-in defaults when no config file exists.
    Raises:
        ConfigError: if the file is unreadable, malformed, or invalid.
    """
    path = find_config_file(explicit)
    if path is None:
        return default_config()

    try:
        raw_text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"cannot read config file {path}: {exc}") from exc

    try:
        data = tomllib.loads(raw_text)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"invalid TOML in {path}: {exc}") from exc

    return _build_config(data, source=path)


def to_toml_data(config: AppConfig) -> dict[str, Any]:
    """Serialize a configuration to plain data suitable for ``tomli_w``."""
    return {
        "general": config.general.model_dump(),
        "categories": [category.model_dump() for category in config.categories],
        "rules": [rule.model_dump() for rule in config.rules],
    }


def config_to_toml(config: AppConfig) -> str:
    """Serialize a configuration to TOML text (no header comment)."""
    return tomli_w.dumps(to_toml_data(config))


_CONFIG_HEADER = (
    "# Orderness configuration — see `orderness config --help` and examples/orderness.toml\n"
)


def config_init(path: Path | None = None, *, force: bool = False) -> Path:
    """Write a starter configuration file and return its path.

    Raises:
        ConfigError: if the file exists (without ``force``) or cannot be written.
    """
    target = path.expanduser() if path is not None else default_config_path()

    if target.exists() and not force:
        raise ConfigError(f"config file already exists: {target} (use --force to overwrite)")

    content = _CONFIG_HEADER + config_to_toml(default_config())

    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"cannot write config file {target}: {exc}") from exc

    return target
