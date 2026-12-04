from __future__ import annotations

import hashlib
import os
import re
import stat
import uuid
from pathlib import Path
from typing import Any

import yaml

from .contracts import check_contract, clone, iso_now, json_dumps, json_equal, utf16_length
from .errors import KnownError
from .llm import ModelRuntime, parse_model_id
from .store import SqliteStore

AUTHOR_STEP_IDS = ("caption", "creative", "outline", "setting", "beat", "prose")
PREFERENCE_STEPS = {
    "style": ("prose",),
    "genre": ("creative", "outline", "setting", "beat", "prose"),
    "payoff": ("creative", "outline", "beat", "prose"),
}
SKILL_PARTS = re.compile(r"^---\r?\n([\s\S]*?)\r?\n---(?:\r?\n|$)([\s\S]*)$")


def _invalid() -> KnownError:
    return KnownError("config-invalid", "invalid author configuration or file")


def _unavailable() -> KnownError:
    return KnownError("agent-file-unavailable", "selected agent file is unavailable or changed")


def write_all(fd: int, data: bytes) -> None:
    view = memoryview(data)
    written = 0
    while written < len(view):
        written += os.write(fd, view[written:])


def managed_agent_file_text(kind: str, text: str) -> str:
    return f"---\nname: author-prompt\ndescription: Author writing guidance\n---\n{text}" if kind == "prompt" else text


def _parse_skill(text: str) -> dict[str, str]:
    raw = text.encode("utf-8", errors="surrogatepass")
    if len(raw) > 32_768 or raw.decode("utf-8", errors="strict") != text:
        raise _invalid()
    match = SKILL_PARTS.match(text)
    if not match or len(match.group(1).encode("utf-8")) > 4096 or not match.group(2).strip():
        raise _invalid()

    class _NoAliasLoader(yaml.SafeLoader):
        def compose_node(self, parent: Any, index: Any) -> Any:
            if self.check_event(yaml.AliasEvent):
                raise yaml.YAMLError("aliases are not allowed")
            return super().compose_node(parent, index)

        def construct_mapping(self, node: Any, deep: bool = False) -> dict[Any, Any]:
            if isinstance(node, yaml.MappingNode):
                seen: set[Any] = set()
                for key_node, _value_node in node.value:
                    key = self.construct_object(key_node, deep=True)
                    if key in seen:
                        raise yaml.YAMLError(f"duplicate key: {key}")
                    seen.add(key)
            return super().construct_mapping(node, deep=deep)

    try:
        meta = yaml.load(match.group(1), Loader=_NoAliasLoader)
    except Exception as err:
        raise _invalid() from err
    if not isinstance(meta, dict) or not all(isinstance(k, str) for k in meta):
        raise _invalid()
    name, description = meta.get("name"), meta.get("description")
    if (
        not isinstance(name, str)
        or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name)
        or len(name) > 64
        or not isinstance(description, str)
        or not description.strip()
        or len(description) > 1024
    ):
        raise _invalid()
    for key in ("license", "allowed-tools"):
        if key in meta and not isinstance(meta[key], str):
            raise _invalid()
    if "compatibility" in meta and (not isinstance(meta["compatibility"], str) or len(meta["compatibility"]) > 500):
        raise _invalid()
    if "metadata" in meta and (
        not isinstance(meta["metadata"], dict) or not all(isinstance(v, str) for v in meta["metadata"].values())
    ):
        raise _invalid()
    return {"name": name, "description": description, "body": match.group(2)}


class AuthorConfigService:
    def __init__(
        self,
        store: SqliteStore,
        data_dir: str,
        runtime: ModelRuntime,
        on_saved: Any = None,
    ) -> None:
        self.store = store
        self.runtime = runtime
        self.on_saved = on_saved or (lambda _work_id: None)
        self.root = Path(data_dir).resolve() / "prompts"

    def _path(self, file: dict[str, Any]) -> Path:
        digest = hashlib.sha256(file["workId"].encode("utf-8")).hexdigest()
        return self.root / digest / file["id"] / file["name"] / "SKILL.md"

    def _ensure_directory(self, directory: Path) -> None:
        rel = directory.relative_to(self.root)
        current = self.root
        for part in ("", *rel.parts):
            if part:
                current = current / part
            try:
                os.mkdir(current, mode=0o700)
            except FileExistsError:
                pass
            info = os.lstat(current)
            if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
                raise _unavailable()

    def _assert_contained(self, path: Path) -> None:
        rel = path.relative_to(self.root)
        if not rel.parts:
            raise _unavailable()
        current = self.root
        if stat.S_ISLNK(os.lstat(current).st_mode):
            raise _unavailable()
        for part in rel.parts:
            current = current / part
            if stat.S_ISLNK(os.lstat(current).st_mode):
                raise _unavailable()
        if not path.resolve().is_relative_to(self.root.resolve()):
            raise _unavailable()

    def _read_text(self, file: dict[str, Any]) -> str:
        try:
            path = self._path(file)
            self._assert_contained(path)
            fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
            try:
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode) or info.st_size != file["byteLength"] or info.st_size > 32_768:
                    raise _unavailable()
                raw = os.read(fd, 32_769)
            finally:
                os.close(fd)
            if len(raw) != file["byteLength"]:
                raise _unavailable()
            text = raw.decode("utf-8", errors="strict")
            if hashlib.sha256(raw).hexdigest() != file["sha256"]:
                raise _unavailable()
            return text
        except KnownError:
            raise
        except Exception as err:
            raise _unavailable() from err

    def read_file(self, work_id: str, file_id: str) -> dict[str, Any]:
        file = next((f for f in self.store.list_agent_files(work_id) if f["id"] == file_id), None)
        if file is None:
            raise _unavailable()
        return {"file": file, "text": self._read_text(file)}

    def _publish(self, file: dict[str, Any], text: str) -> None:
        path = self._path(file)
        temporary = path.with_name(f"{path.name}.{uuid.uuid4()}.tmp")
        created = False
        try:
            self._ensure_directory(path.parent)
            self._assert_contained(path.parent)
            if path.exists() or path.is_symlink():
                info = os.lstat(path)
                if not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode):
                    raise _unavailable()
                self._read_text(file)
                return
            fd = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            created = True
            try:
                write_all(fd, text.encode("utf-8"))
                os.fsync(fd)
            finally:
                os.close(fd)
            try:
                os.link(temporary, path)
            except FileExistsError:
                self._read_text(file)
            os.unlink(temporary)
            created = False
            dir_fd = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except KnownError:
            raise
        except Exception as err:
            raise _unavailable() from err
        finally:
            if created:
                try:
                    os.unlink(temporary)
                except OSError:
                    pass

    def upload(self, work_id: str, request: dict[str, Any]) -> dict[str, Any]:
        if check_contract("agentFileUploadSchema", request):
            raise _invalid()
        text = managed_agent_file_text(request["kind"], request["text"])
        meta = _parse_skill(text)
        raw = text.encode("utf-8")
        file = {
            "id": request["requestId"],
            "workId": work_id,
            "kind": request["kind"],
            "name": meta["name"],
            "description": meta["description"],
            "sha256": hashlib.sha256(raw).hexdigest(),
            "byteLength": len(raw),
            "createdAt": iso_now(),
        }
        if check_contract("agentFileSchema", file):
            raise _invalid()
        files = self.store.list_agent_files(work_id)
        old = next((f for f in files if f["id"] == file["id"]), None)
        if old is not None:
            if old["sha256"] != file["sha256"] or old["kind"] != file["kind"]:
                raise KnownError("version-conflict", "file request identity already used")
            self._read_text(old)
            return old
        if len(files) >= 64:
            raise _invalid()
        self._publish(file, text)
        return self.store.put_agent_file(file)

    def _work(self, work_id: str) -> dict[str, Any]:
        work = self.store.get_work(work_id)
        if work is None:
            raise KnownError("work-not-found", "work not found")
        return work

    def _resolve(self, work: dict[str, Any], document: dict[str, Any], revision: int) -> dict[str, Any]:
        files = self.store.list_agent_files(work["id"])
        legacy = work["config"] if revision == 0 else {}
        parsed_cache: dict[str, dict[str, str]] = {}

        def read_parsed(file: dict[str, Any]) -> dict[str, str]:
            if file["id"] not in parsed_cache:
                parsed_cache[file["id"]] = _parse_skill(self._read_text(file))
            return parsed_cache[file["id"]]

        configs: dict[str, dict[str, Any]] = {}
        effective = []
        for step_id in AUTHOR_STEP_IDS:
            selected = {**(document.get("defaults") or {}), **((document.get("steps") or {}).get(step_id) or {})}
            model = selected.get("model") or legacy.get("model") or self.runtime.default_model_id
            config = {**legacy, **selected, "model": model, "skills": [], "tools": []}
            config.pop("systemPromptRef", None)

            def find_file(file_id: str, kind: str) -> dict[str, Any]:
                found = next((f for f in files if f["id"] == file_id and f["kind"] == kind), None)
                if found is None:
                    raise _invalid()
                return found

            prompt = find_file(selected["systemPromptRef"], "prompt") if selected.get("systemPromptRef") else None
            skills = [find_file(fid, "skill") for fid in selected.get("skills") or []]

            applied: dict[str, str] = {}
            for key, value in (document.get("preferences") or {}).items():
                if value and step_id in PREFERENCE_STEPS.get(key, ()):
                    applied[key] = value
            guidance: list[str] = []
            if applied:
                guidance.append(f"Author preferences: {json_dumps(applied)}")
            if prompt is not None:
                guidance.append(read_parsed(prompt)["body"])
            elif selected.get("systemPromptRef") is not None and legacy.get("systemPrompt"):
                guidance.append(legacy["systemPrompt"])
            for file in skills:
                guidance.append(f"Skill {file['name']}:\n{read_parsed(file)['body']}")
            system_prompt = "\n\n".join(guidance)
            if utf16_length(system_prompt) > 48_000:
                raise _invalid()
            config["systemPrompt"] = system_prompt
            config["configRevision"] = revision
            self.runtime.system_for(step_id, config)
            config["configFiles"] = ([{"id": prompt["id"], "sha256": prompt["sha256"]}] if prompt else []) + [
                {"id": s["id"], "sha256": s["sha256"]} for s in skills
            ]
            try:
                generation = self.runtime.generation_settings(config)["parameters"]
                if self.runtime.mode == "live":
                    self.runtime.resolve_endpoint(model)
                provider, _ = parse_model_id(model)
            except Exception as err:
                raise _invalid() from err
            configs[step_id] = config
            effective.append(
                {
                    "id": step_id,
                    "model": model,
                    "provider": provider,
                    "configured": self.runtime.mode == "live",
                    "executionMode": self.runtime.mode,
                    "generation": generation,
                    "appliedPreferences": applied,
                    "systemPrompt": prompt,
                    "skills": skills,
                    "tools": [],
                    "directionCount": config.get("directionCount") or 2,
                }
            )
        view = {
            "workId": work["id"],
            "revision": revision,
            "document": clone(document),
            "files": files,
            "effective": effective,
        }
        if check_contract("authorConfigViewSchema", view):
            raise _invalid()
        return {"configs": configs, "view": view}

    def _version(self, work_id: str) -> tuple[dict[str, Any], int]:
        saved = self.store.get_author_config(work_id)
        if saved is None:
            return {"preferences": {}, "defaults": {}, "steps": {}}, 0
        return saved["document"], saved["revision"]

    def get(self, work_id: str) -> dict[str, Any]:
        document, revision = self._version(work_id)
        return self._resolve(self._work(work_id), document, revision)["view"]

    def save(self, work_id: str, request: dict[str, Any]) -> dict[str, Any]:
        if check_contract("authorConfigSaveSchema", request):
            raise _invalid()
        prior = self.store.get_author_config_receipt(work_id, request["requestId"])
        if prior is not None:
            if prior["revision"] != request["expectedRevision"] + 1 or not json_equal(prior["document"], request["document"]):
                raise KnownError("version-conflict", "request identity already used")
            self.on_saved(work_id)
            return prior
        self._resolve(self._work(work_id), request["document"], request["expectedRevision"] + 1)
        receipt = self.store.save_author_config(work_id, request)
        self.on_saved(work_id)
        return receipt

    def snapshot(self, work: dict[str, Any]) -> dict[str, dict[str, Any]]:
        document, revision = self._version(work["id"])
        return self._resolve(work, document, revision)["configs"]
