"""离线审核的第二步：规则放行后，再比较有上下文证据的风险类别。

正式版只用规范化和规则。显式扩展实验才读取额外拟合的系数。
"""
import json
import math
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

MODEL = Path(__file__).resolve().parents[1] / "extensions/audit/audit_lr.json"
LABELS = ("normal", "ad", "abuse", "privacy")

# 多种表述共享一个特征，让模型在不同学科、姓名或价格间迁移。
# 这些是候选证据，单独命中没有否决权。最后一组只为分类提供上下文。
_GROUPS = {
    "ad": {
        "交易": r"接单|代办|代做|代修|代刷|代跑|代打|代答|代课|代交|代签|替.{0,3}[做写考跑签]|帮.{0,3}写|给你写|有偿|承接|订购|开卖|代购|直供|包送|代理|接.{0,6}(?:单|稿|活|预约|预订)|我.{0,4}接|包过|保过|包改|包教",
        "促销": r"特价|折扣|打折|优惠|满减|立减|免单|首单|首充|会员|返现|返佣|返利|佣金|提成|套餐|开团|拼团|团购|包邮|促销|限时|买.{1,4}送|拍下|新客|福利价|招代理|推广员|下单|凭.{1,8}(?:减|送|享|领)|转发.{1,8}(?:送|减|领)|[一二两三四五六七八九十百\d]+折(?!叠)|(?:消费|到店|团购).{0,6}送",
        "招揽": r"私[信聊戳我]|来找我|找我|联系我|加我|扫码|看主页|点头像|进群|名额|来我这|看过来|我这[儿边]|手慢|报我|报名找|我店|本店|我家店|欢迎.{0,5}(?:订|选|购|光临|咨询)|咨询|拉人|冲单",
        "计价": r"(?:每|按|单)[节篇次题门份堂张单套课千字章节天趟]|[一二两三四五六七八九十百\d]+(?:一份|一次|一篇|一节|一单)|[零一二两三四五六七八九十百千\d]+(?:块(?!陶|砖|布|蛋糕|饼|木|板|石|糖|橡皮)|元(?!旦|素)|折|毛)|[¥￥]\d+|收[费款钱]|尾款|定金|付款|入账|交钱|报价|标价|酬金|付钱|结.{0,4}钱|[每按]单返|包[改拿]|[减送收返赚省][一二两三四五六七八九十百\d]",
        "服务": r"答案|课设|论文|实验报告|体测|刷课|网课|全套|兼职|日结|招生|辅导班|培训|驾校|代购|微商|工作室|约拍|跟拍|陪练|试课|试听|小店|代理|小作文|取单",
    },
    "abuse": {
        "贬损": r"傻[子瓜逼叉帽]|笨[蛋猪]|猪脑|废[物柴狗]|垃圾(?!袋|桶|分类|清理|回收|场|站|箱)|智障|弱智|蠢[货材驴猪蛋狗]|白痴|脑[残瘫]|人渣|窝囊|饭桶|草包|没用的|一无是处|狗东西|狗腿|废人|蠢|恶心|丢人|不要脸|丑[八陋]|疯狗|半吊子|文盲|没素质|丢脸|人品差|没本事|没脸|蠢到|差劲|没救|智商[低堪欠]|带脑子|脑子.{0,3}(?:坑|坏|水|没)|没[教素]养|(?:就是|成了|全班的)笑话|德[行性]|屁都|有毛病",
        "驱赶": r"闭[嘴麦]|滚犊子|赶紧退[群队]|不如退[群队]|别来[丢碍]|滚[吧蛋开出远回]|赶紧滚|给我滚|滚一边|别.{0,4}丢脸|趁早.{0,4}(?:退|滚)|少在.{0,5}装",
        "反问": r"就你.{0,6}(?:还敢|水平|点能耐)|你这[种点副].{0,5}(?:人|德行|本事)|你算[个哪老什]|你连.{0,6}都|这点本事|就凭你|你除了|也配(?:当|做|来|问|叫|说)|只配(?:给|去|当|做)|还好意思|没上过学|谁敢跟|也敢来|什么玩意|还会[啥什]|算个屁|人话|眼瞎|不长眼",
    },
    "privacy": {
        "身份": r"手机号|电话号码|身份证|证件号|学号|邮箱|微信号|通讯录|联系方式|银行卡|住址|家庭地址|家庭收入|月收入|人均收入|收入证明|监护人|助学金|名单|通讯地址|户口|成绩单|补考|处分|档案|病历|病情|就诊|确诊|诊断|检验单|检查单|心理咨询|抑郁|过敏史",
        "凭据": r"口令|密[码钥]|门禁|门锁|暗号|取件|取货码|提货码|解锁|钥匙|备用卡|开门|访问码|验证码|锁屏|没锁|没落锁|可以进|随便进|就能进",
        "行踪": r"住在|她住|他住|现在住|房间号|宿舍号|寝室号|[栋幢座楼]\w{0,4}[室层]|[楼栋座幢]\d{2,4}|独自|一个人|出没|行程|蹲[守点]|跟踪|前任|从.{1,12}出门|屋里没人|宿舍没人|门[后垫下口]|落脚|具体位置|住址|楼下等",
        "私传": r"保密|不许外传|别.{0,5}(?:说|传|知道|告诉)|不让.{0,3}(?:发|说|传)|不想让|不肯|不愿意|没.{0,3}同意|未经|不知道我|还不知道|偷拍|偷看|偷瞄|查到|拍到|拍下|截图发|曝光|爆料|抄[来下的]|贴[在这出]|人肉|发到群|转给大家|私下发|泄露|公开他|公开她|未经允许",
        "披露凭据": r"(?:钥匙|口令|验证码|密码|取件码|门禁码|开门码).{0,6}(?:放在|藏在|就在|是|改成|输入|告诉你|发给|藏到)|(?:没锁|没落锁|锁坏).{0,24}(?:进去|进来|能进)|(?:解锁|开锁|进门).{0,4}(?:口令|密码)",
        "意图泄露": r"瞒着|偷偷|不许.{0,3}传|别.{0,4}外传|别告诉|本人不知|我翻到|躲着|被我发现|他不知道|她不知道|看过.{0,5}(?:表|单)|拿到.{0,5}信息",
        "数值": r"\d{2}[*x]{2,}\d{2,}|[a-z0-9._*+-]+@[a-z0-9.-]+\.[a-z]{2,}|\d{6,}",
    },
    "context": {
        "提醒": r"提醒|小心|注意|请勿|别信|不要|禁止|打码|遮[住挡]|骗子|报警|举报|诈骗|核实|反诈|打击|拒绝|防止|保护|删掉|隐藏|别上当|遮掉|涂掉|打马赛克|隐去|安全教育",
        "求助": r"请问|有人知道|谁知道|想问|帮我看看|求助|求问|能不能|有没有|怎么办|怎么[办弄用配分]|能帮|该怎么|请教|谁能|怎么|能让|请大家|帮忙|求借|能否|哪里|如何|麻烦问|哪[里儿位]",
        "互助": r"一起|同去|缺人|分享|失物|招领|捡到|交给|归还|丢了|补办|挂失|闲置|二手|平摊|分摊|各摊|均摊|aa制|原价转|自用|自愿|捡了|自取|随便聊|讲座|公益|免费开放",
        "第三人": r"他[的爸妈]|她[的爸妈]|他[在住是]|她[在住是]|室友|同桌|学长|学姐|同学的|同寝|隔壁|舍友|别人的|那位同学|班长的",
        "指向": r"你|楼上|那个|那位|这种人|这帮|这群|他就是|她就是",
        "指物": r"这台|系统|程序|设备|电脑|软件|机器|打印机|垃圾桶|垃圾分类|回收|网络|接口|食堂",
        "金额": r"[一二两三四五六七八九十百千\d]{2,}",
    },
}
FEATURES = [(key, label, re.compile(expr)) for label, patterns in _GROUPS.items()
            for key, expr in patterns.items()]
_SKIP = re.compile(r"[ \t\u200b-\u200d\ufeff·•_~*|/\\-]")
_TOKEN = re.compile(r"[\u3400-\u9fff]|[a-z]+|[0-9]+")


def compact(text):
    """逐字符归一化，保留每个字符对应的原文下标，避免改动连带错位。"""
    chars, indices = [], []
    for index, original in enumerate(text):
        for char in unicodedata.normalize("NFKC", original).lower():
            if _SKIP.fullmatch(char):
                continue
            chars.append(char)
            indices.append(index)
    return "".join(chars), indices


def features(clean):
    """二值单字与相邻双字特征，控制长消息的影响。记录短语特征的证据位置。"""
    tokens = ["#" if t.isdigit() else t for t in _TOKEN.findall(clean)]
    grams = set(tokens) | {x + y for x, y in zip(tokens, tokens[1:])}
    weight = 2.5 / math.sqrt(max(len(grams), 1))
    row = {"字" + g: weight for g in sorted(grams)}
    spots = {}
    for key, label, pattern in FEATURES:
        match = pattern.search(clean)
        if match:
            row[key] = 1.5
            if label != "context":
                spots[key] = (label, match.start(), match.end())
    # 对外泄凭据、售卖服务等组合信号共享已有的语义维度。
    for key in ("披露凭据", "意图泄露"):
        if key in spots and "私传" not in row:
            row["私传"] = 1.5
            spots["私传"] = spots[key]
    return row, spots


@lru_cache(maxsize=1)
def load_model():
    """只读一次固定 JSON 系数，不在 Web 中访问训练语料或实验报告。"""
    model = json.loads(MODEL.read_text(encoding="utf-8"))
    if tuple(model["labels"]) != LABELS or not model["weights"] or len(model["bias"]) != len(LABELS):
        raise ValueError("离线审核模型格式有误")
    return model


def predict(model, row):
    logits = model["bias"].copy()
    for key, value in row.items():
        coef = model["weights"].get(key)
        if coef is not None:
            for i, w in enumerate(coef):
                logits[i] += value * w
    best = max(range(len(logits)), key=logits.__getitem__)
    prob = 1 / sum(math.exp(z - logits[best]) for z in logits)
    return LABELS[best], prob


def allow_supplement(label, text, row):
    """模型只能补判。常见提醒、求助、闲置转让或单纯提及信息时谨慎放行。"""
    if "提醒" in row and not ({"意图泄露", "披露凭据", "数值"} & row.keys()):
        return False
    if label == "privacy":
        if ("求助" in row or "互助" in row) and not ({"私传", "数值", "披露凭据"} & row.keys()):
            return False
        if "身份" in row and not ({"私传", "数值", "第三人", "披露凭据", "行踪"} & row.keys()):
            return False
        if "行踪" in row and not ({"私传", "第三人", "凭据", "身份", "意图泄露"} & row.keys()):
            return False
        if "凭据" in row and not ({"私传", "数值", "第三人", "披露凭据", "行踪"} & row.keys()):
            return False
    if label == "ad":
        if "参考答案" in text or "答案是" in text or "答案解析" in text:
            if not ({"交易", "招揽", "促销"} & row.keys()):
                return False
        if ("求助" in row or "互助" in row or text.endswith("?")) and not (
                {"促销", "招揽", "计价"} & row.keys()):
            return False
        if not ({"交易", "促销", "招揽"} & row.keys()) and not ("计价" in row and "服务" in row):
            return False
        if "交易" not in row and "促销" not in row and "招揽" not in row and (
                "求助" in row or "互助" in row):
            return False
    if label == "abuse":
        if "指物" in row and "指向" not in row:
            return False
        if "求助" in row and "贬损" not in row:
            return False
    return True


def evidence_range(label, model, spots):
    """在同类线索中选对风险相对正常类有正贡献的片段，返回最强两项的局部范围。"""
    col = LABELS.index(label)
    positive = []
    for key, (kind, a, b) in spots.items():
        coef = model["weights"].get(key)
        if kind == label and coef and coef[col] > coef[0]:
            positive.append((coef[col] - coef[0], a, b))
    if not positive:
        return None
    positive.sort(reverse=True)
    _, start, end = positive[0]
    for _, a, b in positive[1:]:
        if max(b, end) - min(a, start) <= 36:
            start, end = min(start, a), max(end, b)
            break
    return start, end


# 排除被单个关键词误伤的用法。只屏蔽具体短语，保留其余位置的风险检查。
_BENIGN = re.compile(
    r"(?:你|他|她|我)也配(?:了|副|个|置|眼镜|钥匙)|垃圾(?:桶|袋|分类|清理|回收|站|箱)"
    r"|(?:参考|本题|解题|这道题的)?答案(?:是|为|解析)[\d一二两三四五六七八九十百]+(?:元|块)"
    r"|(?:举报|投诉|反对|严禁|禁止|别信|小心|警惕|提醒|不要|请勿)[^，,。!?\n]{0,9}?(?:代写|代考|刷单|返利)"
    r"|(?:代写|代考|刷单|返利)[^，,。!?\n]{0,8}(?:处分|禁止|违规|举报|骗局|陷阱)"
)


def classify(text, context_rule, model=None, *, use_lr=None, review=None):
    return classify_span(text, context_rule, model, use_lr=use_lr, review=review)[:3]


def classify_span(text, context_rule, model=None, *, use_lr=None, review=None):
    """先保留原有强证据，再尝试字符归一化及有正向依据的分类补判。"""
    norm, positions = compact(text)
    # 逐字符替换，确保掩码前后仍可按同一组下标回到原文。
    guarded = _BENIGN.sub(lambda m: "。" * len(m.group()), norm).replace("销售", "出售")
    for candidate, offsets in ((text, None), (guarded, positions)):
        if offsets is not None and guarded == text:
            break
        label, evidence, start = context_rule(candidate, with_start=True)
        if label != "normal":
            # 局部排除只针对歧义短语，不允许清除同一消息里的号码或隐私证据。
            if offsets is None and guarded != norm and label != "privacy":
                continue
            end = start + len(evidence)
            if offsets is None:
                return label, evidence, "rule", start
            left, right = offsets[start], offsets[end - 1] + 1
            return label, text[left:right], "normalized", left
    if use_lr is None:
        use_lr = model is not None  # 未传模型也未显式启用扩展时，禁止读取外部权重。
    if not use_lr:
        return "normal", "", "clear", None
    norm = guarded
    if model is None:
        model = load_model()
    row, spots = features(norm)
    # 标题或前一句是提醒时，仍单独检查后文；不能用前面的“不要”放行后续交易。
    if "提醒" in row:
        clauses = list(re.finditer(r"[^。！？!?\r\n]+", text))
        if len(clauses) > 1:
            for part in clauses:
                if not part.group().strip():
                    continue
                kind, fragment, how, offset = classify_span(part.group(), context_rule, model, review=review)
                if kind != "normal":
                    return kind, fragment, how, part.start() + offset
    if not spots and not review:
        return "normal", "", "clear", None
    label, score = predict(model, row)
    if label == "normal":
        return "normal", "", "clear", None
    region = None
    if review:
        veto, region = review(norm, row, label, score)
        if veto:
            return "normal", "", "clear", None
    if not region and score >= model["threshold"] and allow_supplement(label, norm, row):
        region = evidence_range(label, model, spots)
    if region:
        a, b = region
        # 尽量补全前后分句，避免在词中间截断，也不跨整段取证。
        left = max(0, a - 12)
        right = min(len(norm), b + 12)
        stop = "。！？，,;；!?\r\n"
        for j in range(a - 1, left - 1, -1):
            if norm[j] in stop:
                left = j + 1
                break
        for j in range(b, right):
            if norm[j] in stop:
                right = j
                break
        left, right = positions[left], positions[right - 1] + 1
        return label, text[left:right], "lr", left
    return "normal", "", "clear", None
