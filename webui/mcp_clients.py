# -*- coding: utf-8 -*-
"""AI 控制（MCP）：一键把小肥猴 H3-tela Studio 接进本机各家 AI 客户端（照花果山画布的做法）。

只改各客户端固定的用户级配置文件里 h3-tela-studio 这一条；写之前在原文件旁边备份，原子写入。
认不准的写法一律不动，提示手动添加。没有配置文件的客户端（豆包、Trae、Cherry Studio 等）给 HTTP 地址或 JSON 让用户自己粘贴。
只用标准库（Studio 自带的 Python 没有 yaml），YAML 类的配置用保守的文本改法。
"""
import json
import os
import re
import time
import uuid
from pathlib import Path

NAME = "h3-tela-studio"
BEGIN = "# >>> 小肥猴 H3-tela Studio h3-tela-studio（由 Studio 一键接入，可在 Studio 里一键移除）>>>"
END = "# <<< 小肥猴 H3-tela Studio h3-tela-studio <<<"
KEEP_BACKUPS = 5


def _home():
    return Path(os.environ.get("USERPROFILE") or Path.home())


def _appdata():
    return Path(os.environ.get("APPDATA") or (_home() / "AppData" / "Roaming"))


def _local():
    return Path(os.environ.get("LOCALAPPDATA") or (_home() / "AppData" / "Local"))


def _first(cands, marker):
    for c in cands:
        if (c / marker).is_file():
            return c
    for c in cands:
        if c.is_dir():
            return c
    return cands[0]


def clients():
    h = _home()
    hh = _first(([Path(os.environ["HERMES_HOME"])] if os.environ.get("HERMES_HOME") else []) + [_local() / "hermes", h / ".hermes"], "config.yaml")
    qh = _first([h / ".qoder-cn", h / ".qoder"], "mcp.json")
    return [
        {"id": "claude-code", "label": "Claude Code", "kind": "json", "file": h / ".claude.json", "detect": [h / ".claude.json", h / ".claude"], "restart": "新开一个 Claude Code 会话（已开着的会话看不到）"},
        {"id": "claude", "label": "Claude 桌面版", "kind": "json", "file": _appdata() / "Claude" / "claude_desktop_config.json", "detect": [_appdata() / "Claude"], "restart": "完全退出并重新打开 Claude"},
        {"id": "codex", "label": "Codex", "kind": "toml", "file": h / ".codex" / "config.toml", "detect": [h / ".codex"], "restart": "重启 Codex"},
        {"id": "cursor", "label": "Cursor", "kind": "json", "file": h / ".cursor" / "mcp.json", "detect": [h / ".cursor"], "restart": "在 Cursor 设置的 MCP 里刷新，或重启 Cursor"},
        {"id": "windsurf", "label": "Windsurf", "kind": "json", "file": h / ".codeium" / "windsurf" / "mcp_config.json", "detect": [h / ".codeium" / "windsurf"], "restart": "在 Windsurf 的 MCP 面板里刷新，或重启 Windsurf"},
        {"id": "gemini", "label": "Gemini CLI", "kind": "json", "file": h / ".gemini" / "settings.json", "detect": [h / ".gemini"], "restart": "重开 Gemini CLI"},
        {"id": "vscode", "label": "VS Code", "kind": "vscode", "file": _appdata() / "Code" / "User" / "mcp.json", "detect": [_appdata() / "Code" / "User"], "restart": "在 VS Code 里重新加载窗口（Copilot 的 Agent 模式里可用）"},
        {"id": "kiro", "label": "Kiro", "kind": "json", "file": h / ".kiro" / "settings" / "mcp.json", "detect": [h / ".kiro"], "restart": "重启 Kiro"},
        {"id": "workbuddy", "label": "WorkBuddy", "kind": "json", "file": h / ".workbuddy" / "mcp.json", "detect": [h / ".workbuddy"], "restart": "在 WorkBuddy 里重新连接 MCP 或重启 WorkBuddy"},
        {"id": "qoder", "label": "Qoder", "kind": "json", "file": qh / "mcp.json", "detect": [h / ".qoder-cn", h / ".qoder"], "restart": "完全退出并重新打开 Qoder"},
        {"id": "zcode", "label": "ZCode", "kind": "zcode", "file": h / ".zcode" / "cli" / "config.json", "detect": [h / ".zcode", _appdata() / "ZCode"], "restart": "在 ZCode 里新开会话（或重启 ZCode）"},
        {"id": "hermes", "label": "Hermes Agent", "kind": "yaml", "file": hh / "config.yaml", "detect": [hh], "restart": "重启 Hermes"},
        {"id": "dsh-hgs", "label": "DeepSeek Harness HGS", "kind": "dsh", "file": h / ".dsh-hgs" / "profiles" / "desktop" / "cordis.patch.yml", "detect": [h / ".dsh-hgs", _appdata() / "deepseek-harness-hgs"], "restart": "完全退出并重新打开 DeepSeek Harness HGS"},
        {"id": "dsh", "label": "DeepSeek Harness", "kind": "dsh", "file": h / ".dsh" / "profiles" / "desktop" / "cordis.patch.yml", "detect": [h / ".dsh", _appdata() / "@deepseek-ai" / "dsh-desktop"], "restart": "完全退出并重新打开 DeepSeek Harness"},
        # 没有可写配置文件的：在客户端里手动添加（HTTP 地址，或粘贴 JSON）
        {"id": "doubao", "label": "豆包", "kind": "manual", "file": None, "detect": [h / "Doubao", _local() / "Doubao", h / "DoubaoWork"],
         "how": "豆包「插件 · 技能 · 伙伴」→「＋ 添加」→ 自定义连接器，类型选 HTTP，粘贴刚复制的地址", "restart": "在豆包里保存连接器"},
        {"id": "trae", "label": "Trae", "kind": "manual", "file": None, "detect": [_appdata() / "Trae", _appdata() / "Trae CN", h / ".trae", h / ".trae-cn"],
         "how": "Trae 的 AI 侧栏 → 设置 → MCP →「添加」→「手动配置」，粘贴刚复制的 JSON", "restart": "保存后在 Trae 里刷新 MCP"},
        {"id": "cherry", "label": "Cherry Studio", "kind": "manual", "file": None, "detect": [_appdata() / "CherryStudio"],
         "how": "Cherry Studio 设置 → MCP 服务器 → 添加 →「从 JSON 导入」粘贴刚复制的 JSON（也可以选「可流式传输的 HTTP」，填设置页上的 HTTP 地址）", "restart": "保存后打开这个 MCP 的开关"},
    ]


def client(cid):
    for c in clients():
        if c["id"] == cid:
            return c
    raise ValueError("不支持的客户端")


def _q(v):
    return json.dumps(v, ensure_ascii=False)


# ---------------- 文件 ----------------
def _read(path):
    try:
        return path.read_bytes().decode("utf-8-sig")       # 保留原来的换行（CRLF 还是 LF）
    except FileNotFoundError:
        return None


def _backup(path):
    if not path.exists():
        return None
    target = path.with_name(path.name + ".feihou-backup-" + time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6])
    target.write_bytes(path.read_bytes())
    for old in sorted(path.parent.glob(path.name + ".feihou-backup-*"))[:-KEEP_BACKUPS]:
        try:
            old.unlink()
        except OSError:
            pass
    return str(target)


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    try:
        with open(tmp, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        os.replace(tmp, path)
    finally:
        try:
            tmp.unlink()
        except FileNotFoundError:
            pass


def _nl(text):
    return "\r\n" if "\r\n" in (text or "") else "\n"


def _strip_block(text):
    return re.compile(r"(?:(?<=\n)\r?\n)?" + re.escape(BEGIN) + r".*?" + re.escape(END) + r"[ \t]*(?:\r?\n)?", re.S).sub("", text)


# ---------------- JSON（mcpServers）----------------
def json_load(text):
    if text is None or not text.strip():
        return {}
    try:
        data = json.loads(text)
    except ValueError:
        raise ValueError("配置文件不是标准 JSON（可能带注释），没有修改，请手动添加")
    if not isinstance(data, dict):
        raise ValueError("配置文件不是 JSON 对象，没有修改")
    return data


def _json_put(text, keys, entry):
    data = json_load(text)
    node = data
    for k in keys:
        nxt = node.get(k)
        if nxt is None:
            nxt = node[k] = {}
        if not isinstance(nxt, dict):
            raise ValueError(f"{'.'.join(keys)} 不是对象，没有修改")
        node = nxt
    if entry is None:
        node.pop(NAME, None)
    else:
        node[NAME] = entry
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def _json_get(text, keys):
    try:
        node = json_load(text)
    except ValueError:
        return None
    for k in keys:
        node = node.get(k) if isinstance(node, dict) else None
    e = node.get(NAME) if isinstance(node, dict) else None
    return e if isinstance(e, dict) else None


JSON_KINDS = {  # kind: (键路径, 条目写法)
    "json": (["mcpServers"], lambda c, a: {"command": c, "args": a}),
    "vscode": (["servers"], lambda c, a: {"type": "stdio", "command": c, "args": a}),
    "zcode": (["mcp", "servers"], lambda c, a: {"type": "stdio", "command": c, "args": a}),
}


# ---------------- TOML（Codex）----------------
_TABLE = re.compile(r"^\s*\[\[?\s*([^\]]+?)\s*\]\]?\s*(?:#.*)?$")


def _toml_name(m):
    return m.group(1).replace('"', "").replace("'", "").replace(" ", "")


def _toml_remove_table(text):
    out, skipping = [], False
    for line in text.splitlines(keepends=True):
        m = _TABLE.match(line)
        if m:
            n = _toml_name(m)
            skipping = n == "mcp_servers." + NAME or n.startswith("mcp_servers." + NAME + ".")
        if not skipping:
            out.append(line)
    return "".join(out)


def toml_install(text, command, args):
    text = text or ""
    nl = _nl(text)
    text = _toml_remove_table(_strip_block(text))
    for line in text.splitlines():
        s = line.strip()
        if not s.startswith("#") and not _TABLE.match(line) and re.search(r"(?<![\w-])" + re.escape(NAME) + r"(?![\w-])", s):
            raise ValueError("config.toml 里用别的写法配置过 h3-tela-studio，请先手动删掉那一行再接入")
    if text and not text.endswith(("\n", "\r")):
        text += nl
    block = [BEGIN, f'[mcp_servers.{NAME}]', "command = " + _q(command), "args = [" + ", ".join(_q(a) for a in args) + "]",
             "startup_timeout_sec = 30", "tool_timeout_sec = 1800", END]
    return text + (nl if text.strip() else "") + nl.join(block) + nl


def toml_uninstall(text):
    return _toml_remove_table(_strip_block(text or ""))


def toml_entry(text):
    text = text or ""
    m = re.search(re.escape(BEGIN) + r"(.*?)" + re.escape(END), text, re.S)
    part = m.group(1) if m else None
    if part is None:
        grab, inside = [], False
        for line in text.splitlines():
            t = _TABLE.match(line)
            if t:
                inside = _toml_name(t) == "mcp_servers." + NAME
            if inside:
                grab.append(line)
        part = "\n".join(grab) if grab else None
    if part is None:
        return None
    a = re.search(r"^\s*args\s*=\s*(\[.*\])\s*$", part, re.M)
    try:
        return {"args": json.loads(a.group(1)) if a else []}
    except ValueError:
        return {"args": []}


# ---------------- YAML（Hermes：顶层映射里的 mcp_servers）：纯文本改，认不准就不动 ----------------
def _content_lines(text):
    return [l for l in text.splitlines() if l.strip() and not l.lstrip().startswith("#")]


def yaml_install(text, command, args):
    text = yaml_uninstall(text or "")
    nl = _nl(text)
    if "\t" in text:
        raise ValueError("config.yaml 里有制表符缩进，没有修改，请手动添加")
    for l in _content_lines(text):
        if not l[0].isspace() and not re.match(r"^[\w.-]+\s*:", l) and not l.startswith(("---", "...")):
            raise ValueError("config.yaml 的写法认不准，没有修改，请手动添加")
    lines = text.splitlines(keepends=True)
    hit = [i for i, l in enumerate(lines) if re.match(r"^mcp_servers\s*:", l)]
    if len(hit) > 1:
        raise ValueError("config.yaml 里有两处 mcp_servers，没有修改，请手动添加")
    if not hit:
        ind = "  "
        entry = [ind + NAME + ":", ind * 2 + "command: " + _q(command), ind * 2 + "args: [" + ", ".join(_q(a) for a in args) + "]"]
        if text and not text.endswith(("\n", "\r")):
            text += nl
        return text + (nl if text.strip() else "") + nl.join([BEGIN, "mcp_servers:"] + entry + [END]) + nl
    i = hit[0]
    rest = re.sub(r"^mcp_servers\s*:", "", lines[i]).split("#")[0].strip()
    if rest not in ("", "{}", "null", "~"):
        raise ValueError("config.yaml 的 mcp_servers 是单行写法，没有修改，请手动添加")
    ind = "  "
    for l in lines[i + 1:]:
        if not l.strip() or l.lstrip().startswith("#"):
            continue
        m = re.match(r"^([ ]+)\S", l)
        if m:
            ind = m.group(1)
        break
    entry = [ind + NAME + ":", ind * 2 + "command: " + _q(command), ind * 2 + "args: [" + ", ".join(_q(a) for a in args) + "]"]
    lines[i] = "mcp_servers:" + nl
    return "".join(lines[:i + 1]) + nl.join([BEGIN] + entry + [END]) + nl + "".join(lines[i + 1:])


def yaml_uninstall(text):
    text = text or ""
    new = _strip_block(text)
    if new == text:
        return text
    # 只剩一个空的 mcp_servers: 时写成 {}，免得读成 null
    lines = new.splitlines(keepends=True)
    for i, l in enumerate(lines):
        if re.match(r"^mcp_servers\s*:[ \t]*(\r?\n)?$", l):
            nxt = next((x for x in lines[i + 1:] if x.strip() and not x.lstrip().startswith("#")), "")
            if not nxt[:1].isspace():
                lines[i] = re.sub(r"^(mcp_servers\s*:)[ \t]*", r"\1 {}", l)
    return "".join(lines)


def yaml_entry(text):
    m = re.search(re.escape(BEGIN) + r"(.*?)" + re.escape(END), text or "", re.S)
    if not m:
        return None
    a = re.search(r"args:\s*(\[.*\])", m.group(1))
    try:
        return {"args": json.loads(a.group(1)) if a else []}
    except ValueError:
        return {"args": []}


# ---------------- DeepSeek Harness（cordis.patch.yml：顶层是补丁列表）----------------
DSH_ID = "h3-tela-studio-mcp"


def dsh_install(text, command, args):
    text = _strip_block(text or "")
    nl = _nl(text)
    body = _content_lines(text)
    if body and not (len(body) == 1 and body[0].strip() == "[]") and not body[0].startswith("- "):
        raise ValueError("cordis.patch.yml 的写法认不准，没有修改，请手动添加")
    block = [BEGIN, "- insert:", "    - id: " + DSH_ID, '      name: "@deepseek-ai/dsh-mcp-client"', "      config:",
             "        transport: stdio", "        serverName: " + NAME, "        command: " + _q(command),
             "        args: [" + ", ".join(_q(a) for a in args) + "]", "        env: {}", "        cwd: " + _q(str(_home())),
             "        toolCallTimeoutMs: 1800000", "        failOnStartupError: false", END]
    if body and body[0].strip() == "[]":
        text = nl.join(l for l in text.splitlines() if l.strip() != "[]")
        text = text + nl if text.strip() else ""
    if text and not text.endswith(("\n", "\r")):
        text += nl
    return text + nl.join(block) + nl


def dsh_uninstall(text):
    text = text or ""
    new = _strip_block(text)
    if new == text:
        return text
    if not _content_lines(new):
        nl = _nl(text)
        new = (new.rstrip() + nl if new.strip() else "") + "[]" + nl
    return new


dsh_entry = yaml_entry


# ---------------- 对外 ----------------
def _entry(c, text):
    if text is None:
        return None
    k = c["kind"]
    if k in JSON_KINDS:
        return _json_get(text, JSON_KINDS[k][0])
    return {"toml": toml_entry, "yaml": yaml_entry, "dsh": dsh_entry}[k](text)


def _new_text(c, text, command, args):
    k = c["kind"]
    if k in JSON_KINDS:
        keys, mk = JSON_KINDS[k]
        return _json_put(text, keys, None if command is None else mk(command, args))
    if command is None:
        return {"toml": toml_uninstall, "yaml": yaml_uninstall, "dsh": dsh_uninstall}[k](text)
    return {"toml": toml_install, "yaml": yaml_install, "dsh": dsh_install}[k](text, command, args)


def status(script):
    rows = []
    for c in clients():
        detected = any(p.exists() for p in c["detect"])
        row = {"id": c["id"], "label": c["label"], "detected": detected, "restart": c["restart"], "manual": c["kind"] == "manual"}
        if c["kind"] == "manual":
            rows.append({**row, "installed": False, "how": c.get("how", "")})
            continue
        try:
            e = _entry(c, _read(c["file"]))
        except Exception:
            e = None
        a = [str(x) for x in (e or {}).get("args", [])]
        rows.append({**row, "installed": bool(e), "this": bool(e) and any(os.path.normcase(x) == os.path.normcase(str(script)) for x in a), "file": str(c["file"])})
    return rows


def install(cid, command, args):
    c = client(cid)
    if c["kind"] == "manual":
        raise ValueError(c["label"] + "没有配置文件可写：" + c.get("how", "在客户端里手动添加"))
    if not any(p.exists() for p in c["detect"]):
        raise ValueError("这台电脑上没找到 " + c["label"] + "，先装好并打开一次")
    text = _read(c["file"])
    new = _new_text(c, text, command, [str(a) for a in args])
    backup = _backup(c["file"])
    _write(c["file"], new)
    return {"ok": True, "client": c["label"], "file": str(c["file"]), "backup": backup, "restart": c["restart"]}


def uninstall(cid):
    c = client(cid)
    if c["kind"] == "manual":
        raise ValueError("在" + c["label"] + "里删掉 h3-tela-studio 这个连接")
    text = _read(c["file"])
    if text is None:
        return {"ok": True, "client": c["label"], "changed": False}
    new = _new_text(c, text, None, None)
    if new == text or (c["kind"] in JSON_KINDS and json_load(new) == json_load(text)):
        return {"ok": True, "client": c["label"], "changed": False}
    backup = _backup(c["file"])
    if not new.strip():
        c["file"].unlink()
    else:
        _write(c["file"], new)
    return {"ok": True, "client": c["label"], "file": str(c["file"]), "backup": backup, "restart": c["restart"], "changed": True}
