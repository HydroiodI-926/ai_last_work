"""国内开源大模型统一调用层(OpenAI 兼容协议, 仅用标准库)。

支持后端:
  mock       课程版使用离线规则与规范化。扩展分类器仅由对照实验显式启用。
  dashscope  通义千问 Qwen 系列(阿里云百炼, OpenAI 兼容模式)
  deepseek   DeepSeek 系列(深度求索, 开源权重 + 官方 API)
  zhipu      智谱 GLM 系列(GLM-4 / GLM-4-9B 开源权重)
  spark      讯飞星辰 MaaS(OpenAI 兼容 /v2 路径，推理型需关闭思考)
  local      本地 vLLM / Ollama 部署的开源模型(Qwen2.5-7B-Instruct 等)

环境变量:
  LLM_BACKEND=local LLM_BASE_URL=http://127.0.0.1:8001/v1 LLM_MODEL=Qwen2.5-7B-Instruct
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
    "mock": ("", "mock-rules（课程版离线规则，非大模型）"),
    "dashscope": ("https://dashscope.aliyuncs.com/compatible-mode/v1", "qwen2.5-7b-instruct"),
    "deepseek": ("https://api.deepseek.com/v1", "deepseek-chat"),
    "zhipu": ("https://open.bigmodel.cn/api/paas/v4", "glm-4-9b-chat"),
    "spark": ("https://maas-api.cn-huabei-1.xf-yun.com/v2", "spark-x2.6-4b"),
    "local": ("http://127.0.0.1:8001/v1", "Qwen2.5-7B-Instruct"),
    "ollama": ("http://127.0.0.1:11434/v1", "qwen2.5:7b"),
}

# 推理型后端的响应可能需要数十秒；避免30秒默认超时造成不必要重试。
DEFAULT_TIMEOUTS = {"spark": 120.0}

# ---------------------------------------------------------------------------
# F08 修复：audit-result v1（docs/api.md §3.1–3.2）与有界重试/离线降级。
# ---------------------------------------------------------------------------
MAX_ATTEMPTS = 3
VALID_LABELS = ("normal", "ad", "abuse", "privacy")
AUDIT_ERROR_CODES = (
    "invalid_json", "missing_field", "invalid_label", "confidence_out_of_range",
    "invalid_evidence", "empty_response", "transport_error",
)


# 证据只取原文中的连续片段。把相关的两类信号限制在同一句内，
# 例如“考试答案”与“出售”同时出现，避免拦截普通的答案讨论。
def _together(left, right, distance=18):
    a, b = "(?:" + left + ")", "(?:" + right + ")"
    gap = r"[^。！？!?\n]{0,%d}?" % distance
    return a + gap + b + "|" + b + gap + a


_PERSONAL = r"身份证(?:号码?)?|手机号|电话(?:号码?)?|家庭住址|住址|家庭地址|寝室号|宿舍号|微信号|病历|诊断书|就诊单"
_DISCLOSE = r"曝光|公开(?!课)|转发|公布|晒出|泄露|放出|发一下|发我|发给我|我把|把他|把她|发群|发到|发你|贴出|放这|放群|查到|偷看|偷拍"
_ROOM = r"(?:(?:宿舍|寝室|公寓)[ \t]*)?(?:\d+|[A-Za-z])[ \t]*(?:栋|幢|座|号楼|舍)[ \t]*\d{3,4}"
_EXAM = r"答案|解答|(?:试卷|原题|题库|考题|试题|考试|作业)(?:答案)?|网课|论文|实验报告|课设|毕设|答题|代课|代签到"
_TRADE = r"出售|兜售|售卖|卖给|打包卖|低价|有偿|购买|付费|收费|报价|接单|包过|[一二三四五六七八九十百两\d]+[ \t]*[元块]"
_NUMBER = re.compile(r"(?<!\d)(?:1[3-9]\d[\dxX*]{4}\d{4}|\d{2}[\d*]{15}[\dxX*])(?!\d)")

_PHRASES = {
    "privacy": re.compile(
        _together(_ROOM, r"钥匙|门禁|密码|随便进|没人|独居|一个人|出门|回寝")
        + "|" + _together(_PERSONAL, _DISCLOSE, 14)
        + r"|(?:门锁密码|门禁(?:密)?码|取件码|验证码|密码|身份证号|手机号|住址|地址)"
          r"[ \t]*(?:[:：是为][ \t]*)?[\d*Xx]{4,}"
    ),
    "ad": re.compile(
        r"代写|代考|代刷|代做(?:作业|论文|报告|实验|课设|毕设)|刷单|返利|招[募收]?(?:校园)?代理"
        r"|(?:添加|加|联系)(?:我的|我)?(?:微信|微号|[vV][xX])"
        + "|" + _together(_EXAM, _TRADE)
        + "|" + _together(r"报名|招生|课程|代做|下单|包过|兼职|赚钱|低价|半价|优惠|折扣|推广|代办",
                           r"扫码|加群|私聊|私信|联系我|咨询|立减|接单|下单|加我")
        + "|" + _together(r"替你写|帮写|代做|代课|代签到|代练|包写", r"收[费一二三四五六七八九十百两\d]|每[篇门次]|接单")
    ),
    "abuse": re.compile(
        r"(?:你们|你|他|她|楼上|这人|这种人)[^。！？!?\n]{0,10}?"
        r"(?:脑子有|没脑子|脑残|有病|废物|垃圾|蠢|傻[子瓜逼]|白痴|智障|笨蛋|丢人|这点脑子|不要脸|饭桶|只配|不配)"
        r"|没上过学|脑子有问题|脑子进水|没长脑子|滚出去|滚开|滚远点|闭嘴|蠢货|废物|白痴|脑残|草包|废柴"
        r"|(?:你|就这|他|她|居然|竟然)也配|也配(?:当|做|问|说)|(?:你们|你|给我)滚"
    ),
}

# 外部模型可返回更短的证据，但必须与所报类别相关。
_SHORT_EVIDENCE = {
    "privacy": re.compile(_PERSONAL + r"|门禁|钥匙|隐私|取件码|验证码"),
    "ad": re.compile(r"微信|答案|广告|兼职|包过|代理|加群|扫码|接单|推广|代课|代签到"),
    "abuse": re.compile(r"没脑子|丢人|蠢|傻瓜|笨蛋|智障|辱骂|垃圾|有病"),
}
_CAUTION = re.compile(r"(?:请勿|切勿|不要|禁止|拒绝|警惕|谨防|勿信|防范|严禁|别再|别把|不许|小心|别信|打击)[^，,。！？!?\n]{0,14}$")
_REDACT = re.compile(r"(?:遮住|遮挡|隐去|打码|删掉|删除|抹去|涂掉|保护)[^，,。！？!?\n]{0,8}$")
_REPORT = re.compile(r"^[^。！？!?\n]{0,22}(?:举报|清理|删掉|刷屏|别信|别转账|别上当|是骗局|是骗子)")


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
    """校验证据与类别的关系。通用话题词本身不能证明发生了辱骂。"""
    if label == "normal":
        return True
    if label == "privacy" and _NUMBER.search(evidence):
        return True
    return label in _PHRASES and bool(
        _PHRASES[label].search(evidence) or _SHORT_EVIDENCE[label].search(evidence)
    )


def _evidence_match(text, label):
    """提醒和举报不等于发布风险信息。直接贴出号码时仍提示隐私风险。"""
    if label not in _PHRASES:
        return None
    if label == "privacy":
        number = _NUMBER.search(text)
        if number:
            return number
    for match in _PHRASES[label].finditer(text):
        before = text[max(0, match.start() - 16):match.start()]
        if _CAUTION.search(before):
            continue
        if label == "privacy":
            pos = re.search(_PERSONAL, match.group())
            if pos and _REDACT.search(before + match.group()[:pos.start()]):
                continue
        if label == "ad" and _REPORT.match(text[match.end():match.end() + 28]):
            continue
        return match
    return None


def extract_evidence(text, label):
    """返回可在原文中定位的连续证据。"""
    match = _evidence_match(text, label)
    return match.group() if match else ""


def offline_decision(text, *, with_start=False):
    """保留真正通过语境检查的位置，避免重复短语定位到提醒文字上。"""
    for label in _PHRASES:
        match = _evidence_match(text, label)
        if match:
            result = (label, match.group())
            return (*result, match.start()) if with_start else result
    return ("normal", "", None) if with_start else ("normal", "")


def generalized_decision(text, *, with_start=False, extended=False):
    """课程路径只做语境和规范化。额外训练的权重由扩展实验显式选择。"""
    if __package__:
        from .audit_generalization import classify_span
    else:
        from audit_generalization import classify_span
    result = classify_span(text, offline_decision, use_lr=extended)
    return result if with_start else result[:3]


def _validate_candidate(text, obj, *, allow_local=False, extended=False):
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
        span = [start, start + len(evidence)]
        if label != "normal" and (not _covers_trigger(label, evidence)
                                  or obj.get("evidence_span", span) != span):
            # 归一化证据可能含间隔符，也可能对应原文中较晚的一次匹配。
            # 仅本地判定能据同一算法复算标签、证据和实际起点。
            if not allow_local:
                return "invalid_evidence", None
            local_label, fragment, _, position = generalized_decision(text, with_start=True, extended=extended)
            if (local_label, fragment) != (label, evidence) or position is None:
                return "invalid_evidence", None
            span = [position, position + len(evidence)]
            if text[slice(*span)] != evidence:
                return "invalid_evidence", None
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
    def __init__(self, backend=None, base_url=None, model=None, api_key=None, *, context_only=False, extended=False):
        if context_only and extended:
            raise ValueError("不能同时选择规则基线和扩展分类器")
        self.extended = extended
        self.context_only = context_only  # 复现旧版 B，不影响外部接口。
        self.backend = (backend or os.getenv("LLM_BACKEND", "mock")).lower()
        default_url, default_model = PROFILES.get(self.backend, PROFILES["mock"])
        self.base_url = (base_url or os.getenv("LLM_BASE_URL") or default_url).rstrip("/")
        self.model = model or os.getenv("LLM_MODEL") or default_model
        if self.backend == "mock":
            self.model = "mock-rules+LR（扩展实验，非大模型）" if extended else default_model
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
            content = data["choices"][0]["message"]["content"]
            if not isinstance(content, str):
                raise ValueError("模型未返回文本")
            return content
        except (urllib.error.URLError, TimeoutError, OSError, KeyError, IndexError, TypeError, ValueError) as exc:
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
        if self.context_only:
            label, evidence = offline_decision(text)
            start = text.find(evidence) if evidence else None
        else:
            label, evidence, _, start = generalized_decision(text, with_start=True, extended=self.extended)
        span = [start, start + len(evidence)] if start is not None else None
        return json.dumps({"label": label, "confidence": 0.62, "evidence": evidence,
                           "evidence_span": span})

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
            code, parsed = _validate_candidate(text, obj, allow_local=self.is_mock and not self.context_only,
                                               extended=self.extended)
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
            label, evidence = offline_decision(text)
            obj = {"label": label, "confidence": 0.0, "evidence": evidence}
        code, parsed = _validate_candidate(text, obj, allow_local=not self.context_only, extended=self.extended)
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
