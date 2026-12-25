"""Read-only v1 record shape and file-integrity check. No judgement of scientific validity."""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
from pathlib import Path, PureWindowsPath
import re
import stat
import sys
from urllib.parse import parse_qsl, unquote, unquote_plus, urlsplit

STATUSES = {"observed", "computed", "external", "inference", "pending", "unrun"}
ROLES = {"input", "method", "output"}
PURPOSES = ("research", "exercise")


class RecordError(ValueError):
    """The record or a referenced file is inconsistent."""


def require(condition, message):
    if not condition:
        raise RecordError(message)


def strict_map(pairs):
    obj = {}
    for key, value in pairs:
        require(key not in obj, "JSON 中有重复字段")
        obj[key] = value
    return obj


def strict_json(raw):
    """JSON escapes and exponents can decode to invalid Unicode or infinity."""
    obj=json.loads(raw, object_pairs_hook=strict_map)
    def validate(v):
        if isinstance(v, str):
            require(not re.search(r"[\ud800-\udfff]",v), "JSON 含孤立的 Unicode 代理码")
        elif isinstance(v, float):
            require(math.isfinite(v), "JSON 中含非有限数字")
        elif isinstance(v, list):
            for item in v:validate(item)
        elif isinstance(v, dict):
            for key,item in v.items():
                validate(key)
                validate(item)
    validate(obj)
    return obj


def fields(obj, required, optional=()):
    require(isinstance(obj, dict), "应为对象")
    # Unknown keys are untrusted text, just like the values in a malformed record.
    require(set(required) <= obj.keys() <= set(required).union(optional),
            "字段缺失或包含不支持的字段")


def text(v):
    require(isinstance(v, str) and v.strip() and "\0" not in v, "缺少有效文本")
    return v


def regular_file(root: Path, relative: str) -> Path:
    """Reject traversal and Windows drive, UNC, device, stream or reparse paths."""
    parts = text(relative).split("/")
    p = root
    for name in parts:
        require(name and name not in (".", "..") and name == name.rstrip(" .")
                and not re.search(r'[\\:<>"|?*\x00-\x1f]', name)
                and not PureWindowsPath(name).is_reserved(), "禁止的路径：" + relative)
    for name in parts:
        p /= name
        st = p.lstat()
        require(not stat.S_ISLNK(st.st_mode)
                and not getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT,
                "不接受链接或重解析点：" + relative)
    require(stat.S_ISREG(st.st_mode) and p.resolve(strict=True).is_relative_to(root),
            "文件必须位于项目内：" + relative)
    return p


CREDENTIAL_KEY = re.compile(
    r"(?:api[ _-]?key|(?:(?:access|refresh|id)[ _-]?)?token|password|secret|auth(?:orization)?|"
    r"jwt|session(?:[ _-]?id)?|cookie|private[ _-]?key|client[ _-]?secret|bearer|credentials?|"
    r"口令|密码|(?:api[ _-]?)?密钥|私钥|凭据|验证码|令牌)",re.I)
_ASSIGNMENT = re.compile(
    r"(?<![a-z0-9_-])"+CREDENTIAL_KEY.pattern+r"""["'”’]?\s*[:=：＝]\s*(?:["'“‘]\s*)?[^\s"'“”‘’,;，。；]""",re.I)
_AUTH_VALUE = re.compile(r"(?<![a-z0-9_-])(Bearer|Basic)\s+([a-z0-9._~+/=-]+)",re.I)


def credential_assignment(raw):
    """Return a location only. The caller must not print the matched text."""
    match = _ASSIGNMENT.search(raw)
    if match:
        return match.start()
    for match in _AUTH_VALUE.finditer(raw):
        scheme, value = match.groups()
        # A header with an explicit Authorization key was handled above. For
        # bare schemes distinguish short test values and encoded tokens from prose.
        value=value.rstrip(".")
        if scheme.lower()=="bearer":
            if value.lower() not in ("","of","token","credentials"):
                return match.start()
        elif value and (len(value)==1 or not value.isalpha() or not (value.islower() or value.istitle())):
            return match.start()
    return None


def check_url(value):
    require(not re.search(r"[\s\x00-\x1f\\]", text(value)), "来源地址含空格或控制符")
    try:
        u = urlsplit(value)
    except ValueError:
        raise RecordError("来源地址格式无效") from None
    require(u.scheme in {"http","https"} and u.hostname and u.username is None,
            "外部出处需提供无凭据的网页地址")
    try:
        _ = u.port
    except ValueError:
        raise RecordError("来源地址端口无效") from None
    for part in (unquote(u.path),unquote_plus(u.query),unquote_plus(u.fragment)):
        require(credential_assignment(part) is None,"来源地址不得附带凭据")
    for query in (u.query,u.fragment.partition("?")[-1]):
        for key,_value in parse_qsl(query.replace(";","&"),keep_blank_values=True):
            require(not CREDENTIAL_KEY.fullmatch(key.strip()),"来源地址不得附带凭据")


def check_source(item):
    fields(item, {"url","date","locator"})
    check_url(item["url"])
    date = text(item["date"])
    require(dt.date.fromisoformat(date).isoformat() == date, "日期格式应为 YYYY-MM-DD")
    text(item["locator"])


def check_entry(row, root, seen, cache):
    fields(row, {"id","status","claim"}, {"files","sources","limits"})
    ident = text(row["id"])
    require(ident not in seen, "重复记录：" + ident)
    seen.add(ident)
    text(row["claim"])
    status = text(row["status"])
    require(status in STATUSES, "未知证据状态")
    files, sources = row.get("files",[]), row.get("sources",[])
    require(isinstance(files, list) and isinstance(sources, list), "files/sources 应为数组")
    if "limits" in row or status in {"inference","pending","unrun"}:
        text(row.get("limits"))
    by_file = {}
    for item in files:
        fields(item, {"path","sha256","locator","role"})
        text(item["locator"])
        role = text(item["role"])
        require(role in ROLES, "未知文件角色")
        require(re.fullmatch(r"[A-Fa-f0-9]{64}", text(item["sha256"])), "需填写完整 SHA-256")
        p = regular_file(root, item["path"])
        st = p.stat()
        identity = (st.st_dev, st.st_ino) if st.st_ino else p
        if identity not in cache:
            with p.open("rb") as handle:
                cache[identity] = hashlib.file_digest(handle,"sha256").hexdigest()
        require(cache[identity] == item["sha256"].lower(), "文件摘要变化：" + item["path"])
        require(by_file.setdefault(identity,role) == role, "同一文件不能兼作多种证据")
    for source in sources:
        check_source(source)
    roles = set(by_file.values())
    if status == "observed":
        require("input" in roles, "原件观察缺少输入")
    elif status == "computed":
        require(roles == ROLES, "已计算记录需有原始输入、方法或日志及结果文件")
    elif status == "external":
        require(sources, "缺少外部来源")
    elif status == "inference":
        require(sources or "input" in roles, "解释缺少原始依据")
    elif status == "unrun":
        require("output" not in roles, "未执行却标注了输出文件")


def check(root: Path, record: str, purpose: str) -> dict:
    root = root.resolve(strict=True)
    require(root.is_dir(), "请指定项目根目录")
    path = regular_file(root, record)
    require(path.suffix.lower() == ".json" and path.stat().st_size <= 8*1024*1024,
            "请选择不超过 8 MiB 的 JSON 记录，原始数据请作为外部文件引用")
    raw = strict_json(path.read_text(encoding="utf-8-sig"))
    fields(raw, {"schema","purpose","module","records"})
    require(type(raw["schema"]) is int and raw["schema"] == 1, "不支持的记录版本")
    require(purpose in PURPOSES and raw["purpose"] == purpose, "教学与科研记录不能混用")
    require(re.fullmatch(r"0[1-9]|1[0-3]",text(raw["module"])), "不支持的模块编号")
    require(isinstance(raw["records"],list) and raw["records"], "记录列表不能为空")
    seen, cache, statuses = set(), {}, {}
    for index, row in enumerate(raw["records"],1):
        try:
            check_entry(row, root, seen, cache)
        except (ValueError, OSError) as exc:
            raise RecordError(f"第 {index} 项：{exc}") from exc
        statuses[row["status"]] = statuses.get(row["status"],0)+1
    return {"scope":"structure_and_local_hashes_only", "purpose":purpose,
            "module":raw["module"], "records":len(seen), "files":len(cache),
            "declared_status":statuses, "scientific_review":"not_performed"}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--record", required=True)
    parser.add_argument("--purpose", required=True, choices=PURPOSES)
    args=parser.parse_args()
    try:
        result=check(args.root, args.record, args.purpose)
    except (ValueError, OSError, RecursionError) as exc:
        print(json.dumps({"invalid_record":str(exc)},ensure_ascii=False),file=sys.stderr)
        return 2
    print(json.dumps(result,ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
