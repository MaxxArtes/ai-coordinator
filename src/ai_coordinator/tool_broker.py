"""Tool Broker and Authorization Subsystem for AI Coordinator (Phase 4B.5.3).

Provides centralized, mediated tool execution for worker processes:
1. Deny-by-default access control for all tools and operations.
2. Contextual authorization binding requests to task_id, run_id, worker process identity and project.
3. Cryptographic, ephemeral capability tokens (HMAC-SHA256) with least privilege, expiration, and replay protection.
4. Per-tool execution policies (allow, deny, requires_approval).
5. Strict mutation protection preventing workers from altering checkpoints, database, private tasks, or credentials.
6. Operational rate limits (max calls, payload bytes, timeout).
7. Structured audit trails with correlation IDs preparing for Phase 4B.5.4.
8. File-based mailbox and loopback mediation for sandboxed workers.
"""

from __future__ import annotations

import ast
import base64
from dataclasses import asdict, dataclass, field
from enum import Enum
import errno
import hashlib
import hmac
import json
import os
from pathlib import Path
import sqlite3
import stat
import subprocess
import threading
import fnmatch
import re
import time
from typing import Any, Callable, Dict, List, Optional, Set, Tuple, Union
import uuid

from .fs_sandbox import FileSandboxSecurityError, validate_contained_path, PathTraversalError, ReparseEscapeError, is_reparse_point_or_symlink
from .process import ProcessSupervisor

_CORRELATION_ID_RE = re.compile(r"[0-9a-f][0-9a-f-]{11,39}")
READ_BATCH_TOOLS = ("workspace_read_lines", "workspace_list_dir", "workspace_python_symbols", "workspace_search")
READ_BATCH_DEFAULT_BYTES = 131_072
READ_BATCH_MAX_BYTES = 262_144
READ_BATCH_MAX_SECONDS = 30.0

if os.name == "nt":
    import ctypes
    from ctypes import wintypes
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    FILE_LIST_DIRECTORY = 0x0001
    SYNCHRONIZE = 0x00100000
    FILE_SHARE_READ = 0x00000001
    FILE_SHARE_WRITE = 0x00000002
    OPEN_EXISTING = 3
    FILE_FLAG_BACKUP_SEMANTICS = 0x02000000
    FILE_FLAG_OPEN_REPARSE_POINT = 0x00200000
    FILE_ATTRIBUTE_REPARSE_POINT = 0x00000400
    INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

    # Without explicit prototypes ctypes returns a C int: a failed CreateFileW came
    # back as -1, which never equals INVALID_HANDLE_VALUE (2**64-1) on 64-bit
    # Python, so a failed open was taken as a pinned handle.
    kernel32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                                     wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.GetFileAttributesW.argtypes = [wintypes.LPCWSTR]
    kernel32.GetFileAttributesW.restype = wintypes.DWORD
    kernel32.GetFinalPathNameByHandleW.argtypes = [wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD]
    kernel32.GetFinalPathNameByHandleW.restype = wintypes.DWORD
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL


class _PinnedDirectory:
    """Pins a directory against concurrent replacement, deletion, or symlink/junction swaps.

    On Windows: Opens and holds an OS handle with FILE_FLAG_BACKUP_SEMANTICS | FILE_FLAG_OPEN_REPARSE_POINT
                without FILE_SHARE_DELETE, preventing deletion, renaming, or junction swap by other processes.
    On POSIX: Opens and holds a directory file descriptor with O_RDONLY | O_DIRECTORY | O_NOFOLLOW.
              When parent_fd and component_name are provided, descends strictly relative to parent_fd
              using a single component name without slashes, ensuring O_NOFOLLOW blocks intermediate symlinks.
    """
    def __init__(
        self,
        dir_path: Union[str, Path],
        sbox: Union[str, Path],
        parent_fd: Optional[int] = None,
        component_name: Optional[str] = None,
        raise_on_fatal: bool = False,
    ):
        self.raw_path = Path(dir_path)
        self.sbox = Path(sbox).resolve()
        self.parent_fd = parent_fd
        self.component_name = component_name
        self.raise_on_fatal = raise_on_fatal
        self.handle: Optional[int] = None
        self.dir_fd: Optional[int] = None

    def is_pinned(self) -> bool:
        if os.name == "nt":
            return self.handle is not None and self.handle != INVALID_HANDLE_VALUE
        return self.dir_fd is not None

    def pin(self) -> None:
        if self.parent_fd is None and not self.raw_path.exists() and not self.raw_path.is_symlink():
            return

        # 1. Direct symlink / reparse check on unresolved raw path (when no parent_fd)
        if self.parent_fd is None and (self.raw_path.is_symlink() or is_reparse_point_or_symlink(self.raw_path)):
            if self.raise_on_fatal:
                raise ReparseEscapeError(f"Diretorio protegido e um link simbolico ou reparse point: {self.raw_path}")
            raise FileSandboxSecurityError(f"Link simbolico detectado no diretorio: {self.raw_path}")

        if os.name == "nt":
            attrs = kernel32.GetFileAttributesW(str(self.raw_path))
            if attrs != 0xFFFFFFFF and (attrs & FILE_ATTRIBUTE_REPARSE_POINT):
                if self.raise_on_fatal:
                    raise ReparseEscapeError(f"Diretorio protegido e um reparse point / junction: {self.raw_path}")
                raise FileSandboxSecurityError(f"Reparse point detectado no diretorio: {self.raw_path}")

            h = kernel32.CreateFileW(
                str(self.raw_path),
                FILE_LIST_DIRECTORY | SYNCHRONIZE,
                FILE_SHARE_READ | FILE_SHARE_WRITE,  # NOTE: NO FILE_SHARE_DELETE
                None,
                OPEN_EXISTING,
                FILE_FLAG_BACKUP_SEMANTICS | FILE_FLAG_OPEN_REPARSE_POINT,
                None,
            )
            if not h or h == INVALID_HANDLE_VALUE:
                err = ctypes.get_last_error()
                if self.raise_on_fatal:
                    raise ReparseEscapeError(f"Falha ao fixar diretorio '{self.raw_path}' (WinError {err})")
                raise FileSandboxSecurityError(f"Falha ao fixar diretorio '{self.raw_path}': WinError {err}")
            self.handle = h

            # Re-verify through opened handle
            attrs_after = kernel32.GetFileAttributesW(str(self.raw_path))
            if attrs_after != 0xFFFFFFFF and (attrs_after & FILE_ATTRIBUTE_REPARSE_POINT):
                self.close()
                if self.raise_on_fatal:
                    raise ReparseEscapeError(f"Diretorio protegido e um reparse point: {self.raw_path}")
                raise FileSandboxSecurityError(f"Reparse point detectado: {self.raw_path}")

            buf = ctypes.create_unicode_buffer(1024)
            res = kernel32.GetFinalPathNameByHandleW(self.handle, buf, 1024, 0)
            if res == 0 or res >= 1024:
                # The containment of the pinned object cannot be proven: fail closed.
                err = ctypes.get_last_error()
                self.close()
                raise ReparseEscapeError(f"Nao foi possivel verificar o caminho final do diretorio fixado '{self.raw_path}' (WinError {err})")
            final_str = buf.value
            if final_str.startswith("\\\\?\\"):
                final_str = final_str[4:]
            final_path = Path(final_str).resolve()
            try:
                final_path.relative_to(self.sbox)
            except ValueError:
                self.close()
                raise ReparseEscapeError(f"Diretorio fixado '{self.raw_path}' escapa da sandbox: '{final_path}'")
        else:
            flags = os.O_RDONLY
            if hasattr(os, "O_DIRECTORY"):
                flags |= os.O_DIRECTORY
            if hasattr(os, "O_NOFOLLOW"):
                flags |= os.O_NOFOLLOW
            try:
                if self.parent_fd is not None and self.component_name:
                    self.dir_fd = os.open(self.component_name, flags, dir_fd=self.parent_fd)
                else:
                    self.dir_fd = os.open(str(self.raw_path), flags)
            except OSError as e:
                if e.errno == errno.ENOENT:
                    self.dir_fd = None
                    return
                target_name = self.component_name or str(self.raw_path)
                if e.errno in (errno.ELOOP, errno.EACCES) or self.raise_on_fatal:
                    raise ReparseEscapeError(f"Falha ao abrir descritor seguro do diretorio '{target_name}': {e}") from e
                raise FileSandboxSecurityError(f"Erro ao abrir descritor de diretorio '{target_name}': {e}") from e

            st = os.fstat(self.dir_fd)
            if not stat.S_ISDIR(st.st_mode):
                self.close()
                raise FileSandboxSecurityError(f"Caminho '{self.raw_path}' nao e diretorio regular")

    def close(self) -> None:
        if os.name == "nt" and self.handle is not None and self.handle != INVALID_HANDLE_VALUE:
            try:
                kernel32.CloseHandle(self.handle)
            except Exception:
                pass
            self.handle = None
        if os.name != "nt" and self.dir_fd is not None:
            try:
                os.close(self.dir_fd)
            except Exception:
                pass
            self.dir_fd = None


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class ToolBrokerError(Exception):
    """Base exception for all tool broker errors."""
    pass


class ToolAuditPersistenceError(ToolBrokerError):
    """Raised when audit log persistence fails under fail-closed policy."""
    pass


class ToolAccessDeniedError(ToolBrokerError):
    """Raised when access to a tool is denied by policy, token scope, or default deny."""
    pass


class InvalidCapabilityTokenError(ToolBrokerError):
    """Raised when a capability token is forged, tampered with, or invalid."""
    pass


class CapabilityTokenExpiredError(ToolBrokerError):
    """Raised when a capability token has expired past its validity window."""
    pass


class CapabilityTokenRevokedError(ToolBrokerError):
    """Raised when a capability token has been explicitly revoked."""
    pass


class BrokerRateLimitExceededError(ToolBrokerError):
    """Raised when worker exceeds allowed tool call count or payload size."""
    pass


class CallerIdentityMismatchError(ToolBrokerError):
    """Raised when process identity (PID/creation time) does not match token claim."""
    pass


class MutationNotPermittedError(ToolBrokerError):
    """Raised when a worker attempts an unauthorized mutation against protected assets."""
    pass


class ToolApprovalRequired(ToolBrokerError):
    """Raised when a tool policy specifies requires_approval and human clearance is pending."""
    def __init__(self, message: str, approval_id: str, tool_name: str, parameters: dict):
        super().__init__(message)
        self.approval_id = approval_id
        self.tool_name = tool_name
        self.parameters = parameters


# ---------------------------------------------------------------------------
# Policies and Data Classes
# ---------------------------------------------------------------------------

class ToolPolicyMode(str, Enum):
    ALLOW = "allow"
    DENY = "deny"
    REQUIRES_APPROVAL = "requires_approval"


@dataclass
class CapabilityToken:
    token_id: str
    task_id: str
    run_id: str
    worker_pid: int
    worker_create_time_ns: Optional[int]
    project_root: str
    allowed_tools: List[str]
    created_at: float
    expires_at: float
    max_calls: int
    calls_made: int = 0
    nonce: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    revoked: bool = False

    def is_expired(self, current_time: Optional[float] = None) -> bool:
        now = time.time() if current_time is None else current_time
        return now > self.expires_at


@dataclass
class ToolBrokerContext:
    task_id: str
    run_id: str
    caller_pid: int
    project_root: Path
    sandbox_root: Optional[Path]
    token: CapabilityToken
    correlation_id: str
    coordinator_private_dir: Optional[Path] = None


@dataclass
class ToolDefinition:
    name: str
    description: str
    handler: Callable[[ToolBrokerContext, dict], Any]
    policy_mode: ToolPolicyMode = ToolPolicyMode.DENY
    is_mutation: bool = False
    allowed_parameters: Optional[Set[str]] = None
    max_payload_bytes: int = 65536
    timeout_seconds: float = 10.0


@dataclass
class BrokerAuditRecord:
    correlation_id: str
    timestamp: str
    task_id: str
    run_id: str
    caller_pid: Optional[int]
    tool_name: str
    decision: str  # allowed, denied, requires_approval, rate_limited, invalid_token, error
    duration_ms: float
    parameters_summary: str
    result_summary: Optional[str] = None
    error: Optional[str] = None


# ---------------------------------------------------------------------------
# Cryptographic Capability Token Manager
# ---------------------------------------------------------------------------

class CapabilityTokenManager:
    """Issues and cryptographically validates HMAC-signed ephemeral capability tokens."""

    def __init__(
        self,
        supervisor_secret: Union[str, bytes],
        store: Optional[Any] = None,
        lock: Optional[threading.RLock] = None,
    ):
        if isinstance(supervisor_secret, str):
            self.secret = supervisor_secret.encode("utf-8")
        else:
            self.secret = bytes(supervisor_secret)
        if not self.secret:
            raise ValueError("supervisor_secret obrigatorio para emissao de tokens de capacidade")

        self.store = store
        self._lock = lock or getattr(store, "_lock", None) or threading.RLock()
        self._active_tokens: Dict[str, CapabilityToken] = {}
        self._revoked_token_ids: Set[str] = set()
        self._init_token_table()

    def _init_token_table(self) -> None:
        """Initialize persistent token storage table in SQLite if store is available."""
        if hasattr(self.store, "db") and self.store.db:
            self.store.db.execute("""
                CREATE TABLE IF NOT EXISTS tool_broker_tokens (
                    token_id TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL,
                    run_id TEXT NOT NULL,
                    worker_pid INTEGER NOT NULL,
                    worker_create_time_ns INTEGER,
                    project_root TEXT NOT NULL,
                    allowed_tools_json TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    expires_at REAL NOT NULL,
                    max_calls INTEGER NOT NULL,
                    calls_made INTEGER NOT NULL DEFAULT 0,
                    nonce TEXT NOT NULL,
                    revoked INTEGER NOT NULL DEFAULT 0,
                    revoked_at TEXT,
                    revocation_reason TEXT
                )
            """)
            self.store.db.execute("CREATE INDEX IF NOT EXISTS idx_tb_tokens_task ON tool_broker_tokens(task_id, run_id)")
            self.store.db.commit()

    def issue_token(
        self,
        task_id: str,
        run_id: str,
        worker_pid: int,
        project_root: Union[str, Path],
        allowed_tools: List[str],
        worker_create_time_ns: Optional[int] = None,
        ttl_seconds: float = 300.0,
        max_calls: int = 50,
    ) -> str:
        """Issue an authentic, signed capability token scoped to the worker."""
        if os.environ.get("AI_COORDINATOR_ROLE") == "worker":
            raise ToolAccessDeniedError("Workers subordinados estao proibidos de emitir tokens de capacidade")

        now = time.time()
        token_id = uuid.uuid4().hex[:16]
        cap = CapabilityToken(
            token_id=token_id,
            task_id=str(task_id),
            run_id=str(run_id),
            worker_pid=int(worker_pid),
            worker_create_time_ns=int(worker_create_time_ns) if worker_create_time_ns is not None else None,
            project_root=str(Path(project_root).resolve()),
            allowed_tools=list(allowed_tools),
            created_at=now,
            expires_at=now + max(0.01, float(ttl_seconds)),
            max_calls=max(1, int(max_calls)),
            calls_made=0,
            nonce=uuid.uuid4().hex[:12],
            revoked=False,
        )

        payload_dict = {
            "tid": cap.token_id,
            "tsk": cap.task_id,
            "run": cap.run_id,
            "pid": cap.worker_pid,
            "tns": cap.worker_create_time_ns,
            "prj": cap.project_root,
            "tls": cap.allowed_tools,
            "cat": cap.created_at,
            "exp": cap.expires_at,
            "max": cap.max_calls,
            "nnc": cap.nonce,
        }
        payload_bytes = json.dumps(payload_dict, separators=(",", ":"), sort_keys=True).encode("utf-8")
        b64_payload = base64.urlsafe_b64encode(payload_bytes).decode("ascii")

        sig = hmac.new(self.secret, b64_payload.encode("ascii"), hashlib.sha256).hexdigest()
        token_str = f"cap_{token_id}_{b64_payload}_{sig}"

        self._active_tokens[token_id] = cap

        if hasattr(self.store, "db") and self.store.db:
            self.store.db.execute("""
                INSERT OR REPLACE INTO tool_broker_tokens (
                    token_id, task_id, run_id, worker_pid, worker_create_time_ns,
                    project_root, allowed_tools_json, created_at, expires_at,
                    max_calls, calls_made, nonce, revoked
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, 0)
            """, (
                cap.token_id, cap.task_id, cap.run_id, cap.worker_pid, cap.worker_create_time_ns,
                cap.project_root, json.dumps(cap.allowed_tools), cap.created_at, cap.expires_at,
                cap.max_calls, cap.nonce
            ))
            self.store.db.commit()

        return token_str

    def revoke_token(self, token_id: str, reason: str = "revoked") -> None:
        """Revoke a token immediately in memory and SQLite."""
        self._revoked_token_ids.add(token_id)
        if token_id in self._active_tokens:
            self._active_tokens[token_id].revoked = True

        if hasattr(self.store, "db") and self.store.db:
            now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            self.store.db.execute("""
                UPDATE tool_broker_tokens
                SET revoked = 1, revoked_at = ?, revocation_reason = ?
                WHERE token_id = ?
            """, (now_iso, reason, token_id))
            self.store.db.commit()

    def verify_token(
        self,
        token_str: str,
        caller_pid: Optional[int] = None,
        tool_name: Optional[str] = None,
    ) -> CapabilityToken:
        """Verify signature, freshness, caller identity, and limits of a capability token."""
        if not isinstance(token_str, str) or not token_str.startswith("cap_"):
            raise InvalidCapabilityTokenError("Formato de token de capacidade invalido")

        token_id, _, payload_and_signature = token_str[4:].partition("_")
        b64_payload, separator, signature = payload_and_signature.rpartition("_")
        if not token_id or not b64_payload or not separator or not signature or not token_str.isascii():
            raise InvalidCapabilityTokenError("Estrutura do token de capacidade incorreta")

        # 1. Cryptographic HMAC verification
        expected_sig = hmac.new(self.secret, b64_payload.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature, expected_sig):
            raise InvalidCapabilityTokenError("Assinatura HMAC do token de capacidade falsificada ou invalida")

        try:
            payload_bytes = base64.urlsafe_b64decode(b64_payload.encode("ascii"))
            payload = json.loads(payload_bytes.decode("utf-8"))
        except (ValueError, UnicodeError) as e:
            raise InvalidCapabilityTokenError("Falha ao decodificar payload do token") from e
        if not isinstance(payload, dict) or payload.get("tid") != token_id:
            raise InvalidCapabilityTokenError("Identificador do token difere do payload assinado")

        # 2. Check revocation in memory or database
        if token_id in self._revoked_token_ids:
            raise CapabilityTokenRevokedError(f"Token de capacidade {token_id} foi revogado")

        if hasattr(self.store, "db") and self.store.db:
            try:
                with self._lock:
                    row = self.store.db.execute(
                        "SELECT revoked, calls_made, max_calls, expires_at FROM tool_broker_tokens WHERE token_id = ?",
                        (token_id,)
                    ).fetchone()
                    if row is None:
                        raise InvalidCapabilityTokenError("Registro persistente de capacidade ausente; solicite novo token")
                    db_revoked, db_calls, db_max, _ = row
                    if db_revoked:
                        self._revoked_token_ids.add(token_id)
                        raise CapabilityTokenRevokedError(f"Token de capacidade {token_id} foi revogado")
                    if db_calls >= db_max:
                        raise BrokerRateLimitExceededError(
                            f"Limite de chamadas do token ({db_max}) atingido pelo worker"
                        )
            except sqlite3.Error as e:
                raise ToolAuditPersistenceError(f"Falha de persistencia na verificacao de tokens: {e}") from e

        # 4. Check expiration
        now = time.time()
        if now > payload.get("exp", 0):
            raise CapabilityTokenExpiredError("Token de capacidade expirado pelo TTL de seguranca")

        # 5. Retrieve or sync in-memory tracker
        cap = self._active_tokens.get(token_id)
        if not cap:
            cap = CapabilityToken(
                token_id=payload["tid"],
                task_id=payload["tsk"],
                run_id=payload["run"],
                worker_pid=payload["pid"],
                worker_create_time_ns=payload.get("tns"),
                project_root=payload["prj"],
                allowed_tools=payload["tls"],
                created_at=payload["cat"],
                expires_at=payload["exp"],
                max_calls=payload["max"],
                nonce=payload["nnc"],
            )
            self._active_tokens[token_id] = cap

        if cap.revoked:
            raise CapabilityTokenRevokedError(f"Token de capacidade {token_id} revogado")

        # 6. Replay & Call limit enforcement (in-memory check)
        if cap.calls_made >= cap.max_calls:
            raise BrokerRateLimitExceededError(
                f"Limite de chamadas do token ({cap.max_calls}) atingido pelo worker"
            )

        # 7. Process Identity Binding (Anti-Spoofing & PID Recycling Protection)
        if cap.worker_pid and cap.worker_pid > 0:
            if caller_pid is None:
                raise CallerIdentityMismatchError(
                    f"PID do processo chamador e obrigatorio para tokens vinculados a workers (PID esperado: {cap.worker_pid})"
                )
            if int(caller_pid) != cap.worker_pid:
                raise CallerIdentityMismatchError(
                    f"Falsificacao de identidade: PID do chamador ({caller_pid}) difere do worker ({cap.worker_pid})"
                )
            # Verify PID creation time if present
            if cap.worker_create_time_ns is not None:
                ident = ProcessSupervisor.capture_identity(int(caller_pid))
                if not ident:
                    raise CallerIdentityMismatchError(
                        f"Processo do worker PID {caller_pid} inexistente no sistema operacional"
                    )
                if abs(ident.create_time_ns - cap.worker_create_time_ns) > 2_000_000_000:  # 2s tolerance
                    raise CallerIdentityMismatchError(
                        "Alerta de seguranca: PID recycling detectado para o processo do worker"
                    )

        # 8. Check tool scope
        if tool_name is not None and tool_name not in cap.allowed_tools and "*" not in cap.allowed_tools:
            raise ToolAccessDeniedError(
                f"Ferramenta '{tool_name}' fora do escopo autorizado do token de capacidade"
            )

        # 9. Atomic increment in SQLite
        if hasattr(self.store, "db") and self.store.db:
            try:
                with self._lock:
                    now = time.time()
                    cursor = self.store.db.execute("""
                        UPDATE tool_broker_tokens
                        SET calls_made = calls_made + 1
                        WHERE token_id = ? AND calls_made < max_calls AND revoked = 0 AND expires_at > ?
                    """, (token_id, now))
                    self.store.db.commit()
                    if cursor.rowcount == 0:
                        check_row = self.store.db.execute(
                            "SELECT revoked, calls_made, max_calls, expires_at FROM tool_broker_tokens WHERE token_id = ?",
                            (token_id,)
                        ).fetchone()
                        if check_row:
                            if check_row[0]:
                                self._revoked_token_ids.add(token_id)
                                raise CapabilityTokenRevokedError(f"Token de capacidade {token_id} foi revogado")
                            if check_row[1] >= check_row[2]:
                                raise BrokerRateLimitExceededError(f"Limite de chamadas do token ({check_row[2]}) atingido pelo worker")
                            if now >= check_row[3]:
                                raise CapabilityTokenExpiredError("Token de capacidade expirado pelo TTL de seguranca")
                        else:
                            raise InvalidCapabilityTokenError("Registro persistente de capacidade ausente; solicite novo token")
                        raise ToolAuditPersistenceError("Consumo atomico do token nao foi confirmado")
            except sqlite3.Error as e:
                raise ToolAuditPersistenceError(f"Falha de persistencia no contador de chamadas do token: {e}") from e

        cap.calls_made += 1
        return cap


# ---------------------------------------------------------------------------
# Tool Registry
# ---------------------------------------------------------------------------

class ToolRegistry:
    """Registry maintaining available tools, their policies, and handlers."""

    def __init__(self):
        self._tools: Dict[str, ToolDefinition] = {}

    def register(self, definition: ToolDefinition) -> None:
        if not definition.name or not re_valid_name(definition.name):
            raise ValueError(f"Nome de ferramenta invalido: {definition.name}")
        self._tools[definition.name] = definition

    def get(self, name: str) -> Optional[ToolDefinition]:
        return self._tools.get(name)

    def list_tools(self) -> List[Dict[str, Any]]:
        return [
            {
                "name": t.name,
                "description": t.description,
                "policy_mode": t.policy_mode.value,
                "is_mutation": t.is_mutation,
            }
            for t in self._tools.values()
        ]


def re_valid_name(name: str) -> bool:
    import re
    return bool(re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", name))


# ---------------------------------------------------------------------------
# Built-in Safe Tool Handlers
# ---------------------------------------------------------------------------

def _bounded_size(params: dict, name: str, default: int, ceiling: int) -> int:
    value = params.get(name, default)
    if type(value) is not int or value < 0:
        raise ValueError(f"Parametro '{name}' deve ser um inteiro nao negativo")
    return min(ceiling, value)


def _resolve_workspace_file(ctx: ToolBrokerContext, raw_path: Any) -> Path:
    if not raw_path or not isinstance(raw_path, str):
        raise ValueError("Parametro 'path' obrigatorio")

    # Determine base root: sandbox_root if specified, else project_root
    base_root = ctx.sandbox_root if ctx.sandbox_root else ctx.project_root

    # Validate against traversal and symlinks
    try:
        safe_target = validate_contained_path(raw_path, base_root)
    except (PathTraversalError, ReparseEscapeError, ValueError) as err:
        raise ToolAccessDeniedError(f"Acesso negado: caminho escapa da raiz autorizada: {err}")

    # Strictly verify target is NOT inside coordinator private directory
    if ctx.coordinator_private_dir:
        coord_priv = Path(ctx.coordinator_private_dir).resolve()
        if coord_priv == safe_target or coord_priv in safe_target.parents:
            raise ToolAccessDeniedError("Acesso negado: leitura de arquivos confidenciais do coordenador e proibida")

    if not safe_target.exists():
        raise FileNotFoundError(f"Arquivo nao encontrado: {raw_path}")
    if not safe_target.is_file():
        raise ValueError(f"O caminho especificado nao e um arquivo regular: {raw_path}")
    return safe_target

def _builtin_workspace_read_file(ctx: ToolBrokerContext, params: dict) -> dict:
    """Read file strictly inside authorized project root or worker sandbox."""
    raw_path = params.get("path")
    max_bytes = _bounded_size(params, "max_bytes", 65_536, 1_048_576)
    safe_target = _resolve_workspace_file(ctx, raw_path)
    with safe_target.open("rb") as stream:
        received = stream.read(max_bytes + 1)
    content = received[:max_bytes]
    text = content.decode("utf-8", errors="replace")
    return {
        "path": raw_path,
        "bytes_read": len(content),
        "content": text,
        "truncated": len(received) > max_bytes,
    }


def _builtin_workspace_read_lines(ctx: ToolBrokerContext, params: dict) -> dict:
    """Read a bounded, inclusive range of one-based text lines."""
    start = params.get("start_line")
    end = params.get("end_line")
    if type(start) is not int or type(end) is not int or not 1 <= start <= end or end - start >= 200:
        raise ValueError("Informe um intervalo inclusivo de ate 200 linhas, numeradas a partir de 1")

    raw_path = params.get("path")
    safe_target = _resolve_workspace_file(ctx, raw_path)
    scan_remaining = 1_048_576
    output_remaining = 65_536
    lines = []
    truncated = False
    with safe_target.open("rb") as stream:
        for number in range(1, end + 1):
            limit = scan_remaining if number < start else min(scan_remaining, output_remaining)
            raw_line = stream.readline(limit + 1)
            if not raw_line:
                break
            if len(raw_line) > limit:
                truncated = True
                break
            scan_remaining -= len(raw_line)
            if number >= start:
                output_remaining -= len(raw_line)
                lines.append(raw_line.removesuffix(b"\n").removesuffix(b"\r").decode("utf-8", errors="replace"))

    return {"path": raw_path, "start_line": start, "lines": lines, "truncated": truncated}


def _builtin_workspace_python_symbols(ctx: ToolBrokerContext, params: dict) -> dict:
    """Return declarations from a bounded Python source file without evaluating it."""
    raw_path = params.get("path")
    maximum = _bounded_size(params, "max_symbols", 100, 200)
    safe_target = _resolve_workspace_file(ctx, raw_path)
    if safe_target.suffix.lower() not in {".py", ".pyi"}:
        raise ValueError("A navegacao por simbolos Python aceita arquivos .py ou .pyi")
    source_limit = 262_144
    with safe_target.open("rb") as stream:
        source = stream.read(source_limit + 1)
    if len(source) > source_limit:
        raise ValueError("Arquivo excede o limite de 256 KiB para analise de simbolos")

    tree = ast.parse(source, filename=safe_target.name)
    stack = [(node, "") for node in reversed(tree.body)]
    symbols = []
    while stack:
        node, prefix = stack.pop()
        if not isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if len(symbols) >= maximum:
            return {"path": raw_path, "symbols": symbols, "truncated": True}
        name = prefix + node.name
        symbol = {"name": name, "start_line": node.lineno, "end_line": node.end_lineno}
        if isinstance(node, ast.ClassDef):
            symbol["kind"] = "class"
            stack.extend((child, name + ".") for child in reversed(node.body))
        else:
            symbol["kind"] = "async_function" if isinstance(node, ast.AsyncFunctionDef) else "function"
            args = node.args
            parameters = [arg.arg for arg in (*args.posonlyargs, *args.args)]
            if args.vararg:
                parameters.append("*" + args.vararg.arg)
            parameters.extend(arg.arg for arg in args.kwonlyargs)
            if args.kwarg:
                parameters.append("**" + args.kwarg.arg)
            symbol["parameters"] = parameters
        symbols.append(symbol)

    return {"path": raw_path, "symbols": symbols, "truncated": False}


_SEARCH_SKIP_DIRS = {".git", ".hg", ".svn", "node_modules", "__pycache__", ".venv", "venv",
                     ".mypy_cache", ".pytest_cache", ".tox"}
SEARCH_MAX_FILES = 2_000
SEARCH_MAX_FILE_BYTES = 1_048_576
SEARCH_SCAN_BUDGET = 16 * 1_048_576
SEARCH_LINE_CHARS = 240


def _builtin_workspace_search(ctx: ToolBrokerContext, params: dict) -> dict:
    """Bounded text search inside the authorized root, returning path, line and a clipped line.

    Literal by default; ``regex=True`` opts into regular expressions (pattern up to 200
    characters). Symlinks, reparse points, the coordinator private directory, binary
    files and common tool caches are skipped. Scan limits: 2,000 files, 1 MiB per file,
    16 MiB in total, up to 200 matches.
    """
    pattern = params.get("pattern")
    if not isinstance(pattern, str) or not 1 <= len(pattern) <= 200:
        raise ValueError("Parametro 'pattern' deve ter de 1 a 200 caracteres")
    use_regex = params.get("regex", False)
    ignore_case = params.get("ignore_case", False)
    if type(use_regex) is not bool or type(ignore_case) is not bool:
        raise ValueError("'regex' e 'ignore_case' devem ser booleanos")
    name_glob = params.get("glob")
    if name_glob is not None and (not isinstance(name_glob, str) or not 1 <= len(name_glob) <= 64):
        raise ValueError("Parametro 'glob' deve ter de 1 a 64 caracteres")
    subpath = params.get("path", ".")
    if not isinstance(subpath, str):
        raise ValueError("Parametro 'path' deve ser string")
    max_matches = max(1, _bounded_size(params, "max_matches", 50, 200))
    try:
        compiled = re.compile(pattern if use_regex else re.escape(pattern), re.IGNORECASE if ignore_case else 0)
    except re.error as err:
        raise ValueError(f"Expressao regular invalida: {err}") from err

    base_root = ctx.sandbox_root if ctx.sandbox_root else ctx.project_root
    try:
        safe_target = validate_contained_path(subpath, base_root)
    except (PathTraversalError, ReparseEscapeError, ValueError) as err:
        raise ToolAccessDeniedError(f"Acesso negado: caminho escapa da raiz autorizada: {err}")
    coord_priv = Path(ctx.coordinator_private_dir).resolve() if ctx.coordinator_private_dir else None

    def private(path: Path) -> bool:
        return coord_priv is not None and (coord_priv == path or coord_priv in path.parents)

    if private(safe_target):
        raise ToolAccessDeniedError("Acesso negado: busca em arquivos confidenciais do coordenador e proibida")
    if not safe_target.exists():
        raise FileNotFoundError(f"Caminho nao encontrado: {subpath}")

    def candidates():
        if safe_target.is_file():
            yield safe_target
            return
        for directory, dirnames, filenames in os.walk(safe_target, followlinks=False):
            current = Path(directory)
            dirnames[:] = sorted(d for d in dirnames if d not in _SEARCH_SKIP_DIRS
                                 and not is_reparse_point_or_symlink(current / d)
                                 and not private((current / d).resolve()))
            for filename in sorted(filenames):
                if name_glob is None or fnmatch.fnmatch(filename, name_glob):
                    yield current / filename

    root = Path(base_root).resolve()
    matches: list[dict] = []
    stats = {"files_scanned": 0, "skipped_large": 0, "skipped_binary": 0, "skipped_links": 0}
    scanned_bytes = 0
    truncated = False
    for file_path in candidates():
        if is_reparse_point_or_symlink(file_path):
            stats["skipped_links"] += 1
            continue
        if stats["files_scanned"] >= SEARCH_MAX_FILES:
            truncated = True
            break
        try:
            size = file_path.stat().st_size
        except OSError:
            continue
        if size > SEARCH_MAX_FILE_BYTES:
            stats["skipped_large"] += 1
            continue
        if scanned_bytes + size > SEARCH_SCAN_BUDGET:
            truncated = True
            break
        with open(file_path, "rb") as handle:
            data = handle.read(SEARCH_MAX_FILE_BYTES + 1)
        stats["files_scanned"] += 1
        scanned_bytes += len(data)
        if b"\0" in data[:8192]:
            stats["skipped_binary"] += 1
            continue
        relative = file_path.resolve().relative_to(root).as_posix()
        for number, line in enumerate(data.decode("utf-8", errors="replace").splitlines(), 1):
            if compiled.search(line):
                matches.append({"path": relative, "line": number, "text": line[:SEARCH_LINE_CHARS]})
                if len(matches) >= max_matches:
                    truncated = True
                    break
        if truncated:
            break
    return {"pattern": pattern, "path": subpath, "matches": matches, "truncated": truncated,
            "scanned_bytes": scanned_bytes, **stats}


def _builtin_workspace_list_dir(ctx: ToolBrokerContext, params: dict) -> dict:
    """List directory contents safely within project or sandbox root."""
    subpath = params.get("subpath", ".")
    if not isinstance(subpath, str):
        raise ValueError("Parametro 'subpath' deve ser string")
    max_entries = _bounded_size(params, "max_entries", 512, 2_048)

    base_root = ctx.sandbox_root if ctx.sandbox_root else ctx.project_root
    try:
        safe_target = validate_contained_path(subpath, base_root)
    except (PathTraversalError, ReparseEscapeError, ValueError) as err:
        raise ToolAccessDeniedError(f"Acesso negado: caminho escapa da raiz autorizada: {err}")

    coord_priv = Path(ctx.coordinator_private_dir).resolve() if ctx.coordinator_private_dir else None
    if coord_priv is not None and (coord_priv == safe_target or coord_priv in safe_target.parents):
        raise ToolAccessDeniedError("Acesso negado: listagem de diretorios confidenciais do coordenador e proibida")

    if not safe_target.exists() or not safe_target.is_dir():
        raise FileNotFoundError(f"Diretorio nao encontrado: {subpath}")

    entries = []
    truncated = False
    with os.scandir(safe_target) as children:
        for index, item in enumerate(children):
            if index >= max_entries:
                truncated = True
                break
            if coord_priv is not None:
                item_path = Path(item.path).resolve()
                if coord_priv == item_path or coord_priv in item_path.parents:
                    continue
            entries.append({
                "name": item.name,
                "is_dir": item.is_dir(),
                "size": item.stat().st_size if item.is_file() else 0,
            })

    return {"subpath": subpath, "entries": sorted(entries, key=lambda x: x["name"]), "truncated": truncated}


def _builtin_calculate_hash(ctx: ToolBrokerContext, params: dict) -> dict:
    """Compute cryptographic hash of provided content."""
    data = params.get("content", "")
    algo = params.get("algorithm", "sha256").lower()
    if algo not in ("sha256", "sha512", "md5"):
        raise ValueError(f"Algoritmo de hash nao suportado: {algo}")

    h = hashlib.new(algo)
    h.update(str(data).encode("utf-8"))
    return {"algorithm": algo, "digest": h.hexdigest()}


def _builtin_echo_payload(ctx: ToolBrokerContext, params: dict) -> dict:
    """Diagnostic echo tool."""
    return {"echo": params.get("payload")}


def _builtin_denied_stub(ctx: ToolBrokerContext, params: dict) -> Any:
    raise ToolAccessDeniedError("Esta ferramenta e restrita e nao pode ser executada por workers")


# ---------------------------------------------------------------------------
# Central Tool Broker
# ---------------------------------------------------------------------------

class ToolBroker:
    """Central authority and mediator for all delegated tool operations."""

    def __init__(
        self,
        store: Any,
        token_manager: Optional[CapabilityTokenManager] = None,
        registry: Optional[ToolRegistry] = None,
    ):
        self.store = store
        self._lock = getattr(store, "_lock", None) or threading.RLock()
        self.supervisor_key = getattr(store, "supervisor_key", "default_supervisor_key_hex")
        self.coordinator_private_dir = getattr(store, "root", None)

        self.token_manager = token_manager or CapabilityTokenManager(self.supervisor_key, store=self.store, lock=self._lock)
        self.registry = registry or ToolRegistry()
        self.audit_log: List[BrokerAuditRecord] = []
        self.pending_approvals: Dict[str, Dict[str, Any]] = {}

        self._init_audit_table()
        self._register_default_tools()

    def _init_audit_table(self) -> None:
        """Create tool_broker_audit SQLite ledger and immutability triggers if not present."""
        if hasattr(self.store, "db") and self.store.db:
            self.store.db.execute("""
                CREATE TABLE IF NOT EXISTS tool_broker_audit (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    correlation_id TEXT NOT NULL,
                    task_id TEXT NOT NULL,
                    run_id TEXT NOT NULL,
                    caller_pid INTEGER,
                    tool_name TEXT NOT NULL,
                    decision TEXT NOT NULL,
                    parameters_summary TEXT,
                    result_summary TEXT,
                    error TEXT,
                    duration_ms REAL NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)
            self.store.db.execute("""
                CREATE TRIGGER IF NOT EXISTS prevent_tool_broker_audit_update
                BEFORE UPDATE ON tool_broker_audit
                BEGIN
                    SELECT RAISE(ABORT, 'tool_broker_audit e imutavel: UPDATE proibido');
                END;
            """)
            self.store.db.execute("""
                CREATE TRIGGER IF NOT EXISTS prevent_tool_broker_audit_delete
                BEFORE DELETE ON tool_broker_audit
                BEGIN
                    SELECT RAISE(ABORT, 'tool_broker_audit e imutavel: DELETE proibido');
                END;
            """)
            self.store.db.commit()

    def _register_default_tools(self) -> None:
        """Register canonical standard tools."""
        # 1. Allowed safe tools
        self.registry.register(ToolDefinition(
            name="workspace_read_file",
            description="Leitura autorizada e segura de arquivo do projeto/sandbox",
            handler=_builtin_workspace_read_file,
            policy_mode=ToolPolicyMode.ALLOW,
            is_mutation=False,
            allowed_parameters={"path", "max_bytes"},
        ))
        self.registry.register(ToolDefinition(
            name="workspace_read_lines",
            description="Leitura autorizada de um intervalo de linhas do projeto/sandbox",
            handler=_builtin_workspace_read_lines,
            policy_mode=ToolPolicyMode.ALLOW,
            is_mutation=False,
            allowed_parameters={"path", "start_line", "end_line"},
        ))
        self.registry.register(ToolDefinition(
            name="workspace_python_symbols",
            description="Mapa de declaracoes de um arquivo Python autorizado",
            handler=_builtin_workspace_python_symbols,
            policy_mode=ToolPolicyMode.ALLOW,
            is_mutation=False,
            allowed_parameters={"path", "max_symbols"},
        ))
        self.registry.register(ToolDefinition(
            name="workspace_list_dir",
            description="Listagem autorizada de arquivos no diretorio",
            handler=_builtin_workspace_list_dir,
            policy_mode=ToolPolicyMode.ALLOW,
            is_mutation=False,
            allowed_parameters={"subpath", "max_entries"},
        ))
        self.registry.register(ToolDefinition(
            name="workspace_search",
            description="Busca textual limitada dentro da raiz autorizada",
            handler=_builtin_workspace_search,
            policy_mode=ToolPolicyMode.ALLOW,
            is_mutation=False,
            allowed_parameters={"pattern", "regex", "ignore_case", "glob", "path", "max_matches"},
        ))
        self.registry.register(ToolDefinition(
            name="calculate_hash",
            description="Calculo criptografico de resumo hash",
            handler=_builtin_calculate_hash,
            policy_mode=ToolPolicyMode.ALLOW,
            is_mutation=False,
            allowed_parameters={"algorithm", "content"},
        ))
        self.registry.register(ToolDefinition(
            name="echo_payload",
            description="Eco diagnostico de payload",
            handler=_builtin_echo_payload,
            policy_mode=ToolPolicyMode.ALLOW,
            is_mutation=False,
            allowed_parameters={"payload"},
        ))

        # 2. Denied privileged tools
        self.registry.register(ToolDefinition(
            name="read_supervisor_secret",
            description="Proibido: tentativa de leitura direta de segredos de autenticacao",
            handler=_builtin_denied_stub,
            policy_mode=ToolPolicyMode.DENY,
            is_mutation=False,
        ))
        self.registry.register(ToolDefinition(
            name="raw_sqlite_query",
            description="Proibido: consulta SQL direta na base de coordenacao",
            handler=_builtin_denied_stub,
            policy_mode=ToolPolicyMode.DENY,
            is_mutation=False,
        ))
        self.registry.register(ToolDefinition(
            name="mutate_checkpoint",
            description="Mutacao de checkpoint cognitivo (exige aprovacao previa)",
            handler=_builtin_denied_stub,
            policy_mode=ToolPolicyMode.REQUIRES_APPROVAL,
            is_mutation=True,
        ))

    def execute(
        self,
        token_str: str,
        tool_name: str,
        parameters: dict,
        caller_pid: Optional[int] = None,
        sandbox_root: Optional[Union[str, Path]] = None,
        correlation_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Authenticate, authorize, limit, execute, and audit a tool operation.

        ``correlation_id`` lets a trusted in-process caller pre-register the
        receipt identifier before dispatch, so a lost acknowledgement can be
        reconciled against the audit table instead of re-executing the step.
        """
        start_time = time.monotonic()
        if correlation_id is None:
            correlation_id = uuid.uuid4().hex[:12]
        elif not isinstance(correlation_id, str) or not _CORRELATION_ID_RE.fullmatch(correlation_id):
            raise ValueError("correlation_id deve conter de 12 a 40 caracteres [0-9a-f-]")
        iso_time = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        param_summary = json.dumps(parameters, default=str)[:500]

        # 1. Authenticate Token and Caller Process
        try:
            token = self.token_manager.verify_token(token_str, caller_pid=caller_pid)
        except ToolBrokerError as auth_err:
            duration_ms = (time.monotonic() - start_time) * 1000.0
            self._record_audit(
                correlation_id=correlation_id,
                timestamp=iso_time,
                task_id="unknown",
                run_id="unknown",
                caller_pid=caller_pid,
                tool_name=tool_name,
                decision="rate_limited" if isinstance(auth_err, BrokerRateLimitExceededError) else ("invalid_token" if isinstance(auth_err, (InvalidCapabilityTokenError, CapabilityTokenExpiredError, CapabilityTokenRevokedError)) else "denied"),
                duration_ms=duration_ms,
                parameters_summary=param_summary,
                error=str(auth_err),
            )
            raise

        task_id = token.task_id
        run_id = token.run_id

        # 2. Lookup Tool Definition (Deny-by-default for unregistered tools)
        tool_def = self.registry.get(tool_name)
        if not tool_def:
            duration_ms = (time.monotonic() - start_time) * 1000.0
            msg = f"Ferramenta desconhecida ou nao cadastrada no broker: '{tool_name}'"
            self._record_audit(
                correlation_id=correlation_id,
                timestamp=iso_time,
                task_id=task_id,
                run_id=run_id,
                caller_pid=caller_pid,
                tool_name=tool_name,
                decision="denied",
                duration_ms=duration_ms,
                parameters_summary=param_summary,
                error=msg,
            )
            raise ToolAccessDeniedError(msg)

        # 3. Check Token Tool Scope
        if tool_name not in token.allowed_tools and "*" not in token.allowed_tools:
            duration_ms = (time.monotonic() - start_time) * 1000.0
            msg = f"Ferramenta '{tool_name}' fora do escopo autorizado do token de capacidade"
            self._record_audit(
                correlation_id=correlation_id,
                timestamp=iso_time,
                task_id=task_id,
                run_id=run_id,
                caller_pid=caller_pid,
                tool_name=tool_name,
                decision="denied",
                duration_ms=duration_ms,
                parameters_summary=param_summary,
                error=msg,
            )
            raise ToolAccessDeniedError(msg)

        # 4. Policy Enforcement
        if tool_def.policy_mode == ToolPolicyMode.DENY:
            duration_ms = (time.monotonic() - start_time) * 1000.0
            msg = f"Operacao estritamente proibida por politica restrita do broker: '{tool_name}'"
            self._record_audit(
                correlation_id=correlation_id,
                timestamp=iso_time,
                task_id=task_id,
                run_id=run_id,
                caller_pid=caller_pid,
                tool_name=tool_name,
                decision="denied",
                duration_ms=duration_ms,
                parameters_summary=param_summary,
                error=msg,
            )
            raise ToolAccessDeniedError(msg)

        if tool_def.policy_mode == ToolPolicyMode.REQUIRES_APPROVAL:
            duration_ms = (time.monotonic() - start_time) * 1000.0
            approval_id = uuid.uuid4().hex[:16]
            self.pending_approvals[approval_id] = {
                "approval_id": approval_id,
                "task_id": task_id,
                "run_id": run_id,
                "tool_name": tool_name,
                "parameters": parameters,
                "created_at": iso_time,
                "status": "pending",
            }
            msg = f"A operacao '{tool_name}' requer aprovacao humana previa (ID: {approval_id})"
            self._record_audit(
                correlation_id=correlation_id,
                timestamp=iso_time,
                task_id=task_id,
                run_id=run_id,
                caller_pid=caller_pid,
                tool_name=tool_name,
                decision="requires_approval",
                duration_ms=duration_ms,
                parameters_summary=param_summary,
                error=msg,
            )
            raise ToolApprovalRequired(msg, approval_id=approval_id, tool_name=tool_name, parameters=parameters)

        # 4. Payload Size Limit
        encoded_payload_len = len(json.dumps(parameters))
        if encoded_payload_len > tool_def.max_payload_bytes:
            duration_ms = (time.monotonic() - start_time) * 1000.0
            msg = f"Tamanho do payload ({encoded_payload_len} bytes) excede o limite ({tool_def.max_payload_bytes} bytes)"
            self._record_audit(
                correlation_id=correlation_id,
                timestamp=iso_time,
                task_id=task_id,
                run_id=run_id,
                caller_pid=caller_pid,
                tool_name=tool_name,
                decision="rate_limited",
                duration_ms=duration_ms,
                parameters_summary=param_summary,
                error=msg,
            )
            raise BrokerRateLimitExceededError(msg)

        # 5. Parameter Validation
        if tool_def.allowed_parameters is not None:
            for k in parameters.keys():
                if k not in tool_def.allowed_parameters:
                    duration_ms = (time.monotonic() - start_time) * 1000.0
                    msg = f"Parametro nao permitido para a ferramenta '{tool_name}': '{k}'"
                    self._record_audit(
                        correlation_id=correlation_id,
                        timestamp=iso_time,
                        task_id=task_id,
                        run_id=run_id,
                        caller_pid=caller_pid,
                        tool_name=tool_name,
                        decision="denied",
                        duration_ms=duration_ms,
                        parameters_summary=param_summary,
                        error=msg,
                    )
                    raise ToolAccessDeniedError(msg)

        # 6. Strict Mutation Defense
        if tool_def.is_mutation:
            # Check target files/paths for unauthorized mutation
            for k in ("path", "target", "file", "destination"):
                val = parameters.get(k)
                if val and isinstance(val, str):
                    if "checkpoint" in val or "coordination" in val or "supervisor" in val or "auth" in val:
                        duration_ms = (time.monotonic() - start_time) * 1000.0
                        msg = f"Tentativa de mutacao de ativo confidencial bloqueada: '{val}'"
                        self._record_audit(
                            correlation_id=correlation_id,
                            timestamp=iso_time,
                            task_id=task_id,
                            run_id=run_id,
                            caller_pid=caller_pid,
                            tool_name=tool_name,
                            decision="denied",
                            duration_ms=duration_ms,
                            parameters_summary=param_summary,
                            error=msg,
                        )
                        raise MutationNotPermittedError(msg)

        # 7. Pre-execution fail-closed audit persistence: record authorization BEFORE running handler
        self._record_audit(
            correlation_id=correlation_id,
            timestamp=iso_time,
            task_id=task_id,
            run_id=run_id,
            caller_pid=caller_pid,
            tool_name=tool_name,
            decision="allowed",
            duration_ms=0.0,
            parameters_summary=param_summary,
        )

        # 8. Execute Tool Handler
        ctx = ToolBrokerContext(
            task_id=task_id,
            run_id=run_id,
            caller_pid=int(caller_pid or token.worker_pid),
            project_root=Path(token.project_root),
            sandbox_root=Path(sandbox_root).resolve() if sandbox_root else None,
            token=token,
            correlation_id=correlation_id,
            coordinator_private_dir=Path(self.coordinator_private_dir).resolve() if self.coordinator_private_dir else None,
        )

        try:
            result = tool_def.handler(ctx, parameters)
            duration_ms = (time.monotonic() - start_time) * 1000.0
            res_summary = json.dumps(result, default=str)[:500]

            self._record_audit(
                correlation_id=correlation_id,
                timestamp=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                task_id=task_id,
                run_id=run_id,
                caller_pid=caller_pid,
                tool_name=tool_name,
                decision="completed",
                duration_ms=duration_ms,
                parameters_summary=param_summary,
                result_summary=res_summary,
            )
            return {
                "status": "success",
                "result": result,
                "correlation_id": correlation_id,
                "duration_ms": duration_ms,
            }
        except Exception as e:
            duration_ms = (time.monotonic() - start_time) * 1000.0
            self._record_audit(
                correlation_id=correlation_id,
                timestamp=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                task_id=task_id,
                run_id=run_id,
                caller_pid=caller_pid,
                tool_name=tool_name,
                decision="error",
                duration_ms=duration_ms,
                parameters_summary=param_summary,
                error=str(e),
            )
            raise

    def execute_read_batch(
        self,
        token_str: str,
        steps: list[dict[str, Any]],
        *,
        caller_pid: Optional[int] = None,
        sandbox_root: Optional[Union[str, Path]] = None,
        correlation_ids: Optional[list[str]] = None,
        max_total_bytes: int = READ_BATCH_DEFAULT_BYTES,
        deadline_seconds: Optional[float] = None,
    ) -> dict[str, Any]:
        """Execute a small, explicit read-only plan using ordinary authorization per step.

        Every step is authorized and audited individually by :meth:`execute`.
        The batch stops before the next step when the deadline has passed, and
        withholds the payload of a completed step that would exceed the
        aggregate byte budget; its receipt is still returned. Completed steps
        are never retried here.
        """
        if not isinstance(steps, list) or not 1 <= len(steps) <= 8:
            raise ValueError("O lote deve conter de 1 a 8 operacoes de leitura")
        if not isinstance(max_total_bytes, int) or not 1 <= max_total_bytes <= READ_BATCH_MAX_BYTES:
            raise ValueError(f"max_total_bytes deve estar entre 1 e {READ_BATCH_MAX_BYTES}")
        if deadline_seconds is not None and not 0 < float(deadline_seconds) <= READ_BATCH_MAX_SECONDS:
            raise ValueError(f"deadline_seconds deve estar entre 0 e {READ_BATCH_MAX_SECONDS}")
        if correlation_ids is not None and (
            not isinstance(correlation_ids, list) or len(correlation_ids) != len(steps)
            or len(set(correlation_ids)) != len(correlation_ids)
        ):
            raise ValueError("correlation_ids deve ter um identificador unico por operacao")
        for step in steps:
            if not isinstance(step, dict) or set(step) != {"tool", "parameters"}:
                raise ValueError("Cada operacao deve conter apenas 'tool' e 'parameters'")
            if step["tool"] not in READ_BATCH_TOOLS:
                raise ValueError("Ferramenta indisponivel em lotes de leitura")
            if not isinstance(step["parameters"], dict):
                raise ValueError("Os parametros de cada operacao devem ser um objeto")
            if step["tool"] == "workspace_list_dir" and _bounded_size(
                step["parameters"], "max_entries", 512, 2_048,
            ) > 512:
                raise ValueError("Listagem em lote deve ter no maximo 512 entradas por operacao")
        if len(json.dumps(steps, separators=(",", ":"))) > 65_536:
            raise ValueError("O lote excede 64 KiB de parametros")

        # perf_counter: time.monotonic() ticks every ~15.6 ms on Windows with Python 3.11,
        # which silently ignored short batch deadlines there.
        started = time.perf_counter()
        total_bytes = 0
        results = []
        for index, step in enumerate(steps):
            if deadline_seconds is not None and index > 0 and time.perf_counter() - started >= float(deadline_seconds):
                return {"status": "partial", "completed": results, "stopped_index": index,
                        "reason": "deadline", "total_bytes": total_bytes}
            try:
                result = self.execute(
                    token_str, step["tool"], step["parameters"],
                    caller_pid=caller_pid, sandbox_root=sandbox_root,
                    correlation_id=correlation_ids[index] if correlation_ids else None,
                )
            except (ToolBrokerError, OSError, ValueError) as error:
                return {"status": "failed", "completed": results, "failed_index": index,
                        "error": type(error).__name__, "total_bytes": total_bytes}
            size = len(json.dumps(result["result"], ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
            if total_bytes + size > max_total_bytes:
                withheld = {key: value for key, value in result.items() if key != "result"}
                withheld["result_withheld"] = True
                withheld["result_bytes"] = size
                results.append(withheld)
                return {"status": "partial", "completed": results, "stopped_index": index + 1,
                        "reason": "byte_budget", "total_bytes": total_bytes}
            total_bytes += size
            results.append(result)
        return {"status": "success", "completed": results, "total_bytes": total_bytes}

    def approve_request(self, approval_id: str, supervisor_key: str) -> bool:
        """Approve a pending human-in-the-loop tool operation."""
        if not supervisor_key or not hmac.compare_digest(str(supervisor_key).strip(), str(self.supervisor_key).strip()):
            raise ToolAccessDeniedError("Chave de supervisor invalida para aprovacao de operacao")

        req = self.pending_approvals.get(approval_id)
        if not req:
            return False
        req["status"] = "approved"
        req["approved_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        return True

    def process_mailbox(
        self,
        sandbox_root: Union[str, Path],
        expected_worker_pid: int,
        raise_on_fatal: bool = False,
    ) -> List[Dict[str, Any]]:
        """Process requests sent through the file-based sandbox mailbox with anti-symlink and anti-spoofing protection."""
        if expected_worker_pid is None or int(expected_worker_pid) <= 0:
            raise CallerIdentityMismatchError("Mailbox exige identificacao confiavel do worker supervisor (expected_worker_pid obrigatorio e positivo)")

        sbox = Path(sandbox_root).resolve()
        if not sbox.exists() or not sbox.is_dir():
            raise FileSandboxSecurityError(f"Raiz da sandbox invalida ou inexistente: {sandbox_root}")

        broker_dir = sbox / ".broker"
        req_dir = broker_dir / "requests"
        res_dir = broker_dir / "responses"

        # Anti-symlink/reparse defense on base hierarchy
        pinned_sbox = _PinnedDirectory(sbox, sbox, raise_on_fatal=raise_on_fatal)
        pinned_broker: Optional[_PinnedDirectory] = None
        pinned_req: Optional[_PinnedDirectory] = None
        pinned_res: Optional[_PinnedDirectory] = None

        def _require_pinned_nt(pinned: _PinnedDirectory, label: str) -> Optional[List[Dict[str, Any]]]:
            # pin() returns without a handle when the directory is missing at that
            # instant. A concurrent rename between the checks above and pin() would
            # otherwise leave the directory unpinned, and the later path-based
            # writes could follow a junction swapped in afterwards. Fail closed.
            if pinned.is_pinned():
                return None
            message = f"Diretorio {label} nao pode ser fixado (removido ou substituido durante o ciclo): {pinned.raw_path}"
            if raise_on_fatal:
                raise ReparseEscapeError(message)
            return [{"status": "error", "error": "SymlinkSecurityViolation", "message": message}]

        try:
            pinned_sbox.pin()

            if os.name == "nt":
                denied = _require_pinned_nt(pinned_sbox, "raiz da sandbox")
                if denied is not None:
                    return denied
                if not broker_dir.exists():
                    return []
                if is_reparse_point_or_symlink(broker_dir):
                    if raise_on_fatal:
                        raise ReparseEscapeError(f"Diretorio base da mailbox (.broker) e um link simbolico ou reparse point: {broker_dir}")
                    return [{
                        "status": "error",
                        "error": "SymlinkSecurityViolation",
                        "message": f"Diretorio base da mailbox (.broker) e um link simbolico ou reparse point: {broker_dir}",
                    }]
                validate_contained_path(broker_dir, sbox)
                pinned_broker = _PinnedDirectory(broker_dir, sbox, raise_on_fatal=raise_on_fatal)
                pinned_broker.pin()
                denied = _require_pinned_nt(pinned_broker, "base da mailbox (.broker)")
                if denied is not None:
                    return denied

                if not req_dir.exists():
                    return []
                if is_reparse_point_or_symlink(req_dir):
                    if raise_on_fatal:
                        raise ReparseEscapeError(f"Diretorio de requisicoes (.broker/requests) e um link simbolico ou reparse point: {req_dir}")
                    return [{
                        "status": "error",
                        "error": "SymlinkSecurityViolation",
                        "message": f"Diretorio de requisicoes (.broker/requests) e um link simbolico ou reparse point: {req_dir}",
                    }]
                validate_contained_path(req_dir, sbox)
                pinned_req = _PinnedDirectory(req_dir, sbox, raise_on_fatal=raise_on_fatal)
                pinned_req.pin()
                denied = _require_pinned_nt(pinned_req, "de requisicoes (.broker/requests)")
                if denied is not None:
                    return denied

                if res_dir.exists():
                    if is_reparse_point_or_symlink(res_dir):
                        if raise_on_fatal:
                            raise ReparseEscapeError(f"Diretorio de respostas (.broker/responses) e um link simbolico ou reparse point: {res_dir}")
                        return [{
                            "status": "error",
                            "error": "SymlinkSecurityViolation",
                            "message": f"Diretorio de respostas (.broker/responses) e um link simbolico ou reparse point: {res_dir}",
                        }]
                    validate_contained_path(res_dir, sbox)
                else:
                    res_dir.mkdir(parents=True, exist_ok=True)
                    if is_reparse_point_or_symlink(res_dir):
                        raise ReparseEscapeError(f"Diretorio de respostas recem-criado e um link simbolico ou reparse point: {res_dir}")
                    validate_contained_path(res_dir, sbox)
                pinned_res = _PinnedDirectory(res_dir, sbox, raise_on_fatal=raise_on_fatal)
                pinned_res.pin()
                denied = _require_pinned_nt(pinned_res, "de respostas (.broker/responses)")
                if denied is not None:
                    return denied
            else:
                # POSIX: strict relative descriptor descent from pinned_sbox.dir_fd
                if pinned_sbox.dir_fd is None:
                    raise FileSandboxSecurityError("Descritor seguro da raiz da sandbox indisponivel no ambiente POSIX")

                pinned_broker = _PinnedDirectory(
                    broker_dir, sbox, parent_fd=pinned_sbox.dir_fd, component_name=".broker", raise_on_fatal=raise_on_fatal
                )
                pinned_broker.pin()
                if not pinned_broker.is_pinned():
                    return []

                pinned_req = _PinnedDirectory(
                    req_dir, sbox, parent_fd=pinned_broker.dir_fd, component_name="requests", raise_on_fatal=raise_on_fatal
                )
                pinned_req.pin()
                if not pinned_req.is_pinned():
                    return []

                # Ensure responses directory exists relative to broker_fd
                try:
                    os.mkdir("responses", 0o700, dir_fd=pinned_broker.dir_fd)
                except FileExistsError:
                    pass
                except OSError as mk_err:
                    if raise_on_fatal:
                        raise ReparseEscapeError(f"Falha ao criar responses via descritor de broker: {mk_err}") from mk_err

                pinned_res = _PinnedDirectory(
                    res_dir, sbox, parent_fd=pinned_broker.dir_fd, component_name="responses", raise_on_fatal=raise_on_fatal
                )
                pinned_res.pin()
                if not pinned_res.is_pinned():
                    raise FileSandboxSecurityError("Descritor seguro de responses indisponivel no ambiente POSIX")

            results = []

            # Determine request items
            if os.name != "nt":
                if pinned_req.dir_fd is None or pinned_res.dir_fd is None:
                    raise FileSandboxSecurityError("Descritores de requisicoes/respostas indisponiveis no ambiente POSIX")
                req_names = sorted([f for f in os.listdir(pinned_req.dir_fd) if f.endswith(".json")])
            else:
                req_names = sorted([f.name for f in req_dir.glob("*.json")])

            for req_name in req_names:
                try:
                    if "/" in req_name or "\\" in req_name or req_name in (".", ".."):
                        continue

                    # Read & stat request safely
                    if os.name != "nt":
                        st = os.stat(req_name, dir_fd=pinned_req.dir_fd, follow_symlinks=False)
                        if stat.S_ISLNK(st.st_mode):
                            try:
                                os.unlink(req_name, dir_fd=pinned_req.dir_fd)
                            except Exception:
                                pass
                            if raise_on_fatal:
                                raise ReparseEscapeError(
                                    f"Link simbolico detectado em arquivo de requisicao: {req_name}"
                                )
                            status_obj = {
                                "status": "error",
                                "error": "SymlinkSecurityViolation",
                                "message": f"Link simbolico detectado em arquivo de requisicao: {req_name}",
                            }
                            results.append(status_obj)
                            continue
                        if not stat.S_ISREG(st.st_mode):
                            continue

                        req_open_flags = os.O_RDONLY
                        if hasattr(os, "O_NOFOLLOW"):
                            req_open_flags |= os.O_NOFOLLOW
                        r_fd = os.open(req_name, req_open_flags, dir_fd=pinned_req.dir_fd)
                        try:
                            with os.fdopen(r_fd, "rb") as rf:
                                raw = rf.read().decode("utf-8")
                        except Exception:
                            try:
                                os.close(r_fd)
                            except Exception:
                                pass
                            raise
                    else:
                        req_file = req_dir / req_name
                        if req_file.is_symlink() or is_reparse_point_or_symlink(req_file):
                            try:
                                req_file.unlink()
                            except Exception:
                                pass
                            if raise_on_fatal:
                                raise ReparseEscapeError(
                                    f"Link simbolico ou reparse point detectado em arquivo de requisicao: {req_file.name}"
                                )
                            status_obj = {
                                "status": "error",
                                "error": "SymlinkSecurityViolation",
                                "message": f"Link simbolico ou reparse point detectado em arquivo de requisicao: {req_file.name}",
                            }
                            results.append(status_obj)
                            continue

                        validate_contained_path(req_file, req_dir)
                        validate_contained_path(req_file, sbox)
                        raw = req_file.read_text(encoding="utf-8")

                    payload = json.loads(raw)
                    token_str = payload.get("token")
                    tool_name = payload.get("tool")
                    params = payload.get("parameters", {})
                    declared_pid = payload.get("caller_pid")

                    # Anti-spoofing: verify caller PID against sandbox's expected worker PID
                    if declared_pid is not None and int(declared_pid) != int(expected_worker_pid):
                        is_descendant = False
                        if os.name != "nt":
                            try:
                                ppid_out = subprocess.check_output(
                                    ["ps", "-o", "ppid=", "-p", str(int(declared_pid))],
                                    text=True,
                                    stderr=subprocess.DEVNULL,
                                ).strip()
                                if ppid_out and int(ppid_out) == int(expected_worker_pid):
                                    is_descendant = True
                            except Exception:
                                pass
                        if not is_descendant:
                            raise CallerIdentityMismatchError(
                                f"Mailbox spoofing detectado: caller_pid ({declared_pid}) diverge do worker da sandbox ({expected_worker_pid})"
                            )
                    effective_pid = int(expected_worker_pid)

                    res = self.execute(
                        token_str=token_str,
                        tool_name=tool_name,
                        parameters=params,
                        caller_pid=effective_pid,
                        sandbox_root=sbox,
                    )
                    status_obj = {"status": "success", "response": res}
                except (
                    CallerIdentityMismatchError,
                    InvalidCapabilityTokenError,
                    MutationNotPermittedError,
                    FileSandboxSecurityError,
                    ToolAuditPersistenceError,
                ) as fatal_sec_err:
                    if raise_on_fatal:
                        raise
                    status_obj = {"status": "error", "error": type(fatal_sec_err).__name__, "message": str(fatal_sec_err)}
                except Exception as e:
                    status_obj = {"status": "error", "error": type(e).__name__, "message": str(e)}

                # Deposit response
                try:
                    res_filename = f"res_{Path(req_name).stem}.json"
                    tmp_res_filename = f".tmp_{uuid.uuid4().hex}_{res_filename}"
                    payload_bytes = json.dumps(status_obj, indent=2).encode("utf-8")

                    if os.name != "nt":
                        open_flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
                        if hasattr(os, "O_NOFOLLOW"):
                            open_flags |= os.O_NOFOLLOW
                        w_fd = os.open(tmp_res_filename, open_flags, 0o600, dir_fd=pinned_res.dir_fd)
                        try:
                            with os.fdopen(w_fd, "wb") as wf:
                                wf.write(payload_bytes)
                                wf.flush()
                                os.fsync(wf.fileno())
                        except Exception:
                            try:
                                os.close(w_fd)
                            except Exception:
                                pass
                            raise

                        try:
                            os.replace(tmp_res_filename, res_filename, src_dir_fd=pinned_res.dir_fd, dst_dir_fd=pinned_res.dir_fd)
                        except TypeError as te:
                            raise FileSandboxSecurityError(f"os.replace com dir_fd nao suportado: {te}") from te
                    else:
                        if is_reparse_point_or_symlink(broker_dir) or is_reparse_point_or_symlink(res_dir):
                            raise ReparseEscapeError("Hierarquia de respostas da mailbox foi substituida por symlink ou reparse point durante o ciclo")
                        validate_contained_path(res_dir, sbox)

                        res_file = res_dir / res_filename
                        validate_contained_path(res_file, sbox)
                        validate_contained_path(res_file, res_dir)

                        if res_file.exists() and (res_file.is_symlink() or is_reparse_point_or_symlink(res_file)):
                            try:
                                res_file.unlink()
                            except Exception:
                                pass
                            if raise_on_fatal:
                                raise ReparseEscapeError(f"Symlink detectado no caminho de resposta da mailbox: {res_file.name}")

                        tmp_res_file = res_dir / tmp_res_filename
                        with open(tmp_res_file, "wb") as f:
                            f.write(payload_bytes)
                            f.flush()
                            os.fsync(f.fileno())

                        if is_reparse_point_or_symlink(tmp_res_file):
                            try:
                                tmp_res_file.unlink()
                            except Exception:
                                pass
                            raise ReparseEscapeError(f"Arquivo temporario de resposta e um symlink/reparse point: {tmp_res_file.name}")

                        os.replace(tmp_res_file, res_file)
                except (ReparseEscapeError, FileSandboxSecurityError):
                    if raise_on_fatal:
                        raise
                except Exception as res_err:
                    raise OSError(f"Falha de seguranca ao gravar resposta da mailbox ({res_filename}): {res_err}") from res_err

                # Unlink processed request
                try:
                    if os.name != "nt":
                        os.unlink(req_name, dir_fd=pinned_req.dir_fd)
                    else:
                        req_file = req_dir / req_name
                        if req_file.exists():
                            req_file.unlink()
                except Exception as unlink_err:
                    raise OSError(f"Falha de seguranca ao remover requisicao processada da mailbox ({req_name}): {unlink_err}") from unlink_err

                results.append(status_obj)

            return results
        finally:
            if pinned_res:
                pinned_res.close()
            if pinned_req:
                pinned_req.close()
            if pinned_broker:
                pinned_broker.close()
            if pinned_sbox:
                pinned_sbox.close()

    def _record_audit(
        self,
        correlation_id: str,
        timestamp: str,
        task_id: str,
        run_id: str,
        caller_pid: Optional[int],
        tool_name: str,
        decision: str,
        duration_ms: float,
        parameters_summary: str,
        result_summary: Optional[str] = None,
        error: Optional[str] = None,
    ) -> None:
        """Record audit event in memory and SQLite under a fail-closed policy."""
        record = BrokerAuditRecord(
            correlation_id=correlation_id,
            timestamp=timestamp,
            task_id=task_id,
            run_id=run_id,
            caller_pid=caller_pid,
            tool_name=tool_name,
            decision=decision,
            duration_ms=duration_ms,
            parameters_summary=parameters_summary,
            result_summary=result_summary,
            error=error,
        )
        self.audit_log.append(record)

        if hasattr(self.store, "db") and self.store.db:
            try:
                with getattr(self, "_lock", threading.Lock()):
                    self.store.db.execute("""
                        INSERT INTO tool_broker_audit (
                            correlation_id, task_id, run_id, caller_pid,
                            tool_name, decision, parameters_summary,
                            result_summary, error, duration_ms, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        correlation_id, task_id, run_id, caller_pid,
                        tool_name, decision, parameters_summary,
                        result_summary, error, duration_ms, timestamp
                    ))
                    self.store.db.commit()
            except Exception as e:
                raise ToolAuditPersistenceError(f"Falha critica ao persistir auditoria do broker: {e}") from e

    def query_audit_log(
        self,
        task_id: Optional[str] = None,
        run_id: Optional[str] = None,
        decision: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Query audited tool decisions."""
        if hasattr(self.store, "db"):
            query = "SELECT * FROM tool_broker_audit WHERE 1=1"
            params: list[Any] = []
            if task_id:
                query += " AND task_id=?"
                params.append(task_id)
            if run_id:
                query += " AND run_id=?"
                params.append(run_id)
            if decision:
                query += " AND decision=?"
                params.append(decision)
            query += " ORDER BY id ASC"
            cursor = self.store.db.execute(query, params)
            return [dict(row) for row in cursor.fetchall()]

        # Fallback to in-memory audit log
        res = []
        for r in self.audit_log:
            if task_id and r.task_id != task_id:
                continue
            if run_id and r.run_id != run_id:
                continue
            if decision and r.decision != decision:
                continue
            res.append(asdict(r))
        return res
