"""Append the avatar (2.5) sections to the product docs, keeping the house style.

Style rules this file follows, taken from the existing documents:
  - A4 with 1in margins, H1 "WithYou NN <name>", H2 hand-numbered "N. …".
  - Body paragraphs are plain, semicolon-joined prose — no bullet lists.
  - Tables are 3 columns at 100% width with an inline tblBorders block, and only
    the header run is bold.
The full-collection document is the twelve chapters concatenated, so the same
block is inserted before the next H1 there, rather than edited twice by hand.
"""
from __future__ import annotations

import copy
import os

from docx import Document
from docx.oxml.ns import qn
from docx.shared import Pt

ROOT = r"F:\withyou"


# --------------------------------------------------------------- primitives

def style_by_id(doc, style_id):
    """Look styles up by id: `doc.styles['Heading 2']` raises KeyError here."""
    for s in doc.styles:
        if s.style_id == style_id:
            return s
    raise KeyError(style_id)


def border_source(doc):
    """Reuse an existing table's tblPr so new tables match, not merely similar."""
    for t in doc.tables:
        pr = t._tbl.tblPr
        if pr is not None and pr.find(
                "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}tblBorders"
        ) is not None:
            return pr
    return None


def build(doc, spec):
    """Create the block at the end, return its XML nodes in order."""
    nodes = []
    proto = border_source(doc)
    for item in spec:
        kind = item[0]
        if kind == "h2":
            p = doc.add_paragraph(item[1], style=style_by_id(doc, "Heading2"))
            nodes.append(p._p)
        elif kind == "p":
            p = doc.add_paragraph(item[1])
            nodes.append(p._p)
        elif kind == "table":
            rows = item[1]
            table = doc.add_table(rows=len(rows), cols=3)
            if proto is not None:
                table._tbl.replace(table._tbl.tblPr, copy.deepcopy(proto))
            for r, row in enumerate(rows):
                for c, text in enumerate(row):
                    cell = table.cell(r, c)
                    para = cell.paragraphs[0]
                    run = para.add_run(text)
                    if r == 0:
                        run.bold = True
                        run.font.size = Pt(10.5)
                    nodes.append(table._tbl)
    # A body that ends on a table is valid OOXML but Word repairs it by adding a
    # paragraph of its own; do it here so the file is stable when reopened.
    if spec and spec[-1][0] == "table":
        nodes.append(doc.add_paragraph("")._p)
    return nodes


def append_to_doc(path, spec):
    doc = Document(path)
    if marker_of(spec) in " ".join(p.text for p in doc.paragraphs):
        return 0
    nodes = build(doc, spec)
    doc.save(path)
    return len(nodes)


def marker_of(spec):
    """First few characters of the section, enough to tell "already added".

    Rerunning this script must not double the section: the docs are checked in
    and a duplicated paragraph is easy to miss in a diff of binary files.
    """
    for item in spec:
        if item[0] in ("h2", "p"):
            return item[1][:10]
    return ""


def insert_before_chapter(path, chapter_prefix, spec):
    """In the concatenated document, put the block at the end of one chapter."""
    doc = Document(path)
    if marker_of(spec) in " ".join(p.text for p in doc.paragraphs):
        return 0
    target = None
    seen = False
    for p in doc.paragraphs:
        is_h1 = p.style is not None and p.style.style_id == "Heading1"
        if is_h1:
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
        # Last chapter. Two things go wrong here without care: `add_paragraph`
        # places new nodes before the body's `sectPr`, and in this generated
        # collection that `sectPr` sits after the cover page rather than at the
        # end of the body. Left alone, the new section lands on the cover page.
        # Move the section properties to the true end and the block with it.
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


def tail_block(title, paragraphs, table=None):
    spec = [("h2", title)]
    spec += [("p", text) for text in paragraphs]
    if table:
        spec.append(("table", table))
    return spec


# ------------------------------------------------------------------ content

DOC00 = [
    ("p",
     "外观与头像（2.5）。companions.avatar 与 users.avatar 各是一个 JSON 串，默认 '{}'。"
     "伴侣的是四个 id：hair、hair_color、skin、bg，全部取自 content.AVATAR_*；"
     "非法值回落到默认而不是报错——旧客户端发来上一版的 id 不该让整页打不开。"
     "用户的另有一个 kind 字段：initials（默认，显示首字母）、drawn（同一组四个 id）、"
     "photo（照片）。"),
    ("p",
     "照片存放边界（2.5）。字节落在 backend/data/avatars/<2 位前缀>/<key>，库里只留 key 与 url，"
     "与 voice_notes 只留 audio_key 是同一条理由；GET /api/v1/avatars/{key} 不校验 token，"
     "因为 <img src> 带不了 Authorization，安全性由 24 位随机 key 承担，响应带一年期 immutable 缓存。"
     "上传先由客户端裁成 512×512 JPEG，服务端按文件魔数判定类型而不信 Content-Type，"
     "上限 2 MB（WITHYOU_AVATAR_MAX_BYTES），超限 413 IMAGE_TOO_LARGE、非图片 400 UNSUPPORTED_IMAGE；"
     "换照片或改用绘制形象时旧文件当场删除，不保留历史照片。"),
    ("p",
     "外观常量（2.5）。AVATAR_HAIR 5 种、AVATAR_HAIR_COLOR 6 种、AVATAR_SKIN 5 种、AVATAR_BG 6 种，"
     "共 900 种组合；AVATAR_DEFAULT 为 bob / espresso / warm / peach。"
     "新增一种发色是服务端一处改动：/meta 的 avatar_options 会把它带给所有客户端。"),
]


DOC01 = [
    ("p",
     "用户反馈原话是“不能自由切换头像”。在此之前，伴侣的形象是纯 CSS 画的一张固定脸，"
     "创建页只有一张预览，任何页面都改不了；用户自己的头像是名字首字母，连换的入口都没有。"
     "这不是配色问题，是“这个人是我的”这件事没有落点：Replika、Character.AI、星野都把外观当作"
     "留存工具，因为改一次外观就是一次投入，而投入过的角色更难被放弃。"),
    ("p",
     "设计取舍是“四个独立维度”而不是“若干套成品脸”。成品脸的问题是选择很少且组合固定，"
     "用户会觉得“都不是我”；四个维度各自五六个选项，组合数是 900，而实现只是四个 CSS 变量，"
     "不分性别、不分种族地覆盖到大多数人的自我投射。伴侣与用户共用同一套绘制规则，"
     "所以“她”和“你”看起来是同一个世界里的两个人。"),
    ("p",
     "T31 伴侣外观可换。任一页面都能改发型、发色、肤色、背景，改动在 400 毫秒内合并成一次 PATCH，"
     "本地先重绘再发请求，网络失败时保留画面并提示“没存上”，不回滚用户的视觉选择。"
     "T32 创建时即可选。创建页直接给出四组色板与实时预览，创建请求带 avatar 一并提交，"
     "不选则按首个性格标签确定性推导，同一性格每次得到同一张脸。"),
    ("p",
     "T33 用户自己的头像三态。默认是首字母；可以选同一套绘制形象（自己画一张脸）；"
     "也可以传一张照片。三态互斥，切换任一态都会清掉上一态的存储（照片文件当场删除）。"
     "T34 照片上传。客户端裁成正方形并缩到 512×512 再传，服务端按魔数校验类型与大小，"
     "通过后返回不可猜的 URL，页面立即显示新图，不等 /auth/me 回来。"),
    ("p",
     "T35 一致性。聊天头部、衣橱舞台、通话页剪影、首页 Hero 与空间场景读同一组 id，"
     "所以改一次发型，五处一起变；不允许出现“聊天里是长发、衣橱里是短发”。"
     "这条在浏览器与模拟器各有断言，断的是聊天头部确实是画出来的脸而不再是首字母。"),
    ("p",
     "降级矩阵如下。没有 /meta（离线首屏）时客户端用内置同一份目录，四个维度照常可选；"
     "服务端不认识某个 id 时回落默认而不拒绝整次请求；照片超过 2 MB 返回 413 并提示换一张；"
     "非图片返回 400；照片 URL 失效（文件被清理）时回落首字母。任何一种降级都不留白屏，"
     "也不假装成功。"),
    ("table", [
        ["能力", "规则", "失败时"],
        ["伴侣外观", "四个 id，900 种组合，PATCH /companions/{id} 合并更新，版本号仍走 409",
         "非法 id 回落默认；版本过期提示重取"],
        ["自己绘制", "PATCH /auth/avatar {kind:'drawn', …}", "400 并保留原头像"],
        ["照片上传", "POST /auth/avatar，原始字节，魔数校验，≤2 MB", "413 / 400，提示换一张"],
        ["照片读取", "GET /api/v1/avatars/{key}，无 token，一年缓存", "404 时回落首字母"],
    ]),
    ("p",
     "指标口径。外观页到达率、每人平均改动次数、创建页改过外观的比例、"
     "以及“改过外观的账号 7 日留存”。前三个是过程指标，第四个才是这个功能存在的理由；"
     "如果它对留存没有影响，那它只是一件装饰，不该继续加维度。"),
]


DOC02 = [
    ("p",
     "新增两个页面，都从「我的」进入，也都可以从创建页的预览直接跳过去。"
     "P17 她的样子：上方是 292px 的预览台，下方四组选项依次是发型、发色、肤色、背景，"
     "每组一行横向排列；点一下预览立刻重绘，400 毫秒后自动保存，页脚一行小字在"
     "“保存中… / 已保存 / 没存上，再试一次”之间切换。底部是 Done 与 Start over，"
     "后者把四个维度恢复到默认并在 200 毫秒后保存。"),
    ("p",
     "P18 你的头像：上方是一个 120px 的圆形容器，显示当前三态之一；下面第一张卡片是照片，"
     "包含「上传照片」与「用我的缩写」两个按钮，上传中显示“处理中…”，成功后原地换成新照片；"
     "第二块是与 P17 相同的四组选项，选中后点「就用这个样子」提交。"
     "当前是照片时，下方的绘制选项整体降到 45% 不透明度，避免让人以为这就是现在的样子。"),
    ("p",
     "创建页（P03）的预览台改为实时渲染并直接给出四组选项，选中的值随创建请求一起提交。"
     "「我的」页顶端原来的首字母圆形换成头像按钮，右下角一枚铅笔角标，点它进入 P18；"
     "设置组新增两行：「我的头像」（照片或自己画的脸）与「她的样子」（换发型和配色）。"),
    ("p",
     "状态与边界。聊天头部 38px 圆形、衣橱 292px 舞台、通话页剪影、首页 Hero 的 196px 剪影都读同一组"
     "自定义属性；长发型与丸子头在剪影层只体现为“头更宽 / 头顶多一块”，不做额外绘制，"
     "因为那个尺寸下再多细节只会变成噪点。RTL 下色板顺序由 flex 自动镜像，不需要 row-reverse。"),
    ("table", [
        ["页面 / 元素", "状态", "界面表现"],
        ["P17 她的样子", "选中 / 未选中", "选中项 2px accent 描边，其余为底色"],
        ["P17 保存", "保存中 / 已保存 / 失败", "页脚一行文字切换，不回滚画面"],
        ["P18 你的头像", "首字母 / 绘制 / 照片", "同一个圆形容器，三态互斥"],
        ["P18 上传", "处理中 / 成功 / 失败", "按钮禁用 + 状态行；失败提示换一张"],
        ["聊天头部", "始终", "画出她的脸，右下角绿色在线点不变"],
    ]),
]


DOC05 = [
    ("p",
     "外观相关的接口在 2.5 新增三个、扩展两个。三个新增：POST /api/v1/auth/avatar 接收照片原始字节"
     "（application/octet-stream），返回 {avatar:{kind:'photo',key,url},bytes}，201；"
     "PATCH /api/v1/auth/avatar 接收 {kind:'drawn'|'photo'|'initials'}，"
     "drawn 时带四个 id，photo 时可带已存在的 key 表示不重传只切换，返回 {avatar}；"
     "GET /api/v1/avatars/{key} 返回图片本身，Content-Type 取自文件魔数，Cache-Control 为 public, "
     "max-age=31536000, immutable，这是本项目第二个不走 JSON 信封的响应（第一个是 /voice/tts）。"),
    ("p",
     "两个扩展：/meta 增加 avatar_options（hair / hair_color / skin / bg 四组目录与 default），"
     "客户端据此渲染色板，新增一种发色不需要发版；PATCH /companions/{companion_id} 接受 avatar 对象，"
     "与已有字段合并而不是整体替换——只发 hair 时其余三个维度保持不变，版本号冲突仍是 409 CONFLICT。"
     "/auth/me 里 companion.avatar 与 user.avatar 都已是对象，不是 JSON 字符串。"),
    ("p",
     "错误码两个新增。IMAGE_TOO_LARGE 413：请求体超过 2 MB，客户端应先裁剪；"
     "UNSUPPORTED_IMAGE 400：魔数不是 JPEG / PNG / WebP，即使 Content-Type 声称是图片也一样拒绝，"
     "因为这个文件随后会被浏览器加载。两句话在十种语言里都有译文。"),
    ("table", [
        ["接口", "请求", "响应 / 错误"],
        ["GET /meta", "—", "data.avatar_options"],
        ["PATCH /companions/{id}", "{avatar:{hair,…}}", "companion.avatar；409 CONFLICT"],
        ["POST /auth/avatar", "图片字节", "201 {avatar,bytes}；413 / 400"],
        ["PATCH /auth/avatar", "{kind, hair… | key}", "{avatar}；400 / 404"],
        ["GET /avatars/{key}", "—", "图片；404 NOT_FOUND"],
    ]),
]


DOC06 = [
    ("p",
     "外观的测试分三层。后端 18 条（tests/test_avatar.py）：目录与默认值、创建时带外观、"
     "单字段合并不重置其余维度、非法 id 回落、版本号仍生效、上传返回 key 而不是整张图、"
     "公开 URL 不校验 token 但需要正确 key、非图片拒绝、伪造 Content-Type 无法蒙混、"
     "超限在上传前就被拒、换照片删旧文件、切到绘制形象删照片、回到首字母、未知 kind 拒绝、"
     "不存在的 key 404。"),
    ("p",
     "浏览器 E2E 新增 9 条：聊天头部画的是脸不是首字母；芯片带发色渐变；新账号是首字母；"
     "点头像进入编辑页；色板数量；选肤色与发型后保存；重载后外观仍在账号上；"
     "上传照片走文件 URL 而不是内联 base64；照片 URL 不带 token 也能取到图片。"
     "另外把 #/look 加进可点性审计，任何按钮点下去不产生变化都算失败。"),
    ("p",
     "模拟器 E2E 新增 7 条，断的是真实触摸下“点得动 + 真的变了 + 存到了账号上”，"
     "包括在设备上通过 API 回读 /auth/me 确认绘制形象与伴侣新发型已落库，"
     "以及聊天头部在设备上也是绘制头像。i18n 门禁同步到 815 个键、33 个错误码，"
     "新增的 33 个界面串在十种语言里都有译文。"),
    ("table", [
        ["层", "条目数", "覆盖"],
        ["后端 pytest", "18", "目录、合并、回落、上传、删除、错误码"],
        ["浏览器 E2E", "9 + 1 页审计", "两态绘制、上传、持久化、可点性"],
        ["设备 E2E", "7", "真实触摸、回读 API、聊天头部"],
    ]),
]


DOC11 = [
    ("p",
     "外观的上线检查项。存储：backend/data/avatars/ 必须与数据库同盘且一起备份，"
     "它是用户数据，与 audio/ 同级处理，已在 .gitignore 中排除；只备份数据库会得到一批"
     "指向不存在文件的 URL，页面会回落成首字母——不会报错，但用户会以为头像丢了。"
     "容量：单张上限 2 MB，按“每个账号一张”估算，一万用户最坏 20 GB，实际中位数在 100–200 kB。"),
    ("p",
     "配置项：WITHYOU_AVATAR_MAX_BYTES（默认 2097152）与 WITHYOU_AVATAR_DIR（默认与数据库同级的 avatars/）；"
     "演示模式（start-demo.cmd）用的是独立库，头像目录也由 WITHYOU_AUDIO_DIR 的邻居决定，"
     "访客账号被清理时其照片随之删除。"),
    ("p",
     "发布前的人工确认：真机上从相册选一张 12MP 照片，上传后头像清晰且不是侧着的（客户端按 EXIF 方向绘制）；"
     "换一张照片后旧 URL 立刻 404；把手机切到阿拉伯语，色板从右往左排布；"
     "断网时选发色，画面变化保留、页脚显示“没存上”。"),
    ("table", [
        ["检查项", "通过标准", "失败表现"],
        ["头像目录随库备份", "恢复后照片仍可显示", "全部回落首字母"],
        ["旧照片被删除", "换图后旧 URL 404", "磁盘被历史照片撑大"],
        ["EXIF 方向", "竖拍照片不躺倒", "照片横躺"],
        ["RTL 色板", "从右往左排布", "顺序错乱但不影响使用"],
    ]),
]


SECTIONS = [
    ("00_统一规则与版本基线_v2.1.docx", None, DOC00),
    ("01_需求文档_BRD与PRD_v2.1.docx", "8. 外观与头像（2.5）", DOC01),
    ("02_交互原型与页面状态_v2.1.docx", "5. 外观与个人头像（2.5）", DOC02),
    ("05_接口协议_v2.1.docx", "6. 外观 v2.5 接口", DOC05),
    ("06_测试计划与测试用例_v2.1.docx", "4. 外观 v2.5 测试用例", DOC06),
    ("11_配置排期与评审清单_v2.1.docx", "7. 外观 v2.5 上线检查项", DOC11),
]

COLLECTION = "WithYou_实施文档全集_v2.1_最终复核版.docx"

for name, title, body in SECTIONS:
    path = os.path.join(ROOT, name)
    # `body` is already a list of ("p", …) / ("table", …) items; the heading is
    # the only thing this loop adds. Doc 00 has no H2 level at all, hence None.
    spec = ([("h2", title)] if title else []) + list(body)
    n = append_to_doc(path, spec)
    print(f"{name}: +{n} elements ({title or 'no heading'})")

# The collection: same blocks, inserted at the end of the matching chapter.
CHAPTERS = {
    "00": (None, DOC00),
    "01": ("8. 外观与头像（2.5）", DOC01),
    "02": ("5. 外观与个人头像（2.5）", DOC02),
    "05": ("6. 外观 v2.5 接口", DOC05),
    "06": ("4. 外观 v2.5 测试用例", DOC06),
    "11": ("7. 外观 v2.5 上线检查项", DOC11),
}
for prefix, (title, body) in CHAPTERS.items():
    spec = ([("h2", title)] if title else []) + list(body)
    n = insert_before_chapter(os.path.join(ROOT, COLLECTION), prefix, spec)
    print(f"collection/{prefix}: +{n} elements")
