"""Append the capability-boundary section to docs 06 and 07 (and the collection).

Same house style and idempotency rules as the earlier doc scripts.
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
    doc.save(path) if not build(doc, spec) else doc.save(path)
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
    ("h2", "10. 能回答什么、不能回答什么（2.6）"),
    ("p",
     "必须写清能力边界，因为不通告边界的产品会被当成“笨”。当前确定性引擎覆盖四类："
     "情绪与日常（累、烦、加班、吵架、失眠、好消息），关于伴侣自己的问题"
     "（会不会说某种语言、是谁、在做什么、有没有感觉、有没有别人），"
     "关系表达（想你了、喜欢你），以及闲聊中的自我介绍与名字。这四类之外，"
     "它不生成自由文本。"),
    ("p",
     "三类不做，且必须说出来而不是绕开：事实查询（首都是哪里、今天几号、几加几）、"
     "站外动作（定闹钟、查资料、订票、翻译）、需要实时信息的建议。"
     "对这三类，回答固定为“我做不到／我答不好”，可以补一句“你为什么会想到这个”"
     "或“我陪你一起想”，但不冒充知道，也不假装已经替你办了。"),
    ("p",
     "判断顺序即优先级，写在代码里也写在文档里：先处理自我介绍（会改变后续称呼），"
     "再回答关于她自己的问题（语言、身份、状态、关系、感官），然后才是站外请求、"
     "好消息、情绪、工作、关系、睡眠、创作，最后才是“不认识的问句”和“不认识的陈述”。"
     "消息里的关键词先于语气判断——“提醒我明天开会”里有“开会”，但它是请求，"
     "所以请求分支必须排在情绪与工作分支之前。"),
    ("p",
     "降级与诚实：识别词与台词按语言各一套，缺句退化为英文而不报错；"
     "同一意图的候选台词按内容哈希取起点，避免连续两轮逐字重复；"
     "用户报过的名字会被后续引用，但最近几轮用过就不再提。"
     "以上都只保证“像一个在听的人”，不保证“什么都知道”，接入真实模型后这层会被替换，"
     "但优先级顺序与“先答后共情”的约束应保留。"),
    ("table", [
        ["输入", "属于", "期望"],
        ["你会中文吗／你是谁", "关于她自己", "直接回答，不问回去"],
        ["你会累吗／你会做梦吗", "关于她自己（感官）", "承认没有，再说记得什么"],
        ["你有男朋友吗", "关于她自己（关系）", "如实说明，与感官问题分开"],
        ["我升职了", "好消息", "祝贺，不套用“你扛了很多”"],
        ["法国的首都是哪里", "事实查询", "明说答不好，不反问"],
        ["帮我定个闹钟", "站外动作", "明说做不到，可提供陪想"],
        ["今天地铁很挤", "不认识但非问句", "给一个具体追问"],
    ]),
]

DOC06 = [
    ("h2", "6. 能力边界 v2.6 测试用例"),
    ("p",
     "这一组防的是“看起来什么都能答”的错觉。凡是引擎不具备的能力，测试断的是"
     "**它明说了做不到**，而不是断它答得对不对——因为错误答案比拒绝更糟："
     "用户会相信一个编出来的闹钟。"),
    ("p",
     "用例覆盖：三类能力各一条（事实查询、站外动作、实时信息），每条断言命中"
     "“做不到／答不好”那一组台词且不出现默认反问；关于她自己的两个易混问题"
     "（累不累与有没有伴侣）必须落到不同分支；好消息不得命中工作分支的安抚台词；"
     "关系表达不得被当作话题反映；十种语言的能力表齐全，缺键即失败。"),
    ("table", [
        ["用例", "断言", "层级"],
        ["事实查询", "命中答不好台词，且不出现默认反问", "pytest"],
        ["站外动作", "命中做不到台词（闹钟／提醒／推荐）", "pytest"],
        ["感官问题与关系问题分流", "两者台词集合不相交", "pytest"],
        ["好消息", "命中祝贺台词，不命中工作安抚", "pytest"],
        ["关系表达", "命中接受台词，不命中反思默认", "pytest"],
        ["十语言能力表", "task/affection/win/rel_probe 键齐全", "pytest"],
    ]),
]

for name, spec in (("07_Prompt工程规范_v2.1.docx", DOC07),
                   ("06_测试计划与测试用例_v2.1.docx", DOC06)):
    append_to_doc(os.path.join(ROOT, name), spec)
    print("updated", name)
for prefix, spec in (("07", DOC07), ("06", DOC06)):
    insert_before_chapter(os.path.join(ROOT, COLLECTION), prefix, spec)
    print("collection", prefix)
