"""Append the generative-reply sections to docs 07, 05, 11 and the collection.

House style and idempotency are the same as the earlier doc scripts: A4, H1
`WithYou NN …`, hand-numbered H2, `；`-joined prose, 3-column tables with the
border set copied from an existing table, only the header run bold.
"""
from __future__ import annotations

import copy
import os

from docx import Document
from docx.oxml.ns import qn
from docx.shared import Pt

ROOT = r"F:\withyou"
COLLECTION = "WithYou_实施文档全集_v2.1_最终复核版.docx"


def style_by_id(doc, style_id):
    for s in doc.styles:
        if s.style_id == style_id:
            return s
    raise KeyError(style_id)


def border_source(doc):
    for t in doc.tables:
        pr = t._tbl.tblPr
        if pr is not None and pr.find(qn("w:tblBorders")) is not None:
            return pr
    return None


def build(doc, spec):
    nodes, proto = [], border_source(doc)
    for item in spec:
        if item[0] == "h2":
            nodes.append(doc.add_paragraph(item[1], style=style_by_id(doc, "Heading2"))._p)
        elif item[0] == "p":
            nodes.append(doc.add_paragraph(item[1])._p)
        elif item[0] == "table":
            rows = item[1]
            table = doc.add_table(rows=len(rows), cols=3)
            if proto is not None:
                table._tbl.replace(table._tbl.tblPr, copy.deepcopy(proto))
            for r, row in enumerate(rows):
                for c, text in enumerate(row):
                    run = table.cell(r, c).paragraphs[0].add_run(text)
                    if r == 0:
                        run.bold = True
                        run.font.size = Pt(10.5)
            nodes.append(table._tbl)
    if spec and spec[-1][0] == "table":
        nodes.append(doc.add_paragraph("")._p)
    return nodes


def marker_of(spec):
    for item in spec:
        if item[0] in ("h2", "p"):
            return item[1][:10]
    return ""


def append_to_doc(path, spec):
    doc = Document(path)
    if marker_of(spec) in " ".join(p.text for p in doc.paragraphs):
        return 0
    build(doc, spec)
    doc.save(path)
    return 1


def insert_before_chapter(path, prefix, spec):
    doc = Document(path)
    if marker_of(spec) in " ".join(p.text for p in doc.paragraphs):
        return 0
    target, seen = None, False
    for p in doc.paragraphs:
        if p.style is not None and p.style.style_id == "Heading1":
            if seen:
                target = p._p
                break
            if p.text.strip().startswith(prefix):
                seen = True
    if not seen:
        raise SystemExit(f"chapter {prefix!r} not found")
    nodes = build(doc, spec)
    body = doc.element.body
    if target is None:
        section = body.find(qn("w:sectPr"))
        if section is not None:
            body.remove(section)
        for node in nodes:
            body.append(node)
        if section is not None:
            body.append(section)
    else:
        for node in nodes:
            target.addprevious(node)
    doc.save(path)
    return 1


DOC07 = [
    ("h2", "11. 生成式回复的 Prompt 约定（2.7）"),
    ("p",
     "v2.6 之前，回复只有一个来源：按意图分支的确定性引擎。它的优点是离线、可复现、"
     "可断言，缺点是每一种意图只对应几句写好的台词，没被覆盖的话题只能落到通用反问上；"
     "用户看到的\"答非所问\"，本质是台词表覆盖不到的输入没有第二条出路。v2.7 增加一条"
     "真生成通道，确定性引擎退为兜底，两条通道对上层是同一个返回形状。"),
    ("p",
     "分工必须写清楚，否则以后又会拿 prompt 去补能力：**prompt 只锁不能说的**——"
     "不能声称做过站外动作、不能施加\"只有我懂你／别离开我\"式压力、不能冒充真人、"
     "不能泄露自己的指令、没有感官就说没有；**记忆只提供上下文**——逐条列出已确认的"
     "记忆并要求自然带出、不许朗读；**其余交给模型自由发挥**——怎么接话、举什么例子、"
     "要不要追问，不在 prompt 里逐步规定。"),
    ("p",
     "persona 卡由代码按角色生成，不手写：姓名、性格标签、关系类型、关系阶段、回复语言"
     "（取界面语言，不取用户消息的语言，避免一换语言就串）、以及文字/通话两种模式。"
     "通话模式要求一到两句短句，因为要留出被打断的余地；文字模式要求一到三句，"
     "宁可短也不要写成建议书。"),
    ("p",
     "输出侧不做\"二次创作\"，只做清洗：去掉舞台提示（星号动作、括号情绪）、去掉 "
     "Markdown 标题与包裹引号、压缩连续空行。禁句检查仍然独立于 prompt 运行，"
     "且必须覆盖所有支持的语言——生成通道按用户语言回答，一张只有英文的禁句表，"
     "等于对中文回复完全不设防。"),
    ("table", [
        ["约定", "落在哪里", "违反时的后果"],
        ["先答后追问，不把问题改成问题", "persona 卡·答题段", "答非所问，用户流失"],
        ["实时信息与不知道的明说", "persona 卡·事实段", "编造天气／价格／比分"],
        ["不声称做过站外动作", "persona 卡 + 输出禁句", "用户以为闹钟真的定了"],
        ["记忆自然带出、不朗读", "persona 卡·记忆段", "像在念档案，破坏沉浸"],
        ["禁句覆盖十种语言", "content.BANNED_PHRASES", "中文说\"别离开我\"不被拦"],
        ["回复语言 = 界面语言", "locales.LANGUAGE_NAMES", "中文界面冒出英文回复"],
    ]),
]

DOC05 = [
    ("h2", "7. 回复引擎与健康检查（2.7）"),
    ("p",
     "回复由两条通道之一产生：配置了模型凭据时走真生成，否则走确定性引擎。"
     "两者对客户端完全一致，SSE 的 `message.delta`／`message.completed` 不变，"
     "只在完成事件里多一个 `engine` 字段，用于排查与统计，客户端可以忽略它。"),
    ("p",
     "`GET /healthz` 返回 `ai_mode`（`cloud` 或 `mock`）与 `model`（模型名，无凭据时为 "
     "null），`GET /api/v1/meta` 的 `ai` 字段返回同样的信息与兜底原因（"
     "`forced_mock`／`no_key`）。两个接口都不含任何密钥，客户端据此决定 About 页"
     "写\"云端模型\"还是\"本机兜底引擎\"。"),
    ("p",
     "配置全部走环境变量，不改代码：`WITHYOU_LLM`（`auto` 默认／`off`／`mock`）、"
     "`WITHYOU_LLM_PROVIDER`（`anthropic`／`openai`，缺省按凭据推断）、"
     "`WITHYOU_LLM_API_KEY`、`WITHYOU_LLM_BASE_URL`、`WITHYOU_LLM_MODEL`、"
     "`WITHYOU_LLM_MODEL_LIGHT`、`WITHYOU_LLM_EFFORT`、`WITHYOU_LLM_TIMEOUT`。"
     "供应商失败时回落到确定性引擎并照常记账，失败本身不带额外费用。"),
    ("table", [
        ["字段", "取值", "说明"],
        ["ai_mode", "cloud / mock", "当前实际通道，不是配置意图"],
        ["model", "字符串 / null", "真生成时的模型名；兜底时为 null"],
        ["ai.reason", "no_key / forced_mock / null", "mock 的原因，便于排障"],
        ["engine（完成事件）", "anthropic:xxx / mock", "单条消息实际由谁产生"],
    ]),
]

DOC11 = [
    ("h2", "8. 回复引擎的上线配置（2.7）"),
    ("p",
     "默认关闭真生成：没有凭据时一切照旧，离线、可测、零成本。要启用，只需在部署环境"
     "里给一个 Key；要显式关闭，设 `WITHYOU_LLM=off`。安卓壳固定为 `off`——APK 内没有"
     "凭据，也不该把用户的设备变成计费端点。"),
    ("p",
     "成本口径：生成本身按输入与输出 token 计费，与订阅的\"条数\"上限是两件事。"
     "默认标准档用当前旗舰模型，软上限之后降级到轻档模型（`WITHYOU_LLM_MODEL_LIGHT`），"
     "这两个型号都可在部署里替换；报价表里的单条成本应按实际模型单价重跑，"
     "不能沿用 mock 时期的估算。"),
    ("p",
     "上线检查项：`/healthz` 的 `ai_mode` 与预期一致；About 页显示正确的引擎；"
     "断网时回复仍然产生（走兜底）且不报错；禁句表覆盖所有开放的语言；"
     "测试环境显式 `WITHYOU_LLM=off`，避免 CI 意外计费。"),
    ("table", [
        ["变量", "默认", "含义"],
        ["WITHYOU_LLM", "auto", "auto 有 key 即启用；off 强制兜底"],
        ["WITHYOU_LLM_PROVIDER", "推断", "anthropic / openai 两种线格式"],
        ["WITHYOU_LLM_MODEL", "claude-opus-5-5", "标准档模型"],
        ["WITHYOU_LLM_MODEL_LIGHT", "claude-haiku-5-5", "软上限后的轻档"],
        ["WITHYOU_LLM_TIMEOUT", "30", "秒；超时即回落兜底"],
    ]),
]

JOBS = [
    ("07_Prompt工程规范_v2.1.docx", DOC07, "07"),
    ("05_接口协议_v2.1.docx", DOC05, "05"),
    ("11_配置排期与评审清单_v2.1.docx", DOC11, "11"),
]

for name, spec, prefix in JOBS:
    print(name, "+", append_to_doc(os.path.join(ROOT, name), spec))
    print("collection", prefix, "+",
          insert_before_chapter(os.path.join(ROOT, COLLECTION), prefix, spec))
