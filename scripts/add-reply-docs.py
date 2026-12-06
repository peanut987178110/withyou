"""Append the "dialogue behaviour" section to docs 06 and 07, and the whole
collection, in the same house style as scripts/add-avatar-docs.py.

Idempotent: rerunning skips a document that already carries the section.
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
    nodes = []
    proto = border_source(doc)
    for item in spec:
        kind = item[0]
        if kind == "h2":
            nodes.append(doc.add_paragraph(item[1], style=style_by_id(doc, "Heading2"))._p)
        elif kind == "p":
            nodes.append(doc.add_paragraph(item[1])._p)
        elif kind == "table":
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
    nodes = build(doc, spec)
    doc.save(path)
    return len(nodes)


def insert_before_chapter(path, chapter_prefix, spec):
    doc = Document(path)
    if marker_of(spec) in " ".join(p.text for p in doc.paragraphs):
        return 0
    target, seen = None, False
    for p in doc.paragraphs:
        if p.style is not None and p.style.style_id == "Heading1":
            if seen:
                target = p._p
                break
            if p.text.strip().startswith(chapter_prefix):
                seen = True
    if not seen:
        raise SystemExit(f"chapter {chapter_prefix!r} not found in {path}")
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
    return len(nodes)


# ------------------------------------------------------------------ content

DOC07 = [
    ("h2", "9. 对话行为约束（2.6）"),
    ("p",
     "回答先于共情。用户问的是关于伴侣自己的事——会不会说某种语言、是谁、在做什么、"
     "今天天气如何——就直接回答，不要用一句反问把问题退回去。把问题答成问题、"
     "把陈述答成反问，是产品显得最笨的地方，也是本节唯一硬性约束："
     "一类输入只允许一种应答形状。"),
    ("p",
     "不假装感知。天气、温度、味道、疼痛这些伴侣没有的感官，回答时承认没有，"
     "再把话头交回用户的体验，而不是附和（“我也觉得好热”）。同理，不能声称"
     "做过现实世界的动作，这一条由输出侧检查拦。"),
    ("p",
     "知道自己不知道。没有意图分支接住的**问句**，必须明说答不上来，可以补一句"
     "“你为什么会想到这个”；没有分支接住的**陈述**，则给一个具体的追问。"
     "两者的区分靠句末问号、句末语气词与英文疑问词开头，不做语义猜测。"),
    ("p",
     "名字只在明确介绍时采信。只认“我叫/我的名字是/叫我/my name is/call me”这类句式，"
     "并对代词与常规短语做屏蔽——“我叫你等一下”不是自我介绍。名字会被后续对话引用，"
     "但最近几轮已经用过就不再重复，否则像表单称呼。"),
    ("p",
     "不连着重说同一句。同一意图的候选台词按内容哈希确定起点、向后取第一条最近未说过的，"
     "所以输出仍可复现、可断言，但两轮之间不会出现逐字重复。台词缺句退化为英文，"
     "不报错；识别词与台词同表，新增一种语言是一处改动。"),
    ("table", [
        ["输入形状", "应答形状", "禁止"],
        ["关于伴侣自己的问句", "直接答（语言／身份／状态／天气）", "用反问代替回答"],
        ["含感官或现实动作", "承认没有，再问用户", "附和或声称做过"],
        ["不认识的问句", "明说答不上来 + 一句追问缘由", "抛回一个反问"],
        ["不认识的陈述", "一个具体追问", "重复上一轮台词"],
        ["自我介绍 + 反问", "确认名字 + 答自己的名字", "只答其中一半"],
    ]),
]

DOC06 = [
    ("h2", "5. 对话行为 v2.6 测试用例"),
    ("p",
     "这一组断言的是**形状**而不是具体文案，因为台词会改，形状不该改。四句典型输入"
     "（会不会中文、在做什么、自我介绍并要求对方介绍、天气）必须得到四个不同的应答，"
     "且在浏览器与被测设备上都各自成立。"),
    ("p",
     "另外五条：认不出的问句出现“答不上来”那句；不认识的陈述仍追问；代词不被当作名字；"
     "十种语言各自答得上本语言的“你会说……吗”；同一意图连发四轮不出现逐字重复。"
     "种子内容（访客的两条记忆与开场）也按语言生成，十份内容互不相同，"
     "防止新用户第一眼看到中文界面里的英文记忆。"),
    ("table", [
        ["用例", "断言", "层级"],
        ["四句不重复", "四个回答互不相同", "pytest"],
        ["十种语言自答", "各国问句命中本国语言分支", "pytest"],
        ["名字识别", "代词不算名字；名字被后续引用且不每句都提", "pytest"],
        ["不重复台词", "连续四轮无逐字重复", "pytest + 浏览器"],
        ["种子本地化", "十份种子内容互不相同", "pytest"],
    ]),
]

SECTIONS = [
    ("07_Prompt工程规范_v2.1.docx", DOC07),
    ("06_测试计划与测试用例_v2.1.docx", DOC06),
]
CHAPTERS = {"07": DOC07, "06": DOC06}

for name, spec in SECTIONS:
    print(f"{name}: +{append_to_doc(os.path.join(ROOT, name), spec)} elements")
for prefix, spec in CHAPTERS.items():
    print(f"collection/{prefix}: +{insert_before_chapter(os.path.join(ROOT, COLLECTION), prefix, spec)} elements")
