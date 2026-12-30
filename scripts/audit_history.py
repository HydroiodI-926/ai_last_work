"""按版本读取历史审核代码。仅允许三份已核对的源码，不进行网络调用。"""
import hashlib
from pathlib import Path
import subprocess
import types

ROOT = Path(__file__).resolve().parents[1]
VERSIONS = {
    "original": ("33cd7edff40cfb61d66ecbe10ae818b473696653",
                 "1d9167ee85d7105a46c5db44e4e0d8178270fe838c50943cbb5340b90c8572a7"),
    "evidence": ("c08a9c5332cab2c41b440ebd223a1ee09ac6bba4",
                 "7f4b68bd6ca220d7e6cfbf01d56020f9d7c501f71189eca2e302ae2565f65cab"),
    "spark": ("96c491a52371a14aa9c943b8f2b7cecf75bcc7aa",
              "e869a0eb74b09838b3bab92397e1ccdc5490576bd199782318e26b27d6b82045"),
}


def load_client(version, path=None):
    revision, expected = VERSIONS[version]
    source = revision + ":ml/llm_client.py"
    if path:
        source = str(path)
        code = Path(path).read_bytes().replace(b"\r\n", b"\n")
    else:
        try:
            code = subprocess.check_output(["git", "-C", str(ROOT), "show", source],
                                           stderr=subprocess.PIPE)
        except (OSError, subprocess.CalledProcessError) as exc:
            raise RuntimeError("未找到 " + source + "，请在含完整 Git 历史的项目副本中复跑") from exc
    if hashlib.sha256(code).hexdigest() != expected:
        raise ValueError("历史审核源码与固定版本不符 " + source)
    module = types.ModuleType("audit_" + version)
    exec(compile(code, source, "exec"), module.__dict__)

    def offline_only(*args, **kwargs):
        raise RuntimeError("历史回放禁用外部调用")

    module._post_json = offline_only
    return module, source, expected
