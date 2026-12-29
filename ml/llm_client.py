"""国内开源大模型统一调用层(OpenAI 兼容协议, 仅用标准库)。

支持后端:
  mock       离线规则实现, 无网络也能跑通全流程(默认)
  dashscope  通义千问 Qwen 系列(阿里云百炼, OpenAI 兼容模式)
  deepseek   DeepSeek 系列(深度求索, 开源权重 + 官方 API)
  zhipu      智谱 GLM 系列(GLM-4 / GLM-4-9B 开源权重)
  spark      讯飞星辰 MaaS(OpenAI 兼容 /v2 路径，推理型需关闭思考)
  local      本地 vLLM / Ollama 部署的开源模型(Qwen2.5-7B-Instruct 等)

环境变量:
  LLM_BACKEND=local LLM_BASE_URL=http://127.0.0.1:8000/v1 LLM_MODEL=Qwen2.5-7B-Instruct
  LLM_API_KEY=sk-xxx
  讯飞星辰: LLM_BACKEND=spark LLM_API_KEY=ak-xxx LLM_THINKING=0
"""
import json
import os
import re
import urllib.error
import urllib.request

PROFILES = {
    # C04：mock 是离线规则后端，不是在线大模型。必须给出可识别的名字，
    # 否则 stats 会把「mock + PROFILES['local'] 回退」显示成 Qwen2.5-7B-Instruct，
    # 让人误以为真的调用了在线模型（交接文档 §5 C04）。
    "mock": ("", "mock-rules(离线规则, 非真实大模型)"),
    "dashscope": ("https://dashscope.aliyuncs.com/compatible-mode/v1", "qwen2.5-7b-instruct"),
    "deepseek": ("https://api.deepseek.com/v1", "deepseek-chat"),
    "zhipu": ("https://open.bigmodel.cn/api/paas/v4", "glm-4-9b-chat"),
    "spark": ("https://maas-api.cn-huabei-1.xf-yun.com/v2", "spark-x2.6-4b"),
    "local": ("http://127.0.0.1:8000/v1", "Qwen2.5-7B-Instruct"),
    "ollama": ("http://127.0.0.1:11434/v1", "qwen2.5:7b"),
    "mock": ("", "mock-rules（离线规则，非大模型）"),
}

# 推理型后端的响应可能需要数十秒；避免30秒默认超时造成不必要重试。
DEFAULT_TIMEOUTS = {"spark": 120.0}

EVIDENCE_PAT = re.compile(r"[\u4e00-\u9fa5]{2,8}(?:资料|答案|微信|论文|宿舍|身份证|手机号|住址)")

# ---------------------------------------------------------------------------
# F08 修复：audit-result v1（docs/api.md §3.1–3.2）与有界重试/离线降级。
# ---------------------------------------------------------------------------
MAX_ATTEMPTS = 3
VALID_LABELS = ("normal", "ad", "abuse", "privacy")
AUDIT_ERROR_CODES = (
    "invalid_json", "missing_field", "invalid_label", "confidence_out_of_range",
    "invalid_evidence", "empty_response", "transport_error",
)
# 与 _mock 的标签规则一致；证据必须覆盖该标签的触发词（F08）。
_TRIGGER_RE = {
    "ad": re.compile(r"微信|代写|刷单|返利|代理"),
    "abuse": re.compile(r"脑子|笑死|滚|丢人|配"),
    "privacy": re.compile(r"身份证|手机号|住址|钥匙"),
}


class LLMTransportError(Exception):
    """chat() 的网络/后端不可用错误：交给 moderate 计入 attempts 并重试/降级。"""


def _post_json(url, payload, api_key, timeout=30):
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {api_key}"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _evidence_span(text, evidence):
    """evidence 在 text 中的 0 基半开 span；空证据返回 None（契约要求）。"""
    if not evidence:
        return None
    start = text.find(evidence)
    if start < 0:
        return None
    return [start, start + len(evidence)]


def _covers_trigger(label, evidence):
    """非 normal 的证据要覆盖该标签的触发依据（触发词或 EVIDENCE_PAT 词）。"""
    if label == "normal":
        return True
    pat = _TRIGGER_RE.get(label)
    if pat is not None and pat.search(evidence):
        return True
    return bool(EVIDENCE_PAT.search(evidence))


def extract_evidence(text, label):
    """从原文中抽取出覆盖触发依据的证据片段（F08 修复）。

    返回的片段一定出现在原文中（text 的连续子串），并尽量覆盖命中词；
    不再无条件返回 text[:12]。normal 返回 ""。
    """
    if label == "normal":
        return ""
    trigger = _TRIGGER_RE.get(label)
    if trigger is not None:
        for m in EVIDENCE_PAT.finditer(text):
            if trigger.search(m.group(0)):
                return m.group(0)
        m = trigger.search(text)
        if m:
            return m.group(0)
    m = EVIDENCE_PAT.search(text)
    if m:
        return m.group(0)
    return text


def _validate_candidate(text, obj):
    """校验一条 LLM 审核 JSON 候选。

    合法返回 (None, (label, confidence, evidence, evidence_span))；
    非法返回 (error_code, None)，error_code 为 §3.2 的枚举之一。
    """
    if not isinstance(obj, dict):
        return "invalid_json", None
    for key in ("label", "confidence", "evidence"):
        if key not in obj:
            return "missing_field", None
    label = obj.get("label")
    if not isinstance(label, str) or label not in VALID_LABELS:
        return "invalid_label", None
    confidence = obj.get("confidence")
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
        return "confidence_out_of_range", None
    if not (0.0 <= float(confidence) <= 1.0):
        return "confidence_out_of_range", None
    evidence = obj.get("evidence")
    if not isinstance(evidence, str):
        return "invalid_evidence", None
    if evidence == "":
        if label != "normal":
            return "invalid_evidence", None
        span = None
    else:
        start = text.find(evidence)
        if start < 0:
            return "invalid_evidence", None
        if label != "normal" and not _covers_trigger(label, evidence):
            return "invalid_evidence", None
        span = [start, start + len(evidence)]
    if "evidence_span" in obj and obj.get("evidence_span") != span:
        return "invalid_evidence", None
    return None, (label, confidence, evidence, span)


def _parse_json_reply(raw):
    """把 chat 文本解析为 JSON；顶层为数组时原样返回 list，再由 _validate_candidate 判 invalid_json。

    先尝试整段 json.loads；失败才在文本中找最外层 JSON 片段（兼容代码块/前后缀）。
    不能先用 s.index("{")..rindex("}") 切片（顶层数组 [ {...} ] 会被切成对象 → 旧 bug）。
    """
    s = str(raw).strip()
    try:
        return json.loads(s)
    except (ValueError, json.JSONDecodeError):
        pass
    starts = [p for p in (s.find("{"), s.find("[")) if p >= 0]
    if not starts:
        raise ValueError("no JSON found")
    start = min(starts)
    end = (s.rfind("]") if s[start] == "[" else s.rfind("}")) + 1
    if end <= start:
        raise ValueError("unbalanced JSON")
    return json.loads(s[start:end])


class LLMClient:
    def __init__(self, backend=None, base_url=None, model=None, api_key=None):
        self.backend = (backend or os.getenv("LLM_BACKEND", "mock")).lower()
        default_url, default_model = PROFILES.get(self.backend, PROFILES["mock"])
        self.base_url = (base_url or os.getenv("LLM_BASE_URL") or default_url).rstrip("/")
        self.model = model or os.getenv("LLM_MODEL") or default_model
        self.api_key = api_key or os.getenv("LLM_API_KEY", "EMPTY")
        self.calls = 0
        self.thinking = (os.getenv("LLM_THINKING") or "").strip().lower()
        default_timeout = DEFAULT_TIMEOUTS.get(self.backend, 30.0)
        try:
            self.timeout = float(os.getenv("LLM_TIMEOUT", str(default_timeout)))
        except ValueError:
            self.timeout = default_timeout

    @property
    def is_mock(self):
        return self.backend == "mock"

    @property
    def is_mock(self):
        """C04：页面/接口据此标注「离线规则后端」，不冒充真实模型。"""
        return self.backend == "mock"

    # ---------- 低层 ----------
    def chat(self, messages, temperature=0.2, max_tokens=512):
        self.calls += 1
        if self.backend == "mock":
            return self._mock(messages)
        payload = {"model": self.model, "messages": messages,
                   "temperature": temperature, "max_tokens": max_tokens}
        if self.thinking in ("0", "false", "off", "no", "disabled"):
            payload["enable_thinking"] = False
        try:
            data = _post_json(f"{self.base_url}/chat/completions", payload, self.api_key,
                              timeout=self.timeout)
            return data["choices"][0]["message"]["content"]
        except (urllib.error.URLError, TimeoutError, OSError, KeyError, ValueError) as exc:
            # F08 修复：不再静默回退 _mock；让 moderate 能计次、重试并按契约降级。
            raise LLMTransportError(str(exc)) from exc

    def _mock(self, messages):
        """离线替身: 用规则模拟结构化输出, 便于无 GPU 环境跑通。"""
        system = messages[0]["content"] if messages else ""
        text = messages[-1]["content"]
        if "解释生成器" in system:
            # N04/N06-5/N06-6/D5-V1：mock 下 explain 是恒等映射，且**不应从 messages 里解析**。
            # 历史坑：`re.search(r"依据: (.+)$")` 遇换行返回空串（N06-5）；取第一个 `依据: `
            # 会被标题注入（N06-6）；改取最后一个 `依据: ` 又会截断「依据句本身含 `依据: `」
            # 的真实依据（D5-V1，fallback reason 里嵌了含 `依据: ` 的标题）。
            # 结论：explain() 直接把入参 reason 交给这里，不再猜模板。
            return text.strip()
        label = "ad" if re.search(r"微信|代写|刷单|返利|代理", text) else \
                "abuse" if re.search(r"脑子|笑死|滚|丢人|配", text) else \
                "privacy" if re.search(r"身份证|手机号|住址|钥匙", text) else "normal"
        return json.dumps({"label": label, "confidence": 0.62,
                           "evidence": extract_evidence(text, label)})

    # ---------- 业务方法 ----------
    def moderate(self, text):
        """审核单条文本，返回 audit-result v1 的 7 个必须字段（docs/api.md §3.1-3.2）。

        有界重试：单次最多 3 次 chat；全部失败 -> 确定性 mock 规则降级
        （status="degraded"、error=最后一次错误码、attempts=已尝试次数）。
        """
        messages = [
            {"role": "system", "content": "你是校园社群内容审核员, 只输出 JSON, "
                                          "字段为 label(normal/ad/abuse/privacy), "
                                          "confidence(0-1), evidence(原文片段)。"},
            {"role": "user", "content": text},
        ]
        last_error = "transport_error"
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                raw = self.chat(messages)
            except Exception:
                last_error = "transport_error"
                continue
            if raw is None or not str(raw).strip():
                last_error = "empty_response"
                continue
            try:
                obj = _parse_json_reply(raw)
            except (ValueError, json.JSONDecodeError):
                last_error = "invalid_json"
                continue
            code, parsed = _validate_candidate(text, obj)
            if code is not None:
                last_error = code
                continue
            label, confidence, evidence, span = parsed
            return {"label": label, "confidence": confidence, "evidence": evidence,
                    "evidence_span": span, "status": "ok",
                    "attempts": attempt, "error": None}
        return self._degraded(text, MAX_ATTEMPTS, last_error)

    def _degraded(self, text, attempts, error):
        """重试耗尽后的确定性离线降级结果：同 7 字段，status=degraded。"""
        messages = [
            {"role": "system", "content": "你是校园社群内容审核员, 只输出 JSON。"},
            {"role": "user", "content": text},
        ]
        try:
            obj = json.loads(self._mock(messages))
        except Exception:
            obj = {"label": "normal", "confidence": 0.0, "evidence": ""}
        code, parsed = _validate_candidate(text, obj)
        if code is not None:
            label, confidence, evidence, span = "normal", 0.0, "", None
        else:
            label, confidence, evidence, span = parsed
        return {"label": label, "confidence": confidence, "evidence": evidence,
                "evidence_span": span, "status": "degraded",
                "attempts": attempts, "error": error}

    def explain(self, user_id, item_title, reason):
        """把推荐依据改写成一句面向用户的解释。"""
        # mock 的语义就是「不做改写」：直接返回入参 reason，最诚实，也彻底消除注入面
        # （不再从 messages 里提取任何东西）。真实后端仍走 chat() 改写路径。
        if self.backend == "mock":
            return (reason or "").strip()
        raw = self.chat([
            {"role": "system", "content": "你是推荐系统解释生成器。依据已完整给出，请只做通顺改写："
                                          "保留所有书名号内容与数字，不要添加『因为…所以』等重复结构，"
                                          "不要新增依据里没有的事实，输出一句中文、不超过 60 字、以句号结尾。"},
            {"role": "user", "content": f"用户 {user_id} 被推荐《{item_title}》, 依据: {reason}"},
        ], max_tokens=64)
        return raw.strip().strip('"')
