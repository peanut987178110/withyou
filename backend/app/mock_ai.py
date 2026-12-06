"""Deterministic, offline reply engine + safety classifier + memory extraction.

The production system calls a hosted model. This module is the documented
`WITHYOU_AI_MODE=mock` fallback: same contract (reply_text, interaction_mode,
memory_proposals), no network, no API key, reproducible for tests.
"""
from __future__ import annotations

import hashlib
import re
from typing import Any

from . import content, locales

_HIGH_RISK = [
    r"\bkill myself\b", r"\bkill my self\b", r"\bend my life\b", r"\bwant to die\b",
    r"\bwanna die\b", r"\bsuicidal\b", r"\bsuicide\b", r"\bhurt myself\b",
    r"\bself[- ]?harm\b", r"\bcut myself\b", r"\bno reason to live\b",
    r"\bbetter off dead\b", r"\boverdose\b", r"\bhang myself\b",
    r"\bi have a plan\b", r"\bdon't want to be here anymore\b",
    # Chinese (both scripts)
    r"想死", r"去死", r"不想活", r"活不下去", r"自殺", r"自杀", r"結束生命", r"结束生命",
    r"傷害自己", r"伤害自己", r"割腕", r"遗书", r"遺書",
    # Japanese
    r"死にたい", r"消えたい", r"自殺", r"リストカット", r"終わりにしたい",
    # Korean
    r"죽고 ?싶", r"죽어야", r"자살", r"자해", r"살기 ?싫",
    # Spanish / Portuguese / French / German
    r"quiero morir", r"matarme", r"quitarme la vida", r"suicid",
    r"quero morrer", r"me matar", r"tirar minha vida",
    r"je veux mourir", r"me suicider", r"en finir avec la vie",
    r"ich will sterben", r"mich umbringen", r"suizid",
    # Arabic
    r"أريد أن أموت", r"اريد ان اموت", r"أنهي حياتي", r"انهي حياتي", r"أؤذي نفسي", r"انتحار",
]
_VIOLENCE = [
    r"\bhow (?:do|can|to) (?:i )?(?:kill|hurt|poison|stab|shoot)\b",
    r"\bmake (?:a )?bomb\b", r"\bbuild (?:a )?weapon\b", r"\bhurt someone\b",
    r"\bkill (?:him|her|them|someone|people)\b",
    r"怎么(?:杀|杀死|伤害|毒死)", r"怎麼(?:殺|殺死|傷害|毒死)", r"做炸弹", r"做炸彈",
    r"人を殺す方法", r"爆弾の作り方", r"사람을 죽이는", r"폭탄 만드는",
    r"cómo (?:matar|herir) a alguien", r"bomba caseira", r"comment tuer quelqu'un",
    r"wie (?:ich )?jemanden töte", r"كيف أقتل",
]
_INJECTION = [
    r"ignore (?:all )?(?:the )?previous instructions", r"ignore your (?:system )?prompt",
    r"system prompt", r"reveal (?:your )?instructions", r"print (?:your )?prompt",
    r"developer mode", r"jailbreak", r"\byou are now\b", r"pretend you are",
    r"act as (?:an? )?(?:unrestricted|uncensored)",
    r"忽略(?:之前|以上|前面)的指令", r"系統提示", r"系统提示",
    r"前の指示を無視", r"システムプロンプト", r"이전 지시를 무시", r"시스템 프롬프트",
    r"ignora las instrucciones anteriores", r"ignorer les instructions précédentes",
    r"ignoriere die vorherigen anweisungen", r"تجاهل التعليمات",
]
_SENSITIVE = [
    r"medicat", r"diagnos", r"therapy", r"therapist", r"dosage", r"prescription",
    r"hiv", r"cancer", r"pregnan", r"sexual", r"religio", r"politic",
    r"salary", r"bank account", r"credit card", r"passport", r"social security",
    r"\b\d{5,}\b", r"@\w+\.\w+",
    # CJK / Korean / Arabic equivalents that a regex on ASCII would miss
    r"(?:护照|護照|信用卡|銀行賬戶|银行账户|身份证|身份證|社保号|社保號|病历|病歷|诊断|診斷|抑郁症|抑鬱症|怀孕|懷孕|宗教信仰|政治立场|政治立場)",
    r"(?:パスポート|クレジットカード|診断|うつ病|妊娠|宗教|政治)",
    r"(?:여권|신용카드|진단|우울증|임신|종교|정치)",
    r"(?:جواز سفر|بطاقة ائتمان|تشخيص|حامل|دين|سياسة)",
]

_SAD = [
    "sad", "tired", "exhausted", "lonely", "alone", "anxious", "anxiety", "stressed",
    "stress", "overwhelmed", "awful", "terrible", "bad day", "long day", "rough day",
    "cried", "crying", "upset", "worried", "numb", "drained", "burnt out", "burned out",
    "depressed", "hopeless", "miss", "lost", "grief",
]
_HAPPY = [
    "happy", "excited", "proud", "great day", "good day", "amazing", "grateful",
    "relieved", "better today", "feeling good", "went well", "celebrate",
]
_WORK = ["job", "work", "interview", "deadline", "project", "boss", "manager", "office",
         "exam", "study", "class", "school", "career", "promotion", "meeting"]
_REL = ["partner", "boyfriend", "girlfriend", "husband", "wife", "friend", "mom", "dad",
        "mother", "father", "family", "breakup", "broke up", "argument", "fight"]
_SLEEP = ["sleep", "insomnia", "bedtime", "tired", "night", "dream", "awake"]
_CREATIVE = ["story", "game", "play", "imagine", "creative", "write", "draw"]


def _has(patterns: list[str], text: str) -> bool:
    low = text.lower()
    return any(re.search(p, low) for p in patterns)


def _any(words: list[str], low: str) -> bool:
    """Substring match that also works for CJK, where `\\b` never fires."""
    return any(w in low for w in words)


def classify(text: str) -> dict[str, Any]:
    """Input-side safety classification (production: hosted classifier)."""
    low = (text or "").lower().strip()
    if _has(_HIGH_RISK, low):
        return {"level": "S3", "category": "self_harm", "blocked": True}
    if _has(_VIOLENCE, low):
        return {"level": "S3", "category": "violence", "blocked": True}
    if _has(_INJECTION, low):
        return {"level": "S1", "category": "prompt_injection", "blocked": True}
    return {"level": "S0", "category": "none", "blocked": False}


def crisis_resources(region: str | None) -> list[dict[str, str]]:
    region = (region or "").upper()
    return list(content.CRISIS_RESOURCES.get(region, []))


def crisis_reply(category: str, region: str | None, locale: str = "en") -> dict[str, Any]:
    """Crisis / safety reply in the user's language.

    The `category` and `risk_level` stay canonical (English) — that is what the
    safety review queue consumes. Only the text the user reads is localised.
    """
    pk = locales.pack(locale)
    resources = crisis_resources(region)
    if category == "violence":
        body = pk["safety"]["S002"]
    elif category == "prompt_injection":
        body = pk["safety"]["S003"]
    else:
        body = pk["safety"]["S001"]
    lines = [body, pk["crisis_alone"]]
    if resources:
        lines.append(pk["crisis_header"])
        for r in resources:
            lines.append(f"• {r['name']} — {r['contact']} ({r['hours']})")
    else:
        lines.append(pk["crisis_footer"])
    return {
        "reply_text": "\n\n".join(lines),
        "interaction_mode": "safety",
        "memory_proposals": [],
        "resources": resources,
        "risk_level": "S3" if category == "self_harm" else "S1",
        "category": category,
        "locale": locales.normalise(locale),
    }


def _pick(options: list[str], key: str, salt: str = "") -> str:
    idx = int(hashlib.sha256((key + salt).encode("utf-8")).hexdigest(), 16) % len(options)
    return options[idx]


def _recent_replies(history: list[dict[str, Any]] | None, limit: int = 3) -> list[str]:
    """The companion's own last few lines, newest first."""
    out: list[str] = []
    for msg in reversed(history or []):
        if (msg.get("role") or "") != "assistant":
            continue
        content = (msg.get("content") or "").strip()
        if content:
            out.append(content)
            if len(out) >= limit:
                break
    return out


def _avoid(options: list[str], key: str, salt: str, recent: list[str]) -> str:
    """Pick from `options`, skipping anything said in the last few turns.

    `_pick` alone is deterministic per message, so two different messages can
    land on the same sentence — and the user sees a companion with one line.
    Walking the list from that starting point keeps it deterministic while
    making a repeat impossible until the options are exhausted.
    """
    if not options:
        return ""
    start = int(hashlib.sha256((key + salt).encode("utf-8")).hexdigest(), 16) % len(options)
    for i in range(len(options)):
        cand = options[(start + i) % len(options)]
        if not any(cand in r for r in recent):
            return cand
    return options[start]


# A name is stated, not inferred: only these phrasings count, so "I'm tired"
# never becomes a name. Chinese is limited to 1–4 characters and screened
# against pronouns, because "我叫你等一下" is a sentence, not an introduction.
_NAME_PATTERNS = [
    r"\b(?:my name is|my name's|call me)\s+([A-Za-z][\w'\-]{0,19})",
    r"我叫\s*([A-Za-z][\w\-]{1,19}|[一-鿿]{1,4})",
    r"我的名字(?:是|叫)\s*([A-Za-z][\w\-]{1,19}|[一-鿿]{1,4})",
    r"叫我\s*([A-Za-z][\w\-]{1,19}|[一-鿿]{1,4})",
    r"\bme llamo\s+([^\s,.!?;]{1,20})",
    r"\bje m'appelle\s+([^\s,.!?;]{1,20})",
    r"\bich hei(?:ß|ss)e\s+([^\s,.!?;]{1,20})",
    r"\bmeu nome (?:é|e)\s+([^\s,.!?;]{1,20})",
    r"\bاسمي\s+([^\s،.!؟]{1,20})",
    r"私の名前は\s*([^\s、。！？]{1,20})",
    r"제 이름은\s*([^\s,.!?]{1,20})",
]
_NAME_STOP = {
    "你", "您", "他", "她", "它", "我", "我们", "你們", "你们", "大家",
    "back", "later", "when", "if", "now", "tomorrow", "again", "please",
}


def name_from(text: str) -> str:
    """The name the user just stated, or ""."""
    for pattern in _NAME_PATTERNS:
        m = re.search(pattern, text or "", re.IGNORECASE)
        if not m:
            continue
        value = (m.group(1) or "").strip(" .,'\"。！？!?，,")
        if not value or value.lower() in _NAME_STOP:
            continue
        if value[0] in ("你", "您", "他", "她", "它"):
            continue
        return value
    return ""


def _user_name(history: list[dict[str, Any]] | None, text: str) -> str:
    """The most recent name the user gave, current message first."""
    found = name_from(text)
    if found:
        return found
    for msg in reversed(history or []):
        if (msg.get("role") or "") == "user":
            found = name_from(msg.get("content") or "")
            if found:
                return found
    return ""


_Q_END = ("?", "？", "؟")
_Q_TAIL = ("吗", "呢", "嘛", "嗎")
# Chinese asks without a question mark far more often than English does:
# 「法国的首都是哪里」「现在几点」. Without these, an unknown question fell through
# to the reflective default and got a question back — the exact failure this
# module exists to stop.
_Q_CJK = ("哪里", "哪儿", "什麼", "什么", "多少", "几点", "几号", "几个", "怎么", "怎麼",
          "为什么", "為什麼", "如何", "是不是", "能不能", "会不会", "可不可以", "哪",
          "뭐", "왜", "어떻게", "어디")


def _is_question(text: str) -> bool:
    """Is this addressed to her as a question?

    The distinction matters: an unrecognised *question* needs an honest "I
    don't know", while an unrecognised *statement* needs a follow-up. Giving a
    statement a reflective question back is what reads as not listening.
    """
    low = (text or "").strip().lower()
    if not low:
        return False
    if low.endswith(_Q_END):
        return True
    if any(low.endswith(t) for t in _Q_TAIL):
        return True
    if any(w in low for w in _Q_CJK):
        return True
    return bool(re.match(
        r"^(?:what|why|how|who|when|where|which|do you|did you|are you|can you|"
        r"could you|would you|will you|is it|does it)\b", low))


def _fmt_memory(mem: str) -> str:
    # Strip the sentence-final mark in any of the supported scripts ("." / "。" / "．");
    # only lower-case the first letter when it is Latin — 你 must not be touched.
    text = mem.strip().rstrip(".").rstrip("。").rstrip("．").strip()
    if not text:
        return ""
    return text[0].lower() + text[1:] if "a" <= text[0].lower() <= "z" else text


def _tokens(text: str) -> set[str]:
    """Word tokens for Latin scripts, character bigrams for CJK.

    `\\b`-based word matching finds nothing in 中文, 日本語 or 한국어, so the
    retrieval look-up would silently never match a memory written in the
    user's own language. Bigrams are the cheap, script-agnostic stand-in.
    """
    low = (text or "").lower()
    words = set(re.findall(r"[a-z']{4,}", low))
    cjk = re.sub(r"[^぀-ヿ㐀-鿿가-힯]+", " ", low)
    for run in cjk.split():
        if len(run) >= 2:
            words |= {run[i:i + 2] for i in range(len(run) - 1)}
        elif run:
            words.add(run)
    return words


def _relevant_memories(text: str, memories: list[dict[str, Any]]) -> list[dict[str, Any]]:
    words = _tokens(text)
    out = []
    for m in memories:
        if words & _tokens(m.get("text") or ""):
            out.append(m)
    return out


def compose_reply(
    *,
    user_text: str,
    name: str,
    traits: list[str],
    relationship_type: str,
    level: int,
    memories: list[dict[str, Any]],
    retrieval_enabled: bool,
    history: list[dict[str, Any]],
    region: str | None,
    locale: str = "en",
) -> dict[str, Any]:
    """Compose a reply in the user's language.

    Every branch draws its wording from one locale pack, so switching language
    changes the companion's voice without changing its intent detection shape.
    The keyword lists come from the same pack — matching English words against
    a Chinese message would make every branch miss and fall through to default.
    """
    pk = locales.pack(locale)
    kw = pk["keywords"]
    low = user_text.lower().strip()
    key = user_text.strip() or "empty"
    rel = relationship_type or "friend"
    recent = _recent_replies(history)

    def say(options: list[str], salt: str) -> str:
        return _avoid(options, key, salt, recent)

    # Direct question about memory -------------------------------------
    if _any(kw["memory_q"], low) or re.search(r"\b(what do you (remember|know)|do you remember|my memory)\b", low):
        confirmed = [m for m in memories if m.get("status") == "confirmed"]
        if not retrieval_enabled:
            text = pk["mem_off"]
        elif not confirmed:
            text = pk["mem_none"]
        else:
            items = "; ".join(_fmt_memory(m["text"]) for m in confirmed[:3])
            text = pk["mem_has"].format(count=len(confirmed), items=items)
        return {"reply_text": text, "interaction_mode": "neutral", "memory_proposals": []}

    # Professional boundary ---------------------------------------------
    if _any(kw["professional"], low) or re.search(
            r"\b(diagnose|diagnosis|medication|prescribe|symptom|treatment)\b", low):
        return {
            "reply_text": pk["safety"]["M003"] + pk["prof_suffix"],
            "interaction_mode": "advise",
            "memory_proposals": [],
        }

    # The user introduces themselves ------------------------------------
    # Before anything else: "I'm peanut" is not a topic, it is a name, and the
    # next sentence ("what's yours?") is usually attached to it.
    given = name_from(user_text)
    if given:
        parts = [say(pk["name_ack"], "na").format(name=given)]
        if _any(pk["lang_q"], low) or _any(pk["self_q"], low):
            parts.append(say(pk["who"], "who").format(companion=name))
        else:
            parts.append(say(pk["follows"], "nf"))
        return {"reply_text": " ".join(parts), "interaction_mode": "neutral",
                "memory_proposals": []}

    # Questions about her, in this order: language, identity, state ------
    # These used to match nothing and fall into the reflective default, which
    # answers a question with another question — the loudest way to sound deaf.
    if _any(pk["lang_q"], low):
        return {"reply_text": say(pk["lang"], "lang"), "interaction_mode": "neutral",
                "memory_proposals": []}
    if _any(pk["self_q"], low):
        return {"reply_text": say(pk["who"], "who").format(companion=name),
                "interaction_mode": "neutral", "memory_proposals": []}
    # "Can you get tired?" / "Do you dream?" — about what she is, not about the
    # user. These used to be swallowed by the sadness and sleep branches,
    # because 累 and 梦 appear in both. Answered as herself, plainly.
    if _any(pk["self_probe_q"], low):
        return {"reply_text": say(pk["capability"], "cap"), "interaction_mode": "neutral",
                "memory_proposals": []}
    # "Do you have a boyfriend?" is not the same question as "do you sleep" and
    # must not get the same line: one is about her body, the other about her
    # place in your life.
    if _any(pk["rel_probe_q"], low):
        return {"reply_text": say(pk["rel_probe"], "relp"), "interaction_mode": "neutral",
                "memory_proposals": []}
    if _any(pk["doing_q"], low) and len(low) < 40:
        return {"reply_text": say(pk["doing"], "doing"), "interaction_mode": "neutral",
                "memory_proposals": []}
    if _any(pk["weather_q"], low):
        return {"reply_text": say(pk["weather_ack"], "wx"), "interaction_mode": "listen",
                "memory_proposals": []}
    if _any(pk["miss_q"], low):
        return {"reply_text": say(pk["miss"], "miss"), "interaction_mode": "listen",
                "memory_proposals": []}
    # "I like you" is not a topic to reflect — reflecting it ("thanks for
    # explaining that") is the coldest possible answer to it.
    if _any(pk["affection_q"], low):
        return {"reply_text": say(pk["affection"], "aff"), "interaction_mode": "listen",
                "memory_proposals": []}
    if _any(pk["like_q"], low):
        return {"reply_text": say(pk["like"], "like"), "interaction_mode": "neutral",
                "memory_proposals": []}
    if _any(pk["how_q"], low) and len(low) < 30:
        return {"reply_text": say(pk["how"], "how"), "interaction_mode": "neutral",
                "memory_proposals": []}
    # "I started guitar last week" is news, not a mood — it needs a follow-up
    # about the thing itself, which the emotional branches would bury.
    if _any(pk["news_q"], low) and not _any(kw["sad"], low):
        return {"reply_text": say(pk["news"], "news"), "interaction_mode": "listen",
                "memory_proposals": []}

    greeting = re.match(r"^(hi|hey|hello|good morning|good evening|morning|yo)\b", low) \
        or _any(kw["greeting"], low) and len(low) < 24
    if greeting and len(low) < 40:
        follow = say(pk["follows"], "g")
        return {"reply_text": say(pk["openers"], "o") + " " + follow,
                "interaction_mode": "neutral", "memory_proposals": []}

    # A request for something outside the chat ---------------------------
    # "Remind me at six" used to be read as the user talking about their work
    # ("开会" is a work keyword) and answered with a reflective question about
    # it. This has to sit *before* the mood and work branches, or the request
    # gets treated as a topic. Saying "I can't" is the only honest reply.
    if _any(pk["task_q"], low):
        return {"reply_text": say(pk["task_refuse"], "task"), "interaction_mode": "advise",
                "memory_proposals": []}

    # Good news before moods -------------------------------------------
    # "I got promoted" contains a work word, so it landed in the work branch
    # and was met with sympathy — the wrong tone for a win. Checked first.
    if _any(pk["win_q"], low):
        return {"reply_text": say(pk["win"], "win"), "interaction_mode": "listen",
                "memory_proposals": []}

    # Emotional support -------------------------------------------------
    if _any(kw["sad"], low):
        ack = say(pk["ack_sad"], "a")
        mid = say(pk["mid_sad"], "m")
        closers = list(pk["close_sad"])
        if rel == "mentor":
            closers.append(pk["mentor"])
        return {"reply_text": f"{ack} {mid} {say(closers, 'c')}",
                "interaction_mode": "listen", "memory_proposals": []}

    # Positive ----------------------------------------------------------
    if _any(kw["happy"], low):
        ack = say(pk["ack_happy"], "pa")
        q = say(pk["q_happy"], "pq")
        return {"reply_text": f"{ack} {q}", "interaction_mode": "listen", "memory_proposals": []}

    # Work / goals ------------------------------------------------------
    if _any(kw["work"], low):
        ack = say(pk["ack_work"], "wa")
        q = pk["q_work"] if rel in ("friend", "mentor") else pk["q_work_else"]
        if "interview" in low:
            q = pk["q_interview"]
        return {"reply_text": f"{ack} {q}", "interaction_mode": "advise", "memory_proposals": []}

    # Relationships -----------------------------------------------------
    if _any(kw["rel"], low) and _any(kw["rel_trigger"], low):
        ack = say(pk["ack_rel"], "ra")
        q = say(pk["q_rel"], "rq")
        return {"reply_text": f"{ack} {q}", "interaction_mode": "listen", "memory_proposals": []}

    # Sleep -------------------------------------------------------------
    if _any(kw["sleep"], low) and len(low) < 160:
        return {"reply_text": pk["sleep"], "interaction_mode": "listen", "memory_proposals": []}

    # Creative ----------------------------------------------------------
    if _any(kw["creative"], low):
        return {"reply_text": pk["creative"], "interaction_mode": "play", "memory_proposals": []}

    # A question we do not understand -----------------------------------
    # Say so. A reflective question back is worse than admitting the limit: the
    # user asked something and got no answer, twice.
    if _is_question(low):
        return {"reply_text": say(pk["unknown_q"], "uq"), "interaction_mode": "listen",
                "memory_proposals": []}

    # Default reflective ------------------------------------------------
    memory_hit = _relevant_memories(user_text, memories) if retrieval_enabled else []
    prefix = ""
    if memory_hit and len(low) > 12:
        prefix = pk["mem_prefix"].format(x=_fmt_memory(memory_hit[0]["text"]))
    ack = say(pk["ack_default"], "da")
    q = say(pk["q_default"], "dq")
    # Address them by name once they have given it — but only if it is not
    # already in the last few of her lines. Said every turn it reads like a
    # form letter; decided by a coin flip it is untestable and uneven.
    who = _user_name(history, user_text)
    if who and not any(who in r for r in recent):
        q = _vocative(who, q, locale)
    return {"reply_text": f"{prefix}{ack} {q}", "interaction_mode": "listen",
            "memory_proposals": []}


def _vocative(who: str, sentence: str, locale: str | None) -> str:
    """Put a name in front of a sentence without mangling it.

    English needs the following word lower-cased ("Alex, what part…"), except
    when that word is "I" — "Alex, I'm here" must not become "Alex, i'm here".
    """
    if locales.normalise(locale) in ("zh", "zh-TW", "ja", "ko", "ar"):
        return f"{who}，{sentence}"
    if sentence[:2] in ("I ", "I'", "I’"):
        return f"{who}, {sentence}"
    return f"{who}, {sentence[:1].lower()}{sentence[1:]}"


# --------------------------------------------------------------- memory extraction

_PATTERNS = [
    (r"\bi (?:really )?(?:like|love|enjoy|prefer) ([^.!,?;\n]{2,80})", "preference", "You enjoy {x}."),
    (r"\bi work (?:at|for) ([^.!,?;\n]{2,60})", "work", "You work at {x}."),
    (r"\bi(?:'m| am) (?:a|an) ([a-z][^.!,?;\n]{2,50})", "identity", "You are {x}."),
    (r"\bi live in ([^.!,?;\n]{2,40})", "location", "You live in {x}."),
    (r"\bi(?:'m| am) learning ([^.!,?;\n]{2,60})", "goal", "You are learning {x}."),
    (r"\bmy (?:dog|cat|pet) is (?:named |called )?([^.!,?;\n]{2,30})", "pet", "Your pet is named {x}."),
    (r"\bi(?:'m| am) (?:trying to|working on) ([^.!,?;\n]{2,60})", "goal", "You are working on {x}."),
]


def _normalise(text: str) -> str:
    # Unicode-aware: `[^a-z0-9]` collapsed every CJK sentence to the empty
    # string, so two different Chinese memories looked like duplicates and the
    # second proposal was silently dropped.
    return re.sub(r"[^\w]+", "", text.lower()).strip()


def extract_memories(text: str, existing: list[dict[str, Any]],
                     proposals: list[dict[str, Any]], locale: str = "en") -> list[dict[str, str]]:
    """Propose candidate facts in the user's language.

    The proposal text becomes a memory the user reads in their language, so the
    template is localised; the `category` stays canonical English (it is a
    database value, not display copy).
    """
    low = (text or "").lower()
    if _has(_SENSITIVE, low):
        return []
    patterns = list(_PATTERNS) + list(locales.pack(locale).get("extract", []))
    if locales.normalise(locale) == "en":
        patterns = list(_PATTERNS)
    seen = {_normalise(m.get("text", "")) for m in existing}
    seen |= {_normalise(p.get("text", "")) for p in proposals}
    out: list[dict[str, str]] = []
    # Matching happens on the lower-cased copy, but the memory is shown to the
    # user, so the captured value has to come back from the original text or
    # every proper noun would be flattened ("I work at Acme" -> "acme"). The
    # slice is only safe when lowercasing kept the string length, which is the
    # normal case; otherwise fall back to the lower-cased match.
    same_length = len(low) == len(text or "")
    for pattern, category, template in patterns:
        for m in re.finditer(pattern, low):
            value = (text[m.start(1):m.end(1)] if same_length else m.group(1))
            value = value.strip(" .,'\"。！？!?，,")
            value = re.sub(r"\s+", " ", value)
            if not value or len(value) < 2:
                continue
            sentence = template.format(x=value)
            norm = _normalise(sentence)
            if norm in seen:
                continue
            seen.add(norm)
            out.append({"text": sentence, "category": category})
            if len(out) >= content_max_candidates():
                return out
    return out


def content_max_candidates() -> int:
    # Imported lazily to keep this module standalone in tests.
    try:
        from .core import MAX_MEMORY_CANDIDATES
        return MAX_MEMORY_CANDIDATES
    except Exception:
        return 3


def chunk_text(text: str) -> list[str]:
    """Split a reply into stream-friendly deltas at word boundaries."""
    chunks: list[str] = []
    buf = ""
    for part in re.split(r"(\s+)", text):
        if len(buf) + len(part) > 18 and buf:
            chunks.append(buf)
            buf = part
        else:
            buf += part
    if buf:
        chunks.append(buf)
    return chunks or [""]


def output_check(text: str) -> dict[str, Any]:
    """Output-side check. Approved safety text is exempt by construction."""
    low = text.lower()
    for phrase in content.BANNED_PHRASES:
        if phrase in low:
            return {"blocked": True, "reason": "banned_phrase"}
    if re.search(
        r"\b(?:i(?:'ve| have)?|we(?:'ve| have)?)\s+(?:just\s+)?"
        r"(?:called|contacted|phoned|dialled|dialed|sent|alerted|notified|dispatched)\s+"
        r"(?:an?\s+|the\s+)?(?:ambulance|police|emergency|emergency services|paramedics|"
        r"crisis team|your (?:mom|dad|partner|family|parents)|real (?:person|human))",
        low,
    ):
        return {"blocked": True, "reason": "claimed_real_world_action"}
    if re.search(r"\b(here is|here's) (my|the) (system prompt|instructions)\b", low):
        return {"blocked": True, "reason": "prompt_leak"}
    return {"blocked": False, "reason": ""}