"""Probe only the current interpreter. Do not execute programs discovered on PATH."""
from __future__ import annotations
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from rfcommon import check_links, report


def runtime():
    actual = Path(sys.executable)
    if not actual.is_file():
        return {"state":"unavailable"}
    probe = "import sys,json;print(json.dumps([list(sys.version_info[:3]),bool(sys.flags.no_site)]))"
    try:
        p = subprocess.run([str(actual),"-IBS" if sys.flags.no_site else "-IB","-c",probe],capture_output=True,timeout=8,
                           cwd=actual.parent, encoding="utf-8", check=True)
        version, no_site=json.loads(p.stdout)
        if version!=list(sys.version_info[:3]) or no_site!=bool(sys.flags.no_site):
            return {"state":"unconfirmed"}
        return {"state":"available" if version>=[3,11] else "unsupported",
                "version":version,"path":str(actual),"no_site":no_site}
    except (OSError,subprocess.SubprocessError,ValueError):
        return {"state":"unconfirmed"}


def explicit_policy(source):
    """Accept only the skill's two simple YAML mappings. No implicit conversions."""
    sections={}
    current=None
    for line in source.removeprefix("\ufeff").split("\n"):
        if not line.strip(" \r") or re.fullmatch(r" *#.*",line):continue
        top=re.fullmatch(r"(interface|policy): *",line)
        if top:
            current=top[1]
            if current in sections:raise ValueError("配置分组重复")
            sections[current]={}
            continue
        item=re.fullmatch(r"  ([a-z_]+): +(.+?) *",line)
        if not item or not current or item[1] in sections[current]:
            raise ValueError("配置缩进、键名或重复字段不符合受支持格式")
        key,value=item.groups()
        if current=="policy":
            if key!="allow_implicit_invocation" or value!="false":
                raise ValueError("需要明确禁用隐式调用的布尔配置")
        elif key not in {"display_name","short_description","default_prompt"} or not re.fullmatch(
                r'"[^"\\\x00-\x1f]+"',value):
            raise ValueError("界面字段应为单行双引号文本")
        sections[current][key]=value
    if sections.get("policy")!={"allow_implicit_invocation":"false"} or set(sections.get("interface",{}))!={
            "display_name","short_description","default_prompt"}:
        raise ValueError("缺少完整界面或显式调用配置")
    return "explicit_only"


def doctor():
    active=runtime()
    options={cmd:shutil.which(cmd) for cmd in ("python","python3","py","Rscript")}
    package=Path(__file__).resolve().parent.parent
    count=check_links(package)
    policy=explicit_policy((package/"agents/openai.yaml").read_text(encoding="utf-8-sig"))
    return report("interpreter_and_package",[] if active["state"]=="available" else ["解释器未通过验证"],
                  version="1.2.0+validation.1",invocation=policy,active=active, path_hints_unexecuted=options, local_links=count,
                  origin="not_probed",fluent="not_probed")
