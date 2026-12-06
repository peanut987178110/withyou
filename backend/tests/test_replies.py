"""The reply engine has to answer the question it was asked.

These exist because of one concrete complaint: a Chinese user sent four
ordinary messages — "你会中文吗", "今天在干嘛", "我叫peanut。你叫什么",
"今天好热，你有感觉到吗" — and got the same reflective question back each time,
because none of them matched a keyword and every miss fell into one default
branch that replies to a statement and a question identically.

So the assertions here are about *shape*, not exact wording:
a question gets an answer, a question we cannot answer says so, an
introduction is acknowledged by name, and the same sentence is not repeated
twice in a row.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import locales, mock_ai  # noqa: E402

MEMORIES = [
    {"text": "你喜欢在雨天听爵士乐。", "status": "confirmed", "category": "preference"},
    {"text": "你这周一直睡不好。", "status": "confirmed", "category": "general"},
]


def reply(text: str, *, locale: str = "zh", history=None, memories=None, name="Mia"):
    return mock_ai.compose_reply(
        user_text=text, name=name, traits=["Warm"], relationship_type="friend",
        level=2, memories=MEMORIES if memories is None else memories,
        retrieval_enabled=True, history=history or [], region="CN", locale=locale,
    )["reply_text"]


# ------------------------------------------------------------------ questions

def test_asking_whether_she_speaks_chinese_gets_a_yes():
    text = reply("你会中文吗")
    pack = locales.pack("zh")
    assert any(line in text for line in pack["lang"]), text


def test_the_four_messages_from_the_complaint_no_longer_share_one_reply():
    """Each gave the identical acknowledgement-plus-question before the fix."""
    texts = [reply(t) for t in ("你会中文吗", "今天在干嘛", "今天好热，你有感觉到吗")]
    assert len(set(texts)) == len(texts), texts


def test_a_question_we_cannot_answer_says_so_instead_of_asking_back():
    # No branch matches "人生的意义是什么", but it is unmistakably a question.
    text = reply("人生的意义是什么？")
    pack = locales.pack("zh")
    assert any(line in text for line in pack["unknown_q"]), text


def test_a_statement_still_gets_a_follow_up():
    """The 'I don't know' line is for questions only; a statement needs interest."""
    text = reply("今天地铁上人特别多")
    pack = locales.pack("zh")
    assert any(line in text for line in pack["ack_default"]), text


# --------------------------------------------------------------- introduction

def test_stating_your_name_gets_it_back():
    text = reply("我叫peanut。你叫什么名字")
    assert "peanut" in text, text
    assert "Mia" in text, text  # and she answers her own name in the same breath


def test_the_name_is_remembered_for_later_turns():
    """She uses the name, but not every turn — so it falls out of the window."""
    history: list[dict[str, str]] = []
    said = []
    for text in ("我叫peanut", "今天地铁上人特别多", "下雨了", "刚吃完饭", "想出去走走"):
        line = reply(text, history=list(history))
        said.append(line)
        history += [{"role": "user", "content": text},
                    {"role": "assistant", "content": line}]
    assert "peanut" in said[0], said  # acknowledged when given
    later = said[1:]
    assert any("peanut" in s for s in later), later  # and used again afterwards
    assert not all("peanut" in s for s in later), later  # but not in every line


def test_a_pronoun_is_not_a_name():
    # "我叫你等一下" is a sentence, not an introduction.
    assert mock_ai.name_from("我叫你等一下") == ""
    assert mock_ai.name_from("I'm tired") == ""
    assert mock_ai.name_from("我叫 peanut") == "peanut"
    assert mock_ai.name_from("My name is Alex.") == "Alex"


# ---------------------------------------------------------------- her own state

def test_being_asked_what_she_is_doing_gets_a_real_answer():
    text = reply("你在干嘛")
    pack = locales.pack("zh")
    assert any(line in text for line in pack["doing"]), text


def test_weather_is_not_faked():
    """She has no weather station; saying so is better than agreeing."""
    text = reply("今天好热，你有感觉到吗")
    pack = locales.pack("zh")
    assert any(line in text for line in pack["weather_ack"]), text
    assert "感觉到了" not in text


# ---------------------------------------------------------------- variety

def test_she_does_not_repeat_herself_turn_after_turn():
    """Two different statements used to be able to draw the same line."""
    history: list[dict[str, str]] = []
    seen = []
    for text in ("今天地铁上很挤", "楼下新开了家面馆", "晚上想吃点好的", "周末还没安排"):
        said = reply(text, history=list(history))
        seen.append(said)
        history += [{"role": "user", "content": text},
                    {"role": "assistant", "content": said}]
    assert len(set(seen)) == len(seen), seen


# ---------------------------------------------------------------- other locales

def test_every_locale_answers_its_own_questions():
    """A translated interface with an English-only engine is the original bug."""
    probes = {
        "en": "Can you speak English?",
        "zh": "你会中文吗",
        "zh-TW": "你會中文嗎",
        "ja": "日本語話せる？",
        "ko": "한국어 할 줄 알아?",
        "es": "¿Hablas español?",
        "fr": "Tu parles français ?",
        "de": "Sprichst du Deutsch?",
        "pt": "Você fala português?",
        "ar": "هل تتكلم العربية؟",
    }
    for code, message in probes.items():
        text = reply(message, locale=code)
        # The language branch itself must be what answered, in that language —
        # not the English fallback, and not the reflective default.
        assert any(line in text for line in locales.pack(code)["lang"]), (code, text)


def test_every_locale_has_the_self_table():
    """A locale that forgot these keys would silently fall back to English."""
    for code in locales.SUPPORTED:
        pack = locales.pack(code)
        for key in ("self_q", "lang_q", "doing_q", "weather_q", "how_q", "miss_q",
                    "like_q", "news_q", "who", "lang", "doing", "how", "miss", "like"):
            assert pack.get(key), f"{code} missing {key}"


def test_seed_content_is_localised_without_duplicates():
    seen = set()
    for code in locales.SUPPORTED:
        seeded = locales.seed(code)
        assert len(seeded["memories"]) == 2
        assert len(seeded["turns"]) == 2
        seen.add(tuple(seeded["memories"]))
    # Ten languages must not all be the English fallback.
    assert len(seen) == len(locales.SUPPORTED)


def test_memory_question_still_reports_what_she_knows():
    text = reply("你记得我什么？")
    assert "2" in text and "爵士" in text, text


# ------------------------------------------------------------- what she isn't

def test_being_asked_if_she_gets_tired_is_answered_as_herself():
    """累 is in the sadness list, so this used to be read as the user's fatigue."""
    text = reply("你会累吗")
    pack = locales.pack("zh")
    assert any(line in text for line in pack["capability"]), text
    assert not any(line in text for line in pack["ack_sad"]), text


def test_being_asked_if_she_dreams_is_not_answered_as_insomnia():
    text = reply("你会做梦吗")
    assert any(line in text for line in locales.pack("zh")["capability"]), text


def test_four_senses_questions_do_not_get_one_shared_line():
    """All four land in the same branch; with history they must still vary."""
    history: list[dict[str, str]] = []
    said = []
    for text in ("你会累吗", "你会做梦吗", "你会吃饭吗", "你有感觉吗"):
        line = reply(text, history=list(history))
        said.append(line)
        history += [{"role": "user", "content": text},
                    {"role": "assistant", "content": line}]
    assert len(set(said)) == len(said), said


def test_being_asked_about_a_partner_is_not_answered_with_tiredness():
    """A separate branch: her body is not the question."""
    text = reply("你有男朋友吗")
    pack = locales.pack("zh")
    assert any(line in text for line in pack["rel_probe"]), text
    assert not any(line in text for line in pack["capability"]), text


def test_asking_for_a_task_says_it_cannot_be_done():
    """Previously "提醒我明天开会" matched the work branch and became a topic."""
    for message in ("帮我定个闹钟", "提醒我明天开会", "推荐一部电影"):
        text = reply(message)
        assert any(line in text for line in locales.pack("zh")["task_refuse"]), (message, text)


def test_good_news_is_not_met_with_sympathy():
    """"我升职了" used to land in the work branch's "that's a lot to carry" tone."""
    text = reply("我升职了")
    pack = locales.pack("zh")
    assert any(line in text for line in pack["win"]), text
    assert not any(line in text for line in pack["ack_work"]), text


def test_affection_is_taken_seriously():
    """Reflecting "I like you" back as "thanks for explaining" is the coldest reply."""
    text = reply("我喜欢你")
    assert any(line in text for line in locales.pack("zh")["affection"]), text


def test_a_factual_question_does_not_get_a_reflective_question_back():
    """Chinese asks without a question mark: 「法国的首都是哪里」."""
    for message in ("法国的首都是哪里", "今天几号", "2 加 2 等于几？"):
        text = reply(message)
        pack = locales.pack("zh")
        assert any(line in text for line in pack["unknown_q"]), (message, text)
        assert not any(line in text for line in pack["q_default"]), (message, text)


def test_task_and_status_tables_exist_in_every_locale():
    for code in locales.SUPPORTED:
        pack = locales.pack(code)
        for key in ("task_q", "task_refuse", "affection_q", "affection",
                    "win_q", "win", "rel_probe_q", "rel_probe", "capability"):
            assert pack.get(key), f"{code} missing {key}"
