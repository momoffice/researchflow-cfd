"""Probe only the current interpreter. Do not execute programs discovered on PATH."""
from __future__ import annotations
import json
import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

from rfcommon import check_links, report


def runtime():
    actual = Path(sys.executable)
    if not actual.is_file():
        return {"state":"unavailable"}
    probe = "import sys,json;print(json.dumps(list(sys.version_info[:3])))"
    try:
        p = subprocess.run([str(actual),"-IB","-c",probe],capture_output=True,timeout=8,
                           cwd=actual.parent, encoding="utf-8", check=True)
        version=json.loads(p.stdout)
        if version!=list(sys.version_info[:3]):
            return {"state":"unconfirmed"}
        return {"state":"available" if version>=[3,11] else "unsupported",
                "version":version,"path":str(actual)}
    except (OSError,subprocess.SubprocessError,ValueError):
        return {"state":"unconfirmed"}


def doctor():
    active=runtime()
    options={cmd:shutil.which(cmd) for cmd in ("python","python3","py","Rscript")}
    package=Path(__file__).resolve().parent.parent
    count=check_links(package)
    # The shipped routing file is intentionally pinned. Update the digest with reviewed policy changes.
    policy=(package/"agents/openai.yaml").read_text(encoding="utf-8-sig")
    if hashlib.sha256(policy.encode()).hexdigest()!="839d9d4559c3cefa5dd37903dd9d7efbe99164bc7e9804d3761a3b0d72e041de":
        raise ValueError("技能调用配置变化，需核查显式调用策略和版本")
    return report("interpreter_and_package",[] if active["state"]=="available" else ["解释器未通过验证"],
                  version="1.0.0",invocation="explicit_only",active=active, path_hints_unexecuted=options, local_links=count,
                  origin="not_probed",fluent="not_probed")
