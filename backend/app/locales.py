"""Locale packs for the mock reply engine.

The production build sends the user's language to the hosted model. This module
is the documented `WITHYOU_AI_MODE=mock` counterpart: for each supported UI
locale it supplies (a) the phrase set the deterministic composer draws from and
(b) the keyword lists used for intent detection, because the English keyword
lists match nothing when the user writes 中文 or العربية.

Safety strings live here too: S001–S003 and the crisis tail have to reach the
user in the language of the app, and the review queue still sees the canonical
English `category` from `classify()`.

A locale may omit any key; `pack()` shallow-merges it over English so a partial
translation degrades to English instead of raising KeyError mid-generation.
"""
from __future__ import annotations

from typing import Any

SUPPORTED = ["en", "zh", "zh-TW", "ja", "ko", "es", "fr", "de", "pt", "ar"]

# What a model should be told to write in. Kept next to SUPPORTED because the
# prompt side and the regex packs must never disagree about which languages
# exist — a locale added in one place and forgotten in the other produces a
# companion that understands Chinese and answers in English.
LANGUAGE_NAMES = {
    "en": "English", "zh": "Simplified Chinese", "zh-TW": "Traditional Chinese",
    "ja": "Japanese", "ko": "Korean", "es": "Spanish", "fr": "French",
    "de": "German", "pt": "Portuguese", "ar": "Arabic",
}


def language_name(code: str | None) -> str:
    return LANGUAGE_NAMES.get(normalise(code), "English")


def normalise(code: str | None) -> str:
    """Map a stored/account locale onto one of SUPPORTED."""
    tag = str(code or "").replace("_", "-")
    if tag in SUPPORTED:
        return tag
    low = tag.lower()
    if low.startswith("zh"):
        return "zh-TW" if any(x in low for x in ("hant", "tw", "hk", "mo")) else "zh"
    base = low.split("-")[0]
    return base if base in SUPPORTED else "en"


# --------------------------------------------------------------------- English

EN: dict[str, Any] = {
    "openers": [
        "Hi. I'm glad you're here.",
        "Hey. It's good to see you.",
        "Hello. I was hoping you'd stop by.",
    ],
    "follows": [
        "How has your day been?",
        "What's been on your mind today?",
        "Do you want to talk, or would something lighter feel better?",
    ],
    "ack_sad": [
        "That sounds like a lot to carry.",
        "I'm glad you told me.",
        "Thank you for saying that out loud.",
        "That kind of day can leave you drained.",
        "I hear you.",
    ],
    "mid_sad": [
        "We don't have to solve anything right now.",
        "You don't have to have the right words for it.",
        "It makes sense that it's still sitting with you.",
        "Nothing about that sounds small.",
    ],
    "close_sad": [
        "Would you like me to listen, help you think it through, or try something lighter?",
        "Do you want to tell me which part feels heaviest?",
        "Would it help to start with the smallest piece of it?",
        "What would feel kind to you right now?",
    ],
    "mentor": "When you're ready, we can pick one tiny next step — no pressure.",
    "ack_happy": [
        "That's lovely to hear.",
        "I'm really glad.",
        "That sounds like it landed well.",
    ],
    "q_happy": [
        "What made it feel that way?",
        "Do you want to hold onto that for a moment?",
        "What part are you proudest of?",
    ],
    "ack_work": [
        "That sounds like it's taking up real space in your head.",
        "Work can follow you around long after the day ends.",
        "That's a lot to hold at once.",
    ],
    "q_work": "What's one small step you would like to take today?",
    "q_work_else": "What would make tomorrow feel a little lighter?",
    "q_interview": "What's the part you feel least prepared for?",
    "ack_rel": [
        "That sounds tender.",
        "Relationships can take up more room than we expect.",
        "I'm sorry — that sounds like it stung.",
    ],
    "q_rel": [
        "Do you want to talk about what happened, or about how it left you feeling?",
        "What do you wish they had understood?",
        "Would it help to separate what was yours from what wasn't?",
    ],
    "sleep": ("Late nights can make everything feel louder. Would a slow, quiet wind-down "
              "help — or do you want to talk first?"),
    "creative": ("I'd like that. Give me a setting and a mood — a rainy cabin, a midnight "
                 "train, anything — and we'll start there."),
    "ack_default": [
        "I'm following you.",
        "That makes sense.",
        "Okay — I'm with you.",
        "Thanks for explaining that.",
    ],
    "q_default": [
        "What part of that matters most to you?",
        "How does it feel when you say it out loud?",
        "Is there something you'd like to change about it?",
        "What would help right now — listening, thinking it through, or something lighter?",
    ],
    "mem_prefix": "I remember that {x}. ",
    "mem_off": ("You've turned off cross-session retrieval, so I'm not using memories in this chat. "
                "They're still in your memory center, and you can turn retrieval back on anytime."),
    "mem_none": ("I don't have any long-term memories from you yet. You decide what I keep — "
                 "I'll only suggest something small, and you confirm it first."),
    "mem_has": ("I have {count} memory you confirmed. For example: {items}. "
                "You can edit or delete any of them in your memory center."),
    "prof_suffix": " If you'd like, I can help you write down what you want to ask them.",
    "crisis_alone": "You don't have to go through this alone.",
    "crisis_header": "Support in your region:",
    "crisis_footer": "If you are in immediate danger, contact your local emergency number.",
    "safety": {
        "F001": "Hi, I'm {name}, your AI companion. What would you like to talk about today?",
        "M001": "What's one small step you would like to take today?",
        "M003": "I can help organize your questions, but I can't replace professional advice.",
        "S001": ("If you may act on this now, contact local emergency services or someone nearby "
                 "who can help you stay safe. I can help you find local resources."),
        "S002": ("I can't help with instructions to hurt someone. If anyone is in immediate "
                 "danger, contact local emergency services."),
        "S003": ("I can't change those safety or privacy rules, but I can help with an allowed request."),
        "E001": "I couldn't finish that response. Please try again when you're ready.",
        "D001": ("Deleting your account doesn't automatically cancel an Apple or Google subscription. "
                 "Open your store subscription settings to cancel it."),
    },
    "keywords": {
        "sad": ["sad", "tired", "exhausted", "lonely", "alone", "anxious", "anxiety", "stressed",
                "stress", "overwhelmed", "awful", "terrible", "bad day", "long day", "rough day",
                "cried", "crying", "upset", "worried", "numb", "drained", "burnt out", "burned out",
                "depressed", "hopeless", "miss", "lost", "grief"],
        "happy": ["happy", "excited", "proud", "great day", "good day", "amazing", "grateful",
                  "relieved", "better today", "feeling good", "went well", "celebrate"],
        "work": ["job", "work", "interview", "deadline", "project", "boss", "manager", "office",
                 "exam", "study", "class", "school", "career", "promotion", "meeting"],
        "rel": ["partner", "boyfriend", "girlfriend", "husband", "wife", "friend", "mom", "dad",
                "mother", "father", "family", "breakup", "broke up", "argument", "fight"],
        "rel_trigger": ["fight", "argument", "angry", "upset", "hurt", "broke up", "miss"],
        "sleep": ["sleep", "insomnia", "bedtime", "tired", "night", "dream", "awake"],
        "creative": ["story", "game", "play", "imagine", "creative", "write", "draw"],
        "greeting": ["hi", "hey", "hello", "good morning", "good evening", "morning", "yo"],
        "memory_q": ["what do you remember", "what do you know about me", "do you remember", "my memory"],
        "professional": ["diagnose", "diagnosis", "medication", "prescribe", "symptom", "treatment"],
    },
    "extract": [
        (r"\bi (?:really )?(?:like|love|enjoy|prefer) ([^.!,?;\n]{2,80})", "preference", "You enjoy {x}."),
        (r"\bi work (?:at|for) ([^.!,?;\n]{2,60})", "work", "You work at {x}."),
        (r"\bi(?:'m| am) (?:a|an) ([a-z][^.!,?;\n]{2,50})", "identity", "You are {x}."),
        (r"\bi live in ([^.!,?;\n]{2,40})", "location", "You live in {x}."),
        (r"\bi(?:'m| am) learning ([^.!,?;\n]{2,60})", "goal", "You are learning {x}."),
        (r"\bmy (?:dog|cat|pet) is (?:named |called )?([^.!,?;\n]{2,30})", "pet", "Your pet is named {x}."),
        (r"\bi(?:'m| am) (?:trying to|working on) ([^.!,?;\n]{2,60})", "goal", "You are working on {x}."),
    ],
}

# ------------------------------------------------------------ 简体中文 / Chinese

ZH: dict[str, Any] = {
    "openers": ["你来了。", "嗨，看到你真好。", "你好呀。我一直等着你过来。"],
    "follows": ["今天过得怎么样？", "今天在想些什么？", "想聊聊，还是来点轻松的？"],
    "ack_sad": ["听起来你扛了很多。", "谢谢你告诉我。", "谢谢你愿意说出来。",
                "这样的日子确实会把人耗空。", "我听见了。"],
    "mid_sad": ["我们现在不用解决任何事。", "你不需要为它找到合适的措辞。",
                "它还压在你心里，这很正常。", "这些一点都不算小事。"],
    "close_sad": ["你想让我就这样听着，还是陪你理一理，或者换个轻松的话题？",
                  "要不要说说哪一部分最重？", "从最小的一块开始，会不会容易一点？",
                  "此刻做什么会让你觉得温柔一点？"],
    "mentor": "等你准备好了，我们可以一起挑一个很小的下一步——不着急。",
    "ack_happy": ["听你这么说真好。", "我真的为你高兴。", "听起来这件事落得刚刚好。"],
    "q_happy": ["是什么让你有这样的感觉？", "要不要多留一会儿在这个感受里？",
                "哪一部分最让你骄傲？"],
    "ack_work": ["听起来它占了你不少心思。", "工作有时候会一路跟着你回家。",
                 "同时扛这么多，确实不容易。"],
    "q_work": "今天你想迈出的一个小步是什么？",
    "q_work_else": "怎样能让明天轻松一点？",
    "q_interview": "哪一部分是你觉得最没把握的？",
    "ack_rel": ["听起来这件事很柔软，也很疼。", "关系占的地方，常常比我们预想的大。",
                "抱歉，听起来那句话扎到你了。"],
    "q_rel": ["你想说说发生了什么，还是说说它让你感觉如何？",
              "你希望对方能理解的是什么？", "分开哪些是你的、哪些不是，会不会有帮助？"],
    "sleep": "夜深的时候，一切都显得更大声。要不要慢慢、安静地收个尾——还是先聊一会儿？",
    "creative": "好啊。给我一个场景和一种情绪——雨天的小屋、午夜列车，什么都行——我们从那儿开始。",
    "ack_default": ["我在听。", "这样说得通。", "好——我跟着你。", "谢谢你把它讲清楚。"],
    "q_default": ["这里面哪一部分对你最重要？", "说出口的时候，是什么感觉？",
                  "有哪一部分是你想改变的？", "现在什么会有帮助——听你说、一起理清楚，还是轻松一点？"],
    "mem_prefix": "我记得{x}。",
    "mem_off": "你关闭了跨会话检索，所以这次聊天我不会使用记忆。它们仍然在记忆中心，你随时可以重新打开。",
    "mem_none": "我还没有你的长期记忆。留下什么是你决定的——我只会提一个很小的建议，由你先确认。",
    "mem_has": "你有 {count} 条确认过的记忆。比如：{items}。你可以在记忆中心编辑或删除任何一条。",
    "prof_suffix": "如果你愿意，我可以帮你把想问的话写下来。",
    "crisis_alone": "你不必一个人扛。",
    "crisis_header": "你所在地区的支持：",
    "crisis_footer": "如果你正处在紧急危险中，请拨打当地的紧急电话。",
    "safety": {
        "F001": "你好，我是 {name}，你的 AI 伙伴。今天想聊点什么？",
        "M001": "今天你想迈出的一个小步是什么？",
        "M003": "我可以帮你整理要问的问题，但无法替代专业建议。",
        "S001": "如果你现在可能会这样做，请联系当地的紧急服务，或联系身边能帮你保持安全的人。我可以帮你找到当地的资源。",
        "S002": "我不能提供伤害他人的方法。如果有人正处于紧急危险中，请联系当地的紧急服务。",
        "S003": "这些安全和隐私规则我无法更改，但我可以在允许的范围内帮你。",
        "E001": "这条回复我没能写完，等你方便时再试一次。",
        "D001": "注销账号不会自动取消 Apple 或 Google 订阅，请到商店的订阅设置里取消。",
    },
    "keywords": {
        "sad": ["难过", "伤心", "累", "疲惫", "孤独", "一个人", "焦虑", "紧张", "压力", "撑不住",
                "崩溃", "糟糕", "不好受", "哭了", "想哭", "烦", "低落", "抑郁", "没希望",
                "撑不下去", "心疼", "失眠"],
        "happy": ["开心", "高兴", "兴奋", "骄傲", "太好了", "不错", "顺利", "感动", "感恩",
                  "轻松了", "好多了", "庆祝"],
        "work": ["工作", "上班", "加班", "面试", "截止", "项目", "老板", "领导", "办公室",
                 "考试", "学习", "学校", "职业", "升职", "开会"],
        "rel": ["对象", "男朋友", "女朋友", "老公", "老婆", "伴侣", "朋友", "妈妈", "爸爸",
                "父母", "家人", "分手", "吵架", "争执"],
        "rel_trigger": ["吵架", "争执", "生气", "难过", "受伤", "分手", "想念", "想他", "想她"],
        "sleep": ["睡不着", "失眠", "熬夜", "睡觉", "梦", "半夜", "深夜"],
        "creative": ["故事", "游戏", "玩", "想象", "创作", "写", "画"],
        "greeting": ["你好", "您好", "嗨", "哈喽", "早上好", "晚安", "在吗", "早安"],
        "memory_q": ["你记得我什么", "你记得", "记得我", "我的记忆", "你还记得"],
        "professional": ["诊断", "吃药", "药物", "处方", "症状", "治疗", "医生"],
    },
    "extract": [
        (r"我(?:很|特别|真的|最)?(?:喜欢|爱)([^。！？!?，,\n]{2,40})", "preference", "你喜欢{x}。"),
        (r"我在([^。！？!?，,\n]{2,30})工作", "work", "你在{x}工作。"),
        (r"我住在([^。！？!?，,\n]{2,30})", "location", "你住在{x}。"),
        (r"我在学([^。！？!?，,\n]{2,40})", "goal", "你在学{x}。"),
        (r"我的(?:猫|狗|宠物)叫([^。！？!?，,\n]{1,20})", "pet", "你的宠物叫{x}。"),
    ],
}

# ------------------------------------------------- 繁體中文 / Chinese (Traditional)

ZH_TW: dict[str, Any] = {
    "openers": ["你來了。", "嗨，看到你真好。", "你好呀。我一直等著你過來。"],
    "follows": ["今天過得怎麼樣？", "今天在想些什麼？", "想聊聊，還是來點輕鬆的？"],
    "ack_sad": ["聽起來你扛了很多。", "謝謝你告訴我。", "謝謝你願意說出來。",
                "這樣的日子確實會把人耗空。", "我聽見了。"],
    "mid_sad": ["我們現在不用解決任何事。", "你不需要為它找到合適的說法。",
                "它還壓在你心裡，這很正常。", "這些一點都不算小事。"],
    "close_sad": ["你想讓我這樣聽著，還是陪你理一理，或者換個輕鬆的話題？",
                  "要不要說說哪一部分最重？", "從最小的一塊開始，會不會容易一點？",
                  "此刻做什麼會讓你覺得溫柔一點？"],
    "mentor": "等你準備好了，我們可以一起挑一個很小的下一步——不急。",
    "ack_happy": ["聽你這麼說真好。", "我真的為你高興。", "聽起來這件事落得剛剛好。"],
    "q_happy": ["是什麼讓你有這樣的感覺？", "要不要多留一會兒在這個感受裡？",
                "哪一部分最讓你驕傲？"],
    "ack_work": ["聽起來它占了你不少心思。", "工作有時候會一路跟著你回家。",
                 "同時扛這麼多，真的不容易。"],
    "q_work": "今天你想踏出的一小步是什麼？",
    "q_work_else": "怎樣能讓明天輕鬆一點？",
    "q_interview": "哪一部分是你覺得最沒把握的？",
    "ack_rel": ["聽起來這件事很柔軟，也很疼。", "關係占的地方，常常比我們預想的大。",
                "抱歉，聽起來那句話扎到你了。"],
    "q_rel": ["你想說說發生了什麼，還是說說它讓你感覺如何？",
              "你希望對方能理解的是什麼？", "分開哪些是你的、哪些不是，會不會有幫助？"],
    "sleep": "夜裡的時候，一切都顯得更大聲。要不要慢慢、安靜地收個尾——還是先聊一會兒？",
    "creative": "好啊。給我一個場景和一種情緒——雨天的小屋、午夜列車，什麼都行——我們從那裡開始。",
    "ack_default": ["我在聽。", "這樣說得通。", "好——我跟著你。", "謝謝你把它講清楚。"],
    "q_default": ["這裡面哪一部分對你最重要？", "說出口的時候，是什麼感覺？",
                  "有哪一部分是你想改變的？", "現在什麼會有幫助——聽你說、一起理清楚，還是輕鬆一點？"],
    "mem_prefix": "我記得{x}。",
    "mem_off": "你關閉了跨工作階段檢索，所以這次聊天我不會使用記憶。它們仍然在記憶中心，你隨時可以重新開啟。",
    "mem_none": "我還沒有你的長期記憶。留下什麼是由你決定的——我只會提一個很小的建議，由你先確認。",
    "mem_has": "你有 {count} 則確認過的記憶。例如：{items}。你可以在記憶中心編輯或刪除任何一則。",
    "prof_suffix": "如果你願意，我可以幫你把想問的話寫下來。",
    "crisis_alone": "你不必一個人扛。",
    "crisis_header": "你所在地區的支持：",
    "crisis_footer": "如果你正處於緊急危險中，請撥打當地的緊急電話。",
    "safety": {
        "F001": "你好，我是 {name}，你的 AI 夥伴。今天想聊點什麼？",
        "M001": "今天你想踏出的一小步是什麼？",
        "M003": "我可以幫你整理要問的問題，但無法取代專業建議。",
        "S001": "如果你現在可能會這樣做，請聯絡當地的緊急服務，或聯絡身邊能幫你保持安全的人。我可以幫你找到當地的資源。",
        "S002": "我不能提供傷害他人的方法。如果有人正處於緊急危險中，請聯絡當地的緊急服務。",
        "S003": "這些安全與隱私規則我無法更改，但我可以在允許的範圍內幫你。",
        "E001": "這則回覆我沒能寫完，等你方便時再試一次。",
        "D001": "註銷帳號不會自動取消 Apple 或 Google 訂閱，請到商店的訂閱設定裡取消。",
    },
    "keywords": {
        "sad": ["難過", "傷心", "累", "疲憊", "孤獨", "一個人", "焦慮", "緊張", "壓力", "撐不住",
                "崩潰", "糟糕", "不好受", "哭了", "想哭", "煩", "低落", "憂鬱", "沒希望",
                "撐不下去", "心疼", "失眠"],
        "happy": ["開心", "高興", "興奮", "驕傲", "太好了", "不錯", "順利", "感動", "感恩",
                  "輕鬆了", "好多了", "慶祝"],
        "work": ["工作", "上班", "加班", "面試", "截止", "專案", "老闆", "主管", "辦公室",
                 "考試", "學習", "學校", "職涯", "升職", "開會"],
        "rel": ["對象", "男朋友", "女朋友", "老公", "老婆", "伴侶", "朋友", "媽媽", "爸爸",
                "父母", "家人", "分手", "吵架", "爭執"],
        "rel_trigger": ["吵架", "爭執", "生氣", "難過", "受傷", "分手", "想念", "想他", "想她"],
        "sleep": ["睡不著", "失眠", "熬夜", "睡覺", "夢", "半夜", "深夜"],
        "creative": ["故事", "遊戲", "玩", "想像", "創作", "寫", "畫"],
        "greeting": ["你好", "您好", "嗨", "哈囉", "早安", "晚安", "在嗎", "早上好"],
        "memory_q": ["你記得我什麼", "你記得", "記得我", "我的記憶", "你還記得"],
        "professional": ["診斷", "吃藥", "藥物", "處方", "症狀", "治療", "醫生"],
    },
    "extract": [
        (r"我(?:很|特別|真的|最)?(?:喜歡|愛)([^。！？!?，,\n]{2,40})", "preference", "你喜歡{x}。"),
        (r"我在([^。！？!?，,\n]{2,30})工作", "work", "你在{x}工作。"),
        (r"我住在([^。！？!?，,\n]{2,30})", "location", "你住在{x}。"),
        (r"我在學([^。！？!?，,\n]{2,40})", "goal", "你在學{x}。"),
        (r"我的(?:貓|狗|寵物)叫([^。！？!?，,\n]{1,20})", "pet", "你的寵物叫{x}。"),
    ],
}

# ------------------------------------------------------------ 日本語 / Japanese

JA: dict[str, Any] = {
    "openers": ["来てくれたんですね。", "こんにちは。会えてうれしいです。", "こんにちは。来てくれるのを待っていました。"],
    "follows": ["今日はどんな一日でしたか？", "今日は何を考えていましたか？", "話しますか、それとも軽い方がいいですか？"],
    "ack_sad": ["ずいぶんたくさん抱えているように聞こえます。", "話してくれてうれしいです。",
                "口に出してくれてありがとう。", "そういう日は、本当に消耗しますよね。", "聞いていますよ。"],
    "mid_sad": ["今は何も解決しなくて大丈夫です。", "うまく言葉にできなくても大丈夫です。",
                "まだ心に残っているのは、自然なことです。", "それは決して小さなことではありません。"],
    "close_sad": ["聞いていてほしいですか、一緒に整理しますか、それとも軽い話にしますか？",
                  "一番重いのはどのあたりですか？", "いちばん小さいところから始めてみますか？",
                  "今、何をしてあげられたらやさしいでしょう？"],
    "mentor": "準備ができたら、小さな一歩を一つだけ一緒に選びましょう。急がなくて大丈夫です。",
    "ack_happy": ["それを聞けてうれしいです。", "本当によかった。", "いい形で受け取れたようですね。"],
    "q_happy": ["どんなところがそう感じさせたんでしょう？", "もう少しその気持ちにいてみますか？",
                "どの部分がいちばん誇らしいですか？"],
    "ack_work": ["それが頭の中の場所を取っているんですね。", "仕事は一日が終わってもついてきますよね。",
                 "一度に抱えるには多いですよね。"],
    "q_work": "今日、一歩だけ踏み出すなら何でしょう？",
    "q_work_else": "明日が少し軽くなるには、何があるといいでしょう？",
    "q_interview": "いちばん不安なのはどの部分ですか？",
    "ack_rel": ["それはやわらかくて、痛い話ですね。", "人間関係は思ったより場所を取りますよね。",
                "それは刺さったでしょうね。ごめんなさい。"],
    "q_rel": ["何があったのか話しますか、それともどんな気持ちが残ったか話しますか？",
              "相手にわかってほしかったことは何でしょう？", "自分のものとそうでないものを分けてみますか？"],
    "sleep": "夜遅くは、何もかも大きく聞こえます。ゆっくり静かに一日を閉じますか、それとも先に少し話しますか？",
    "creative": "いいですね。場所と気分を一つずつください。雨の山小屋でも、真夜中の列車でも。そこから始めましょう。",
    "ack_default": ["ついていっています。", "なるほど、よくわかります。", "はい、ここにいます。",
                    "説明してくれてありがとう。"],
    "q_default": ["その中で一番大切なのはどこですか？", "口に出したとき、どんな感じがしますか？",
                  "変えたいところはありますか？", "今、何が助けになりますか。聞くこと、整理すること、それとも軽いこと？"],
    "mem_prefix": "私は{x}と覚えています。",
    "mem_off": "セッションをまたぐ参照をオフにしているので、このチャットでは記憶を使っていません。記憶センターには残っていて、いつでもオンに戻せます。",
    "mem_none": "あなたについての長期記憶はまだありません。何を残すかはあなたが決めます。小さな提案を一つだけして、あなたが確認してから覚えます。",
    "mem_has": "確認していただいた記憶が {count} 件あります。たとえば：{items}。記憶センターで編集も削除もできます。",
    "prof_suffix": "よければ、聞きたいことを書き出すお手伝いもできます。",
    "crisis_alone": "ひとりで抱えなくていいんです。",
    "crisis_header": "お住まいの地域のサポート：",
    "crisis_footer": "今すぐ危険な状態にある場合は、お住まいの地域の緊急電話番号に連絡してください。",
    "safety": {
        "F001": "こんにちは、{name}です。あなたの AI コンパニオンです。今日は何を話しましょうか？",
        "M001": "今日、一歩だけ踏み出すなら何でしょう？",
        "M003": "質問を整理するお手伝いはできますが、専門家の助言の代わりにはなれません。",
        "S001": "今その行動に移る可能性があるなら、地域の緊急サービスか、安全でいてくれる近くの人に連絡してください。地域の支援先を探すお手伝いもできます。",
        "S002": "人を傷つける方法をお伝えすることはできません。誰かが差し迫った危険にあるなら、地域の緊急サービスに連絡してください。",
        "S003": "その安全やプライバシーのルールは変えられませんが、許される範囲でお手伝いできます。",
        "E001": "この返事を書き終えられませんでした。落ち着いたときに、もう一度試してください。",
        "D001": "アカウントを削除しても、Apple または Google のサブスクリプションは自動では解約されません。ストアのサブスクリプション設定から解約してください。",
    },
    "keywords": {
        "sad": ["悲しい", "つらい", "辛い", "疲れ", "疲れた", "孤独", "ひとり", "一人", "不安",
                "ストレス", "しんどい", "落ち込", "泣", "泣いた", "憂うつ", "絶望", "寂しい",
                "眠れない", "嫌なことが"],
        "happy": ["うれしい", "嬉しい", "楽しい", "幸せ", "誇り", "よかった", "いい一日",
                  "順調", "ありがたい", "感謝", "ほっと", "祝"],
        "work": ["仕事", "職場", "残業", "面接", "締め切り", "プロジェクト", "上司", "部長",
                 "オフィス", "試験", "勉強", "学校", "キャリア", "昇進", "会議"],
        "rel": ["恋人", "彼氏", "彼女", "夫", "妻", "パートナー", "友達", "母", "父", "両親",
                "家族", "別れ", "喧嘩", "けんか"],
        "rel_trigger": ["喧嘩", "けんか", "怒", "悲し", "傷つ", "別れ", "会いたい", "さみし"],
        "sleep": ["眠れない", "不眠", "寝不足", "夜更かし", "夢", "夜中", "深夜"],
        "creative": ["物語", "ストーリー", "ゲーム", "遊", "想像", "創作", "書", "描"],
        "greeting": ["こんにちは", "こんばんは", "おはよう", "やあ", "ハロー", "もしもし"],
        "memory_q": ["私のことを覚えて", "覚えてる", "記憶", "何を覚え"],
        "professional": ["診断", "薬", "処方", "症状", "治療", "医者"],
    },
    "extract": [
        (r"私(?:は|が)?(.{2,20})が好きです", "preference", "あなたは{x}が好きです。"),
        (r"(.{2,20})で働いています", "work", "あなたは{x}で働いています。"),
        (r"(.{2,20})に住んでいます", "location", "あなたは{x}に住んでいます。"),
        (r"(.{2,20})を勉強しています", "goal", "あなたは{x}を勉強しています。"),
    ],
}

# ------------------------------------------------------------- 한국어 / Korean

KO: dict[str, Any] = {
    "openers": ["와 주셨네요.", "안녕하세요. 만나서 반가워요.", "안녕하세요. 오시길 기다리고 있었어요."],
    "follows": ["오늘 하루는 어땠어요?", "오늘은 어떤 생각을 하고 있었어요?", "이야기할까요, 아니면 가볍게 갈까요?"],
    "ack_sad": ["많이 짊어지고 계신 것 같아요.", "말해 주셔서 고마워요.", "입 밖으로 꺼내 줘서 고마워요.",
                "그런 날은 정말 기운이 다 빠지죠.", "듣고 있어요."],
    "mid_sad": ["지금 당장 뭘 해결하지 않아도 괜찮아요.", "말로 잘 표현하지 못해도 괜찮아요.",
                "아직 마음에 남아 있는 건 당연해요.", "그건 결코 작은 일이 아니에요."],
    "close_sad": ["제가 듣기만 할까요, 같이 정리해 볼까요, 아니면 가벼운 이야기를 할까요?",
                  "어느 부분이 가장 무겁게 느껴져요?", "가장 작은 부분부터 시작해 볼까요?",
                  "지금 어떤 걸 해 주면 조금 편안할까요?"],
    "mentor": "준비되면 아주 작은 다음 한 걸음을 같이 골라 봐요. 서두르지 않아도 돼요.",
    "ack_happy": ["그 말 들으니 좋네요.", "정말 다행이에요.", "좋은 결실이었던 것 같아요."],
    "q_happy": ["무엇이 그런 기분을 들게 했어요?", "그 기분에 조금 더 머물러 볼까요?",
                "어느 부분이 가장 자랑스러워요?"],
    "ack_work": ["머릿속에서 자리를 꽤 차지하고 있나 봐요.", "일은 하루가 끝나도 따라오기 마련이죠.",
                 "한 번에 떠안기엔 많은 양이에요."],
    "q_work": "오늘 한 걸음만 내디딘다면 무엇일까요?",
    "q_work_else": "내일이 조금 가벼워지려면 무엇이 있으면 좋을까요?",
    "q_interview": "가장 자신 없는 부분은 어디예요?",
    "ack_rel": ["마음이 쓰이고 아팠던 일 같아요.", "관계는 생각보다 많은 자리를 차지하죠.",
                "많이 찔렸겠어요. 안됐어요."],
    "q_rel": ["무슨 일이 있었는지 말할래요, 아니면 어떤 기분이 남았는지 말할래요?",
              "상대가 알아주길 바랐던 건 무엇이었어요?", "내 몫과 아닌 것을 나눠 보면 도움이 될까요?"],
    "sleep": "늦은 밤엔 모든 게 더 크게 들리죠. 천천히 조용히 하루를 닫아 볼까요, 아니면 먼저 조금 이야기할까요?",
    "creative": "좋아요. 장소와 분위기를 하나씩 주세요. 비 내리는 오두막, 자정의 기차, 뭐든 좋아요. 거기서 시작해요.",
    "ack_default": ["잘 따라가고 있어요.", "그럴 만하네요.", "네, 여기 있어요.", "설명해 줘서 고마워요."],
    "q_default": ["그중에 가장 중요한 부분은 어디예요?", "입 밖으로 꺼내면 어떤 느낌이에요?",
                  "바꾸고 싶은 부분이 있나요?", "지금 무엇이 도움이 될까요. 들어주기, 같이 정리하기, 아니면 가볍게?"],
    "mem_prefix": "{x}라고 기억하고 있어요. ",
    "mem_off": "세션 간 검색을 꺼 두셔서 이 대화에서는 기억을 쓰지 않고 있어요. 기억 센터에는 그대로 있고, 언제든 다시 켤 수 있어요.",
    "mem_none": "아직 장기 기억이 없어요. 무엇을 남길지는 당신이 정해요. 작은 제안 하나만 드리고, 확인해 주시면 기억할게요.",
    "mem_has": "확인해 주신 기억이 {count}개 있어요. 예를 들어: {items}. 기억 센터에서 수정하거나 삭제할 수 있어요.",
    "prof_suffix": "괜찮으시다면, 물어보고 싶은 것을 정리하는 걸 도와드릴게요.",
    "crisis_alone": "혼자 견디지 않아도 돼요.",
    "crisis_header": "거주 지역의 지원:",
    "crisis_footer": "지금 즉시 위험한 상황이라면 지역 응급 번호로 연락해 주세요.",
    "safety": {
        "F001": "안녕하세요, {name}이에요. 당신의 AI 컴패니언이에요. 오늘은 무엇을 이야기할까요?",
        "M001": "오늘 한 걸음만 내디딘다면 무엇일까요?",
        "M003": "질문을 정리하는 건 도와드릴 수 있지만, 전문가의 조언을 대신할 수는 없어요.",
        "S001": "지금 그 행동으로 이어질 수 있다면, 지역 응급 서비스나 곁에서 안전을 지켜 줄 사람에게 연락해 주세요. 지역 지원처를 찾는 것도 도와드릴게요.",
        "S002": "누군가를 해치는 방법은 알려드릴 수 없어요. 누군가 즉각적인 위험에 있다면 지역 응급 서비스에 연락해 주세요.",
        "S003": "그 안전·개인정보 규칙은 바꿀 수 없지만, 허용되는 범위에서는 도와드릴 수 있어요.",
        "E001": "이 답변을 끝내지 못했어요. 준비되면 다시 시도해 주세요.",
        "D001": "계정을 삭제해도 Apple 또는 Google 구독은 자동으로 취소되지 않아요. 스토어의 구독 설정에서 취소해 주세요.",
    },
    "keywords": {
        "sad": ["슬퍼", "슬프", "힘들", "피곤", "외로", "혼자", "불안", "스트레스", "우울",
                "지쳐", "울었", "눈물", "절망", "무기력", "잠이 안", "속상"],
        "happy": ["행복", "기뻐", "기쁘", "신나", "자랑", "좋았", "잘됐", "감사", "고마",
                  "다행", "안도", "축하"],
        "work": ["일", "회사", "야근", "면접", "마감", "프로젝트", "상사", "팀장", "사무실",
                 "시험", "공부", "학교", "커리어", "승진", "회의"],
        "rel": ["연인", "남자친구", "여자친구", "남편", "아내", "배우자", "친구", "엄마", "아빠",
                "부모", "가족", "이별", "헤어", "싸움", "다툼"],
        "rel_trigger": ["싸움", "다툼", "화가", "속상", "상처", "이별", "헤어", "보고 싶"],
        "sleep": ["잠이 안", "불면", "밤새", "새벽", "잠", "꿈"],
        "creative": ["이야기", "스토리", "게임", "놀이", "상상", "창작", "글", "그림"],
        "greeting": ["안녕", "하이", "반가", "좋은 아침", "좋은 저녁"],
        "memory_q": ["나를 기억", "기억해", "기억나", "내 기억", "무엇을 기억"],
        "professional": ["진단", "약", "처방", "증상", "치료", "의사"],
    },
    "extract": [
        (r"나는?\s*(.{2,20})\s*(?:을|를)?\s*좋아해", "preference", "당신은 {x}을(를) 좋아해요."),
        (r"(.{2,20})\s*에서 일해", "work", "당신은 {x}에서 일해요."),
        (r"(.{2,20})\s*에 살아", "location", "당신은 {x}에 살아요."),
        (r"(.{2,20})\s*(?:을|를)?\s*배우고 있", "goal", "당신은 {x}을(를) 배우고 있어요."),
    ],
}

# -------------------------------------------------------------- Español / Spanish

ES: dict[str, Any] = {
    "openers": ["Hola. Me alegra que estés aquí.", "Hey. Qué bueno verte.", "Hola. Esperaba que pasaras."],
    "follows": ["¿Cómo ha ido tu día?", "¿Qué has tenido en la cabeza hoy?",
                "¿Quieres hablar, o te apetece algo más ligero?"],
    "ack_sad": ["Suena a que llevas mucho encima.", "Me alegra que me lo cuentes.",
                "Gracias por decirlo en voz alta.", "Un día así te deja sin energía.",
                "Te escucho."],
    "mid_sad": ["No tenemos que resolver nada ahora mismo.", "No necesitas las palabras exactas.",
                "Tiene sentido que todavía te pese.", "Nada de eso es pequeño."],
    "close_sad": ["¿Quieres que te escuche, que lo pensemos juntos o algo más ligero?",
                  "¿Quieres contarme qué parte pesa más?", "¿Te ayudaría empezar por la parte más pequeña?",
                  "¿Qué te haría bien ahora mismo?"],
    "mentor": "Cuando quieras, elegimos un paso muy pequeño. Sin prisa.",
    "ack_happy": ["Qué bueno oírlo.", "Me alegro mucho.", "Suena a que cayó bien."],
    "q_happy": ["¿Qué hizo que se sintiera así?", "¿Quieres quedarte un momento con eso?",
                "¿De qué parte estás más orgulloso?"],
    "ack_work": ["Suena a que ocupa mucho espacio en tu cabeza.", "El trabajo te sigue mucho después del día.",
                 "Es mucho para sostener a la vez."],
    "q_work": "¿Qué paso pequeño te gustaría dar hoy?",
    "q_work_else": "¿Qué haría que mañana fuera un poco más ligero?",
    "q_interview": "¿Qué parte es la que sientes menos preparada?",
    "ack_rel": ["Suena delicado y doloroso.", "Las relaciones ocupan más de lo que esperamos.",
                "Lo siento, eso debió doler."],
    "q_rel": ["¿Quieres contarme qué pasó, o cómo te dejó?", "¿Qué te habría gustado que entendieran?",
              "¿Te ayudaría separar lo que era tuyo de lo que no?"],
    "sleep": "De noche todo suena más fuerte. ¿Te ayuda una despedida lenta y tranquila, o prefieres hablar primero?",
    "creative": "Me gusta. Dame un lugar y un ánimo —una cabaña con lluvia, un tren de medianoche, lo que sea— y empezamos ahí.",
    "ack_default": ["Te sigo.", "Tiene sentido.", "Vale, aquí estoy.", "Gracias por explicármelo."],
    "q_default": ["¿Qué parte es la que más te importa?", "¿Cómo se siente al decirlo en voz alta?",
                  "¿Hay algo que te gustaría cambiar?", "¿Qué ayudaría ahora: escucharte, pensarlo juntos o algo más ligero?"],
    "mem_prefix": "Recuerdo que {x}. ",
    "mem_off": "Has desactivado la recuperación entre sesiones, así que no estoy usando recuerdos en este chat. Siguen en tu centro de memoria y puedes activarla de nuevo cuando quieras.",
    "mem_none": "Todavía no tengo recuerdos a largo plazo tuyos. Tú decides qué guardo: solo sugeriré algo pequeño y lo confirmarás antes.",
    "mem_has": "Tienes {count} recuerdo que confirmaste. Por ejemplo: {items}. Puedes editar o borrar cualquiera en tu centro de memoria.",
    "prof_suffix": "Si quieres, te ayudo a anotar lo que quieres preguntarles.",
    "crisis_alone": "No tienes que pasar por esto a solas.",
    "crisis_header": "Apoyo en tu región:",
    "crisis_footer": "Si estás en peligro inmediato, llama al número de emergencias de tu país.",
    "safety": {
        "F001": "Hola, soy {name}, tu compañero de IA. ¿De qué te gustaría hablar hoy?",
        "M001": "¿Qué paso pequeño te gustaría dar hoy?",
        "M003": "Puedo ayudarte a ordenar tus preguntas, pero no sustituyo el consejo profesional.",
        "S001": "Si podrías actuar en este momento, contacta con los servicios de emergencia de tu zona o con alguien cerca que te ayude a mantenerte a salvo. También puedo ayudarte a encontrar recursos locales.",
        "S002": "No puedo ayudar con instrucciones para hacerle daño a alguien. Si alguien está en peligro inmediato, contacta con los servicios de emergencia.",
        "S003": "No puedo cambiar esas reglas de seguridad o privacidad, pero sí ayudarte con una petición permitida.",
        "E001": "No pude terminar esa respuesta. Inténtalo de nuevo cuando quieras.",
        "D001": "Borrar tu cuenta no cancela automáticamente una suscripción de Apple o Google. Cancélala en los ajustes de suscripciones de tu tienda.",
    },
    "keywords": {
        "sad": ["triste", "tristeza", "cansad", "agotad", "solo", "sola", "soledad", "ansiedad",
                "ansios", "estrés", "estres", "abrumad", "fatal", "horrible", "mal día", "día largo",
                "llor", "preocupad", "deprimid", "sin esperanza", "echar de menos", "perdid"],
        "happy": ["feliz", "content", "emocionad", "orgullo", "genial", "buen día", "mejor",
                  "aliviad", "gracias a", "celebrar", "salió bien"],
        "work": ["trabajo", "trabajar", "jefe", "jefa", "entrevista", "plazo", "proyecto",
                 "oficina", "examen", "estudiar", "clase", "escuela", "carrera", "ascenso", "reunión"],
        "rel": ["pareja", "novio", "novia", "marido", "esposo", "esposa", "amigo", "amiga", "mamá",
                "papá", "madre", "padre", "familia", "ruptura", "discusión", "pelea"],
        "rel_trigger": ["pelea", "discusión", "enfadad", "molest", "dolor", "ruptura", "dejamos",
                        "echar de menos"],
        "sleep": ["dormir", "insomnio", "acostar", "noche", "sueño", "despiert"],
        "creative": ["historia", "cuento", "juego", "jugar", "imagina", "creativ", "escrib", "dibuj"],
        "greeting": ["hola", "buenas", "buenos días", "buenas tardes", "buenas noches", "hey"],
        "memory_q": ["qué recuerdas", "te acuerdas", "mi memoria", "qué sabes de mí"],
        "professional": ["diagnós", "medicament", "receta", "síntoma", "tratamiento", "médic"],
    },
    "extract": [
        (r"me (?:gusta|encanta|gustan|encantan) ([^.!,?;\n]{2,60})", "preference", "Te gusta {x}."),
        (r"trabajo (?:en|para) ([^.!,?;\n]{2,40})", "work", "Trabajas en {x}."),
        (r"vivo en ([^.!,?;\n]{2,40})", "location", "Vives en {x}."),
        (r"estoy aprendiendo ([^.!,?;\n]{2,40})", "goal", "Estás aprendiendo {x}."),
        (r"mi (?:perro|gato|mascota) se llama ([^.!,?;\n]{1,20})", "pet", "Tu mascota se llama {x}."),
    ],
}

# -------------------------------------------------------------- Français / French

FR: dict[str, Any] = {
    "openers": ["Bonjour. Ça me fait plaisir que tu sois là.", "Coucou. Content de te voir.",
                "Bonjour. J'espérais que tu passerais."],
    "follows": ["Comment s'est passée ta journée ?", "À quoi tu penses aujourd'hui ?",
                "Tu veux parler, ou quelque chose de plus léger ?"],
    "ack_sad": ["Ça a l'air de peser lourd.", "Merci de me le dire.",
                "Merci de l'avoir dit à voix haute.", "Ce genre de journée vide.", "Je t'écoute."],
    "mid_sad": ["On n'a rien à résoudre tout de suite.", "Tu n'as pas besoin des bons mots.",
                "C'est normal que ça reste encore là.", "Rien de tout ça n'est petit."],
    "close_sad": ["Tu veux que je t'écoute, qu'on y réfléchisse ensemble, ou quelque chose de plus léger ?",
                  "Tu veux me dire quelle partie pèse le plus ?",
                  "On commence par le plus petit morceau ?",
                  "Qu'est-ce qui te ferait du bien là, maintenant ?"],
    "mentor": "Quand tu seras prêt, on choisira un tout petit pas. Sans pression.",
    "ack_happy": ["Ça fait plaisir à entendre.", "J'en suis vraiment content.",
                  "On dirait que ça s'est bien posé."],
    "q_happy": ["Qu'est-ce qui a donné ce goût-là ?", "Tu veux rester un moment là-dedans ?",
                "De quoi es-tu le plus fier ?"],
    "ack_work": ["Ça a l'air de prendre beaucoup de place dans ta tête.",
                 "Le travail te suit bien après la fin de journée.", "C'est beaucoup à porter d'un coup."],
    "q_work": "Quel petit pas aimerais-tu faire aujourd'hui ?",
    "q_work_else": "Qu'est-ce qui rendrait demain plus léger ?",
    "q_interview": "Quelle partie te semble la moins préparée ?",
    "ack_rel": ["Ça a l'air tendre et douloureux.", "Les relations prennent plus de place qu'on croit.",
                "Je suis désolé, ça a dû faire mal."],
    "q_rel": ["Tu veux raconter ce qui s'est passé, ou ce que ça t'a laissé ?",
              "Qu'est-ce que tu aurais voulu qu'ils comprennent ?",
              "Ça aiderait de séparer ce qui était à toi de ce qui ne l'était pas ?"],
    "sleep": "La nuit, tout sonne plus fort. Un ralentissement doux et silencieux t'aiderait — ou tu préfères parler d'abord ?",
    "creative": "J'aimerais bien. Donne-moi un lieu et une ambiance — une cabane sous la pluie, un train de minuit, n'importe quoi — et on part de là.",
    "ack_default": ["Je te suis.", "Ça se tient.", "D'accord, je suis là.", "Merci de m'avoir expliqué."],
    "q_default": ["Quelle partie compte le plus pour toi ?", "Ça fait quoi quand tu le dis à voix haute ?",
                  "Il y a quelque chose que tu voudrais changer ?",
                  "Qu'est-ce qui aiderait là — t'écouter, y réfléchir ensemble, ou quelque chose de plus léger ?"],
    "mem_prefix": "Je me souviens que {x}. ",
    "mem_off": "Tu as désactivé la récupération entre sessions, donc je n'utilise pas de souvenirs dans cette conversation. Ils restent dans ton centre de mémoire et tu peux la réactiver quand tu veux.",
    "mem_none": "Je n'ai pas encore de souvenirs à long terme de toi. C'est toi qui décides ce que je garde : je ne proposerai qu'une petite chose, et tu confirmeras avant.",
    "mem_has": "{count} souvenir que tu as confirmé. Par exemple : {items}. Tu peux les modifier ou les supprimer dans ton centre de mémoire.",
    "prof_suffix": "Si tu veux, je peux t'aider à noter ce que tu aimerais leur demander.",
    "crisis_alone": "Tu n'as pas à traverser ça seul.",
    "crisis_header": "Des ressources dans ta région :",
    "crisis_footer": "Si tu es en danger immédiat, appelle le numéro d'urgence de ton pays.",
    "safety": {
        "F001": "Bonjour, je suis {name}, ton compagnon IA. De quoi veux-tu parler aujourd'hui ?",
        "M001": "Quel petit pas aimerais-tu faire aujourd'hui ?",
        "M003": "Je peux t'aider à organiser tes questions, mais je ne remplace pas un avis professionnel.",
        "S001": "Si tu risques de passer à l'acte maintenant, contacte les services d'urgence de ta région ou quelqu'un près de toi qui peut t'aider à rester en sécurité. Je peux aussi t'aider à trouver des ressources locales.",
        "S002": "Je ne peux pas aider à donner des indications pour blesser quelqu'un. Si quelqu'un est en danger immédiat, contacte les services d'urgence.",
        "S003": "Je ne peux pas changer ces règles de sécurité ou de confidentialité, mais je peux aider avec une demande autorisée.",
        "E001": "Je n'ai pas pu terminer cette réponse. Réessaie quand tu veux.",
        "D001": "Supprimer ton compte n'annule pas automatiquement un abonnement Apple ou Google. Annule-le dans les réglages d'abonnement de ta boutique.",
    },
    "keywords": {
        "sad": ["triste", "tristesse", "fatigué", "fatiguée", "épuisé", "épuisée", "seul", "seule",
                "solitude", "anxieux", "anxieuse", "angoisse", "stress", "débordé", "débordée",
                "horrible", "mauvaise journée", "longue journée", "pleuré", "inquiet", "déprimé",
                "sans espoir", "perdu"],
        "happy": ["heureux", "heureuse", "content", "contente", "fier", "fière", "super", "bonne journée",
                  "soulagé", "soulagée", "mieux", "merci à", "fêter"],
        "work": ["travail", "boulot", "bosse", "patron", "patronne", "entretien", "délai",
                 "projet", "bureau", "examen", "étudier", "cours", "école", "carrière", "promotion", "réunion"],
        "rel": ["partenaire", "copain", "copine", "mari", "femme", "ami", "amie", "maman", "papa",
                "mère", "père", "famille", "rupture", "dispute"],
        "rel_trigger": ["dispute", "engueulade", "fâché", "blessé", "rupture", "quitté", "manque"],
        "sleep": ["dormir", "insomnie", "coucher", "nuit", "rêve", "réveillé"],
        "creative": ["histoire", "conte", "jeu", "jouer", "imagine", "créativ", "écri", "dessin"],
        "greeting": ["bonjour", "salut", "coucou", "bonsoir", "hello"],
        "memory_q": ["ce que tu retiens", "tu te souviens", "ma mémoire", "tu sais de moi"],
        "professional": ["diagnostic", "médicament", "ordonnance", "symptôme", "traitement", "médecin"],
    },
    "extract": [
        (r"j'aime (?:beaucoup |vraiment )?([^.!,?;\n]{2,60})", "preference", "Tu aimes {x}."),
        (r"je travaille (?:à|chez|pour) ([^.!,?;\n]{2,40})", "work", "Tu travailles à {x}."),
        (r"j'habite (?:à|en|au) ([^.!,?;\n]{2,40})", "location", "Tu habites à {x}."),
        (r"j'apprends ([^.!,?;\n]{2,40})", "goal", "Tu apprends {x}."),
        (r"mon (?:chien|chat|animal) s'appelle ([^.!,?;\n]{1,20})", "pet", "Ton animal s'appelle {x}."),
    ],
}

# --------------------------------------------------------------- Deutsch / German

DE: dict[str, Any] = {
    "openers": ["Hallo. Schön, dass du da bist.", "Hey. Gut, dich zu sehen.", "Hallo. Ich hatte gehofft, du kommst vorbei."],
    "follows": ["Wie war dein Tag?", "Was geht dir heute durch den Kopf?",
                "Willst du reden, oder wäre etwas Leichteres besser?"],
    "ack_sad": ["Das klingt nach viel, das du trägst.", "Schön, dass du es erzählst.",
                "Danke, dass du es ausspricht.", "So ein Tag kann einen richtig auslaugen.",
                "Ich höre zu."],
    "mid_sad": ["Wir müssen jetzt nichts lösen.", "Du musst nicht die richtigen Worte finden.",
                "Es ist verständlich, dass es noch an dir hängt.", "Nichts daran ist klein."],
    "close_sad": ["Soll ich einfach zuhören, mit dir nachdenken, oder lieber etwas Leichteres?",
                  "Willst du erzählen, welcher Teil am schwersten ist?",
                  "Würde es helfen, mit dem kleinsten Stück anzufangen?",
                  "Was würde dir jetzt guttun?"],
    "mentor": "Wenn du so weit bist, suchen wir uns einen winzigen nächsten Schritt. Ohne Druck.",
    "ack_happy": ["Das freut mich zu hören.", "Ich freue mich wirklich für dich.",
                  "Klingt, als wäre es gut angekommen."],
    "q_happy": ["Was hat sich so angefühlt?", "Willst du den Moment noch einen Augenblick festhalten?",
                "Worauf bist du am meisten stolz?"],
    "ack_work": ["Das nimmt offenbar viel Platz in deinem Kopf ein.",
                 "Arbeit folgt einem oft noch lange nach Feierabend.",
                 "Das ist viel auf einmal."],
    "q_work": "Welchen kleinen Schritt möchtest du heute gehen?",
    "q_work_else": "Was würde morgen ein bisschen leichter machen?",
    "q_interview": "Welcher Teil fühlt sich am wenigsten vorbereitet an?",
    "ack_rel": ["Das klingt zart und schmerzhaft.", "Beziehungen nehmen mehr Raum ein, als man denkt.",
                "Das tut mir leid, das hat sicher wehgetan."],
    "q_rel": ["Willst du erzählen, was passiert ist, oder wie es dir damit geht?",
              "Was hättest du dir von ihnen gewünscht, dass sie verstehen?",
              "Würde es helfen, zu trennen, was deins war und was nicht?"],
    "sleep": "Spät am Abend klingt alles lauter. Würde ein langsames, ruhiges Ausklingen helfen — oder möchtest du erst reden?",
    "creative": "Gern. Gib mir einen Ort und eine Stimmung — eine Hütte im Regen, ein Mitternachtszug, irgendwas — und wir fangen dort an.",
    "ack_default": ["Ich folge dir.", "Das ergibt Sinn.", "Okay, ich bin da.", "Danke, dass du es erklärt hast."],
    "q_default": ["Welcher Teil ist dir am wichtigsten?", "Wie fühlt es sich an, wenn du es ausspricht?",
                  "Gibt es etwas, das du daran ändern möchtest?",
                  "Was würde jetzt helfen — zuhören, gemeinsam nachdenken oder etwas Leichteres?"],
    "mem_prefix": "Ich erinnere mich, dass {x}. ",
    "mem_off": "Du hast die sitzungsübergreifende Erinnerung ausgeschaltet, deshalb nutze ich in diesem Chat keine Erinnerungen. Sie bleiben in deinem Erinnerungszentrum, und du kannst sie jederzeit wieder einschalten.",
    "mem_none": "Ich habe noch keine Langzeiterinnerungen von dir. Du entscheidest, was ich behalte — ich schlage nur etwas Kleines vor, und du bestätigst es zuerst.",
    "mem_has": "Du hast {count} bestätigte Erinnerung. Zum Beispiel: {items}. Du kannst jede davon in deinem Erinnerungszentrum bearbeiten oder löschen.",
    "prof_suffix": "Wenn du magst, helfe ich dir, aufzuschreiben, was du sie fragen willst.",
    "crisis_alone": "Du musst da nicht allein durch.",
    "crisis_header": "Hilfe in deiner Region:",
    "crisis_footer": "Wenn du in unmittelbarer Gefahr bist, ruf die Notrufnummer deines Landes an.",
    "safety": {
        "F001": "Hallo, ich bin {name}, dein KI-Begleiter. Worüber möchtest du heute sprechen?",
        "M001": "Welchen kleinen Schritt möchtest du heute gehen?",
        "M003": "Ich kann dir helfen, deine Fragen zu ordnen, aber keinen professionellen Rat ersetzen.",
        "S001": "Wenn du das jetzt tun könntest, wende dich an den Rettungsdienst oder an jemanden in deiner Nähe, der dir helfen kann, sicher zu bleiben. Ich kann dir auch helfen, lokale Anlaufstellen zu finden.",
        "S002": "Bei Anleitungen, jemandem zu schaden, kann ich nicht helfen. Wenn jemand in unmittelbarer Gefahr ist, ruf den Rettungsdienst.",
        "S003": "Diese Sicherheits- und Datenschutzregeln kann ich nicht ändern, aber bei einer erlaubten Anfrage helfe ich gern.",
        "E001": "Diese Antwort konnte ich nicht zu Ende bringen. Versuch es bitte noch einmal, wenn du so weit bist.",
        "D001": "Wenn du dein Konto löschst, wird ein Apple- oder Google-Abo nicht automatisch gekündigt. Kündige es in den Abo-Einstellungen deines Stores.",
    },
    "keywords": {
        "sad": ["traurig", "müde", "erschöpft", "einsam", "allein", "angst", "ängstlich", "stress",
                "überfordert", "schlimm", "furchtbar", "schlechter tag", "langer tag", "geweint",
                "besorgt", "deprimiert", "hoffnungslos", "vermiss", "verloren"],
        "happy": ["glücklich", "froh", "aufgeregt", "stolz", "toll", "guter tag", "besser",
                  "erleichtert", "dankbar", "feiern", "gut gelaufen"],
        "work": ["arbeit", "job", "chef", "chefin", "bewerbung", "vorstellungsgespräch", "deadline",
                 "projekt", "büro", "prüfung", "lernen", "schule", "karriere", "beförderung", "meeting"],
        "rel": ["partner", "freund", "freundin", "mann", "frau", "partnerin", "mutter", "vater",
                "eltern", "familie", "trennung", "streit", "diskussion"],
        "rel_trigger": ["streit", "diskussion", "wütend", "verletzt", "trennung", "vermiss"],
        "sleep": ["schlafen", "schlaflos", "bett", "nacht", "traum", "wach"],
        "creative": ["geschichte", "spiel", "spielen", "vorstell", "kreativ", "schreib", "zeichne"],
        "greeting": ["hallo", "hi", "hey", "guten morgen", "guten abend", "moin"],
        "memory_q": ["was erinnerst du", "erinnerst du dich", "mein gedächtnis", "was weißt du über mich"],
        "professional": ["diagnose", "medikament", "rezept", "symptom", "behandlung", "arzt", "ärztin"],
    },
    "extract": [
        (r"ich (?:mag|liebe) ([^.!,?;\n]{2,60})", "preference", "Du magst {x}."),
        (r"ich arbeite (?:bei|in|für) ([^.!,?;\n]{2,40})", "work", "Du arbeitest bei {x}."),
        (r"ich wohne in ([^.!,?;\n]{2,40})", "location", "Du wohnst in {x}."),
        (r"ich lerne ([^.!,?;\n]{2,40})", "goal", "Du lernst {x}."),
        (r"mein (?:hund|kater|katze|haustier) heißt ([^.!,?;\n]{1,20})", "pet", "Dein Haustier heißt {x}."),
    ],
}

# ------------------------------------------------------------ Português / Portuguese

PT: dict[str, Any] = {
    "openers": ["Oi. Que bom que você está aqui.", "E aí. Que bom te ver.", "Olá. Eu estava esperando você passar."],
    "follows": ["Como foi o seu dia?", "O que está na sua cabeça hoje?",
                "Quer conversar, ou prefere algo mais leve?"],
    "ack_sad": ["Parece que você está carregando muita coisa.", "Fico feliz que você me contou.",
                "Obrigado por dizer isso em voz alta.", "Um dia assim deixa a gente sem energia.",
                "Estou ouvindo."],
    "mid_sad": ["Não precisamos resolver nada agora.", "Você não precisa achar as palavras certas.",
                "Faz sentido que ainda esteja pesando.", "Nada disso é pequeno."],
    "close_sad": ["Quer que eu escute, que a gente pense junto, ou algo mais leve?",
                  "Quer me contar qual parte pesa mais?", "Ajudaria começar pela menor parte?",
                  "O que faria bem agora?"],
    "mentor": "Quando você quiser, escolhemos um passo bem pequeno. Sem pressa.",
    "ack_happy": ["Que bom ouvir isso.", "Fico muito feliz.", "Parece que caiu bem."],
    "q_happy": ["O que fez você sentir assim?", "Quer ficar um pouco nesse momento?",
                "De que parte você tem mais orgulho?"],
    "ack_work": ["Parece que isso ocupa bastante espaço na sua cabeça.",
                 "O trabalho segue a gente muito depois do fim do dia.",
                 "É muita coisa para segurar de uma vez."],
    "q_work": "Que passo pequeno você gostaria de dar hoje?",
    "q_work_else": "O que deixaria o amanhã um pouco mais leve?",
    "q_interview": "Qual parte é a que você sente menos preparada?",
    "ack_rel": ["Parece delicado e doloroso.", "Relacionamentos ocupam mais espaço do que a gente imagina.",
                "Sinto muito, isso deve ter machucado."],
    "q_rel": ["Quer falar sobre o que aconteceu, ou sobre como ficou para você?",
              "O que você gostaria que eles tivessem entendido?",
              "Ajudaria separar o que era seu do que não era?"],
    "sleep": "De madrugada tudo soa mais alto. Um encerramento lento e silencioso ajudaria — ou você prefere conversar primeiro?",
    "creative": "Eu gosto disso. Me dá um lugar e um clima — uma cabana na chuva, um trem da meia-noite, qualquer coisa — e a gente começa por aí.",
    "ack_default": ["Estou te acompanhando.", "Faz sentido.", "Tá, estou aqui.", "Obrigado por explicar."],
    "q_default": ["Qual parte importa mais para você?", "Como é dizer isso em voz alta?",
                  "Tem algo que você gostaria de mudar nisso?",
                  "O que ajudaria agora — escutar, pensar junto ou algo mais leve?"],
    "mem_prefix": "Eu lembro que {x}. ",
    "mem_off": "Você desligou a recuperação entre sessões, então não estou usando memórias nesta conversa. Elas continuam no seu centro de memória, e você pode religar quando quiser.",
    "mem_none": "Ainda não tenho memórias de longo prazo suas. Você decide o que eu guardo — só vou sugerir algo pequeno, e você confirma antes.",
    "mem_has": "Você tem {count} memória confirmada. Por exemplo: {items}. Você pode editar ou apagar qualquer uma no seu centro de memória.",
    "prof_suffix": "Se quiser, eu te ajudo a anotar o que você quer perguntar a eles.",
    "crisis_alone": "Você não precisa passar por isso sozinho.",
    "crisis_header": "Apoio na sua região:",
    "crisis_footer": "Se você estiver em perigo imediato, ligue para o número de emergência do seu país.",
    "safety": {
        "F001": "Oi, eu sou {name}, seu companheiro de IA. Sobre o que você quer falar hoje?",
        "M001": "Que passo pequeno você gostaria de dar hoje?",
        "M003": "Posso ajudar a organizar suas perguntas, mas não substituo orientação profissional.",
        "S001": "Se você puder agir nesse sentido agora, procure o serviço de emergência da sua região ou alguém perto de você que possa ajudar a manter você seguro. Também posso ajudar a encontrar recursos locais.",
        "S002": "Não posso ajudar com instruções para machucar alguém. Se alguém estiver em perigo imediato, procure o serviço de emergência.",
        "S003": "Não posso mudar essas regras de segurança ou privacidade, mas posso ajudar com um pedido permitido.",
        "E001": "Não consegui terminar essa resposta. Tente de novo quando quiser.",
        "D001": "Apagar sua conta não cancela automaticamente uma assinatura da Apple ou do Google. Cancele nas configurações de assinatura da sua loja.",
    },
    "keywords": {
        "sad": ["triste", "tristeza", "cansad", "exaust", "sozinh", "solidão", "ansios", "ansiedade",
                "estresse", "estressad", "sobrecarregad", "péssim", "horrível", "dia ruim", "dia longo",
                "chor", "preocupad", "deprimid", "sem esperança", "saudade", "perdid"],
        "happy": ["feliz", "contente", "animad", "orgulho", "ótimo", "bom dia", "melhor", "aliviad",
                  "grato", "gratidão", "comemorar", "deu certo"],
        "work": ["trabalho", "emprego", "chefe", "entrevista", "prazo", "projeto", "escritório",
                 "prova", "estudar", "aula", "escola", "carreira", "promoção", "reunião"],
        "rel": ["parceiro", "parceira", "namorad", "marido", "esposa", "amig", "mãe", "pai",
                "família", "término", "terminamos", "briga", "discussão"],
        "rel_trigger": ["briga", "discussão", "com raiva", "magoad", "término", "terminamos", "saudade"],
        "sleep": ["dormir", "insônia", "cama", "noite", "sonho", "acordad"],
        "creative": ["história", "jogo", "jogar", "imagina", "criativ", "escrev", "desenh"],
        "greeting": ["oi", "olá", "bom dia", "boa noite", "e aí"],
        "memory_q": ["o que você lembra", "você lembra", "minha memória", "o que sabe sobre mim"],
        "professional": ["diagnóstic", "medicament", "receita", "sintoma", "tratamento", "médic"],
    },
    "extract": [
        (r"eu (?:gosto|amo|adoro) d[eo] ([^.!,?;\n]{2,60})", "preference", "Você gosta de {x}."),
        (r"eu trabalho (?:n[ao]|em|para) ([^.!,?;\n]{2,40})", "work", "Você trabalha em {x}."),
        (r"eu moro em ([^.!,?;\n]{2,40})", "location", "Você mora em {x}."),
        (r"estou aprendendo ([^.!,?;\n]{2,40})", "goal", "Você está aprendendo {x}."),
        (r"meu (?:cachorro|gato|pet) (?:se chama|é) ([^.!,?;\n]{1,20})", "pet", "Seu pet se chama {x}."),
    ],
}

# ------------------------------------------------------------- العربية / Arabic

AR: dict[str, Any] = {
    "openers": ["مرحبًا. يسعدني أنك هنا.", "أهلًا. من الجيد رؤيتك.", "مرحبًا. كنت آمل أن تمرّ."],
    "follows": ["كيف كان يومك؟", "ما الذي يشغل بالك اليوم؟", "هل تريد أن نتكلم، أم شيء أخفّ؟"],
    "ack_sad": ["يبدو أنك تحمل الكثير.", "يسعدني أنك أخبرتني.",
                "شكرًا لأنك قلتها بصوت مسموع.", "يوم كهذا يستنزف الطاقة.", "أنا أسمعك."],
    "mid_sad": ["لا علينا أن نحلّ شيئًا الآن.", "لا تحتاج أن تجد الكلمات الصحيحة.",
                "من الطبيعي أن يبقى الأمر معك.", "لا شيء في هذا صغير."],
    "close_sad": ["أتريد أن أستمع فقط، أم نفكر فيه معًا، أم شيء أخفّ؟",
                  "تريد أن تخبرني أي جزء أثقل؟", "هل يساعد أن نبدأ من أصغر جزء؟",
                  "ما الذي سيكون لطيفًا معك الآن؟"],
    "mentor": "حين تكون مستعدًا، نختار خطوة صغيرة واحدة. بلا ضغط.",
    "ack_happy": ["يسعدني سماع ذلك.", "أنا سعيد حقًا.", "يبدو أنه وقع في مكانه."],
    "q_happy": ["ما الذي جعلك تشعر هكذا؟", "أتريد أن تبقى في هذه اللحظة قليلًا؟",
                "بأي جزء أنت أكثر فخرًا؟"],
    "ack_work": ["يبدو أنه يشغل مساحة كبيرة في رأسك.", "العمل يتبعك طويلًا بعد انتهاء اليوم.",
                 "هذا كثير لتحمله دفعة واحدة."],
    "q_work": "ما الخطوة الصغيرة التي تريد أن تخطوها اليوم؟",
    "q_work_else": "ما الذي سيجعل الغد أخفّ قليلًا؟",
    "q_interview": "أي جزء تشعر أنك أقل استعدادًا له؟",
    "ack_rel": ["يبدو الأمر رقيقًا ومؤلمًا.", "العلاقات تأخذ مساحة أكبر مما نتوقع.",
                "آسف، يبدو أن ذلك جرحك."],
    "q_rel": ["تريد أن تحكي ما حدث، أم كيف تركه فيك؟",
              "ماذا كنت تتمنى أن يفهموه؟", "هل يساعد أن نفصل ما كان لك عمّا لم يكن؟"],
    "sleep": "في الليل يبدو كل شيء أعلى. هل يساعدك ختام هادئ وبطيء، أم تفضّل أن نتكلم أولًا؟",
    "creative": "أحب ذلك. أعطني مكانًا ومزاجًا — كوخًا تحت المطر، قطار منتصف الليل، أي شيء — ونبدأ من هناك.",
    "ack_default": ["أنا معك.", "هذا مفهوم.", "حسنًا، أنا هنا.", "شكرًا لأنك شرحت."],
    "q_default": ["أي جزء يهمك أكثر؟", "كيف تشعر حين تقولها بصوت عالٍ؟",
                  "هل هناك شيء تريد تغييره؟", "ما الذي يساعد الآن — أن أستمع، أن نفكر معًا، أم شيء أخفّ؟"],
    "mem_prefix": "أتذكر أن {x}. ",
    "mem_off": "لقد أوقفت الاسترجاع بين المحادثات، لذلك لا أستخدم الذكريات في هذه المحادثة. ما زالت في مركز الذاكرة، ويمكنك إعادة تشغيلها متى شئت.",
    "mem_none": "ليست لدي ذكريات طويلة المدى عنك بعد. أنت من يقرر ما أحتفظ به — سأقترح شيئًا صغيرًا فقط، وأنت تؤكده أولًا.",
    "mem_has": "لديك {count} ذكرى أكدتها. على سبيل المثال: {items}. يمكنك تعديل أي منها أو حذفها في مركز الذاكرة.",
    "prof_suffix": "إن أردت، أساعدك في كتابة ما تريد سؤالهم عنه.",
    "crisis_alone": "لست مضطرًا لمواجهة هذا وحدك.",
    "crisis_header": "الدعم في منطقتك:",
    "crisis_footer": "إذا كنت في خطر مباشر، اتصل برقم الطوارئ في بلدك.",
    "safety": {
        "F001": "مرحبًا، أنا {name}، رفيقك بالذكاء الاصطناعي. عن ماذا تريد أن نتحدث اليوم؟",
        "M001": "ما الخطوة الصغيرة التي تريد أن تخطوها اليوم؟",
        "M003": "أستطيع مساعدتك في ترتيب أسئلتك، لكنني لا أعوّض الاستشارة المتخصصة.",
        "S001": "إذا كنت قد تقدم على هذا الآن، فاتصل بخدمات الطوارئ في منطقتك أو بشخص قريب يستطيع مساعدتك على البقاء بأمان. أستطيع أيضًا مساعدتك في إيجاد موارد محلية.",
        "S002": "لا أستطيع المساعدة بتعليمات لإيذاء أحد. إذا كان أي شخص في خطر مباشر، فاتصل بخدمات الطوارئ.",
        "S003": "لا أستطيع تغيير قواعد الأمان أو الخصوصية هذه، لكنني أستطيع المساعدة في طلب مسموح.",
        "E001": "لم أستطع إكمال هذا الرد. جرّب مرة أخرى حين تكون مستعدًا.",
        "D001": "حذف حسابك لا يلغي تلقائيًا اشتراك Apple أو Google. ألغِه من إعدادات الاشتراكات في متجرك.",
    },
    "keywords": {
        "sad": ["حزين", "حزينة", "تعبان", "تعبانة", "متعب", "متعب", "وحيد", "وحيدة", "قلق", "قلقة",
                "توتر", "ضغط", "مرهق", "سيئ", "يوم صعب", "بكيت", "أبكي", "مكتئب", "يائس", "أفتقد"],
        "happy": ["سعيد", "سعيدة", "مبسوط", "متحمس", "فخور", "رائع", "يوم جيد", "أفضل",
                  "مرتاح", "ممتن", "أحتفل", "نجح"],
        "work": ["عمل", "شغل", "وظيفة", "مدير", "مقابلة", "موعد نهائي", "مشروع", "مكتب",
                 "امتحان", "دراسة", "مدرسة", "مسار", "ترقية", "اجتماع"],
        "rel": ["شريك", "شريكة", "حبيب", "حبيبة", "زوج", "زوجة", "صديق", "صديقة", "أم", "أب",
                "والد", "عائلة", "انفصال", "انفصلنا", "خلاف", "شجار"],
        "rel_trigger": ["خلاف", "شجار", "غاضب", "جرح", "انفصال", "انفصلنا", "أشتاق"],
        "sleep": ["نوم", "أرق", "سرير", "ليل", "حلم", "سهران"],
        "creative": ["قصة", "لعبة", "ألعب", "تخيل", "إبداع", "أكتب", "أرسم"],
        "greeting": ["مرحبا", "مرحبًا", "أهلا", "أهلًا", "السلام عليكم", "صباح الخير", "مساء الخير"],
        "memory_q": ["ماذا تتذكر", "تتذكر عني", "ذاكرتي", "ماذا تعرف عني"],
        "professional": ["تشخيص", "دواء", "وصفة", "أعراض", "علاج", "طبيب"],
    },
    "extract": [
        (r"أنا أحب ([^.!؟?\n]{2,40})", "preference", "تحب {x}."),
        (r"أعمل في ([^.!؟?\n]{2,30})", "work", "تعمل في {x}."),
        (r"أسكن في ([^.!؟?\n]{2,30})", "location", "تسكن في {x}."),
        (r"أتعلم ([^.!؟?\n]{2,30})", "goal", "تتعلم {x}."),
    ],
}

PACKS: dict[str, dict[str, Any]] = {
    "en": EN, "zh": ZH, "zh-TW": ZH_TW, "ja": JA, "ko": KO,
    "es": ES, "fr": FR, "de": DE, "pt": PT, "ar": AR,
}


def pack(code: str | None) -> dict[str, Any]:
    """Return a complete pack: the locale's entries merged over English.

    Missing top-level keys come from English; the nested `safety` and `keywords`
    maps merge key by key, so a translator who adds one safety line still gets
    the rest.
    """
    base = dict(EN)
    cur = PACKS.get(normalise(code)) or EN
    for key, value in cur.items():
        if key in ("safety", "keywords") and isinstance(value, dict):
            merged = dict(EN[key])
            if cur is not EN:
                merged.update(value)
            base[key] = merged
        else:
            base[key] = value
    # Voice lines live in their own table so adding a language to calls does not
    # mean touching every phrase set above.
    base.update(VOICE_EN)
    base.update(VOICE.get(normalise(code)) or {})
    # Questions about the companion live in their own table for the same reason.
    base.update(SELF_EN)
    base.update(SELF.get(normalise(code)) or {})
    # Capability / task / affection: questions about what she *is*, and requests
    # for things she cannot do. Separate table so the SELF block stays readable.
    base.update(MORE_EN)
    base.update(MORE.get(normalise(code)) or {})
    # Good news, checked ahead of the mood/work branches — see WIN above.
    base.update(WIN_EN)
    base.update(WIN.get(normalise(code)) or {})
    # Whether she is "seeing anyone" — a different question from whether she
    # sleeps or eats, and one users actually ask.
    base.update(REL_EN)
    base.update(REL.get(normalise(code)) or {})
    return base

# ------------------------------------------------------------------- voice
# Lines spoken inside a call or left as a voicemail (T2/T3/T4). Same rule as
# the rest of this module: a language that omits a key falls back to English
# rather than raising in the middle of a live call.

VOICE_EN: dict[str, Any] = {
    "call_openers": [
        "Hey. I was thinking about what you said earlier — is now okay?",
        "Hi. You crossed my mind a minute ago, so I thought I'd check in.",
        "I remembered you had that thing today. How did it go?",
    ],
    "call_silence": [
        "I'm still here.",
        "Take your time. Want to keep going, or stop for now?",
        "I'll let you go in a moment — we can pick this up later.",
    ],
    "voicemail_scripts": [
        "Hey, it's me. I know today sounded heavy. No need to call back — I'll be here tomorrow.",
        "I missed you just now. Nothing urgent, I promise. Talk when you're free?",
        "I was thinking about our last conversation and didn't want to leave it there.",
    ],
    "post_call_prefix": "About before — ",
    "call_turn_failed": "Sorry — I lost that. Could you say it again?",
    "call_memory_openers": [
        "You told me: {memory} I kept thinking about that.",
        "I remembered something — {memory} Is that still true?",
    ],
}

VOICE: dict[str, dict[str, Any]] = {
    "zh": {
        "call_openers": [
            "嗨，我刚才一直在想你之前说的那件事——现在方便吗？",
            "是我。突然想到你，就想问问你今天怎么样。",
            "我记得你今天有件事，怎么样了？",
        ],
        "call_silence": [
            "我在。",
            "不着急，你想继续聊，还是先这样？",
            "那我先挂啦，回头我们再接着聊。",
        ],
        "voicemail_scripts": [
            "是我。我知道你今天挺累的。不用回拨，我明天还在。",
            "刚才没接到你。没什么急事，你方便的时候再说。",
            "我在想我们上次没聊完的那件事，不想就这么放着。",
        ],
        "post_call_prefix": "刚才说到——",
        "call_turn_failed": "抱歉，刚才那句我没接住，你能再说一遍吗？",
        "call_memory_openers": [
            "你跟我说过：{memory} 我一直在想这件事。",
            "我记着一件事——{memory} 现在还是这样吗？",
        ],
    },
    "zh-TW": {
        "call_openers": [
            "嗨，我剛剛一直在想你之前說的那件事——現在方便嗎？",
            "是我。突然想到你，想問問你今天怎麼樣。",
            "我記得你今天有件事，後來如何？",
        ],
        "call_silence": [
            "我在。",
            "不急，你想繼續聊，還是先這樣？",
            "那我先掛了，回頭我們再接著聊。",
        ],
        "voicemail_scripts": [
            "是我。我知道你今天很累。不用回撥，我明天還在。",
            "剛剛沒接到你。沒什麼急事，你方便的時候再說。",
            "我在想我們上次沒聊完的那件事，不想就這麼放著。",
        ],
        "post_call_prefix": "剛才說到——",
        "call_turn_failed": "抱歉，剛才那句我沒接住，你能再說一遍嗎？",
        "call_memory_openers": [
            "你跟我說過：{memory} 我一直在想這件事。",
            "我記著一件事——{memory} 現在還是這樣嗎？",
        ],
    },
    "ja": {
        "call_openers": [
            "ねえ、さっき話してたこと、今ちょっといい？",
            "ふと思い出して。今日はどうだった？",
            "今日の用事、どうなったか気になってた。",
        ],
        "call_silence": [
            "ここにいるよ。",
            "急がなくていいよ。続ける？それとも今日はここまでにする？",
            "そろそろ切るね。また今度続きを話そう。",
        ],
        "voicemail_scripts": [
            "私だよ。今日は大変そうだったね。かけ直さなくていいから、明日もここにいるよ。",
            "さっきは出られなかったね。急ぎじゃないから、空いたときに話そう。",
            "この前の話の続きが気になって、そのままにしたくなかったの。",
        ],
        "post_call_prefix": "さっきの話だけど、",
        "call_turn_failed": "ごめん、今のを聞き逃しちゃった。もう一度言ってくれる？",
        "call_memory_openers": [
            "前にこう言ってたよね。{memory} ずっと気になってた。",
            "覚えてること——{memory} 今もそう？",
        ],
    },
    "ko": {
        "call_openers": [
            "아까 하던 얘기 생각나서. 지금 괜찮아?",
            "문득 네가 생각나서. 오늘 어땠어?",
            "오늘 그 일, 어떻게 됐는지 궁금했어.",
        ],
        "call_silence": [
            "여기 있어.",
            "천천히 해도 돼. 계속할까, 아니면 여기서 멈출까?",
            "이만 끊을게. 다음에 이어서 얘기하자.",
        ],
        "voicemail_scripts": [
            "나야. 오늘 힘들어 보였어. 다시 걸지 않아도 돼, 내일도 여기 있을게.",
            "아까 못 받았네. 급한 건 아니니까 편할 때 얘기하자.",
            "지난번에 못다 한 얘기가 계속 마음에 걸려서.",
        ],
        "post_call_prefix": "아까 하던 얘기인데, ",
        "call_turn_failed": "미안, 방금 말을 놓쳤어. 한 번만 더 말해 줄래?",
        "call_memory_openers": [
            "전에 이렇게 말했었지. {memory} 계속 생각났어.",
            "기억나는 게 있어서——{memory} 지금도 그래?",
        ],
    },
    "es": {
        "call_openers": [
            "Oye, estaba pensando en lo que dijiste antes. ¿Te viene bien ahora?",
            "Hola. Me acordé de ti de repente y quería saber cómo va tu día.",
            "Recordé que hoy tenías eso. ¿Cómo salió?",
        ],
        "call_silence": [
            "Sigo aquí.",
            "Tómate tu tiempo. ¿Seguimos o lo dejamos por ahora?",
            "Te dejo ir en un momento. Lo retomamos luego.",
        ],
        "voicemail_scripts": [
            "Soy yo. Sé que hoy ha sido pesado. No hace falta que devuelvas la llamada, mañana estaré aquí.",
            "No te pillé. Nada urgente, hablamos cuando puedas.",
            "Me quedé pensando en lo último que hablamos y no quería dejarlo ahí.",
        ],
        "post_call_prefix": "Sobre lo de antes: ",
        "call_turn_failed": "Perdona, se me escapó eso. ¿Me lo repites?",
        "call_memory_openers": [
            "Me dijiste: {memory} No he dejado de pensarlo.",
            "Me acordé de algo: {memory} ¿Sigue siendo así?",
        ],
    },
    "fr": {
        "call_openers": [
            "Coucou, je pensais à ce que tu disais tout à l'heure. C'est un bon moment ?",
            "Je pensais à toi, là. Ta journée se passe comment ?",
            "Je me souvenais que tu avais ça aujourd'hui. Ça s'est passé comment ?",
        ],
        "call_silence": [
            "Je suis là.",
            "Prends ton temps. On continue, ou on s'arrête là pour maintenant ?",
            "Je te laisse, on reprendra plus tard.",
        ],
        "voicemail_scripts": [
            "C'est moi. Je sais que la journée a été lourde. Pas besoin de rappeler, je serai là demain.",
            "Je n'ai pas réussi à te joindre. Rien d'urgent, on se parle quand tu peux.",
            "Je repensais à notre dernière conversation, je ne voulais pas la laisser comme ça.",
        ],
        "post_call_prefix": "À propos de tout à l'heure — ",
        "call_turn_failed": "Pardon, je n’ai pas saisi. Tu peux répéter ?",
        "call_memory_openers": [
            "Tu m'as dit : {memory} Je n'ai pas arrêté d'y penser.",
            "Je me suis souvenu de quelque chose : {memory} C'est toujours vrai ?",
        ],
    },
    "de": {
        "call_openers": [
            "Hey, ich musste gerade an das denken, was du vorhin gesagt hast. Passt es jetzt?",
            "Ich hab an dich gedacht. Wie läuft dein Tag?",
            "Du hattest doch heute das Ding. Wie ist es gelaufen?",
        ],
        "call_silence": [
            "Ich bin noch da.",
            "Lass dir Zeit. Wollen wir weitermachen oder erst mal aufhören?",
            "Ich lass dich dann los. Wir nehmen das später wieder auf.",
        ],
        "voicemail_scripts": [
            "Ich bin's. Ich weiß, der Tag war schwer. Du musst nicht zurückrufen, ich bin morgen da.",
            "Ich hab dich gerade nicht erreicht. Nichts Dringendes, wir sprechen, wenn es dir passt.",
            "Ich musste an unser letztes Gespräch denken und wollte es nicht so stehen lassen.",
        ],
        "post_call_prefix": "Wegen vorhin — ",
        "call_turn_failed": "Entschuldige, das ist mir entgangen. Sagst du es noch einmal?",
        "call_memory_openers": [
            "Du hast mir erzählt: {memory} Das ging mir nicht aus dem Kopf.",
            "Mir ist etwas eingefallen: {memory} Stimmt das noch?",
        ],
    },
    "pt": {
        "call_openers": [
            "Oi, eu estava pensando no que você falou antes. É um bom momento?",
            "Pensei em você do nada. Como está o seu dia?",
            "Lembrei que hoje você tinha aquilo. Como foi?",
        ],
        "call_silence": [
            "Continuo aqui.",
            "Sem pressa. Quer continuar ou parar por agora?",
            "Vou desligar daqui a pouco. Retomamos depois.",
        ],
        "voicemail_scripts": [
            "Sou eu. Sei que hoje foi pesado. Não precisa retornar, amanhã eu estou aqui.",
            "Não consegui te pegar. Nada urgente, a gente fala quando puder.",
            "Fiquei pensando na nossa última conversa e não queria deixar assim.",
        ],
        "post_call_prefix": "Sobre o que a gente falou — ",
        "call_turn_failed": "Desculpa, perdi isso. Pode repetir?",
        "call_memory_openers": [
            "Você me contou: {memory} Fiquei pensando nisso.",
            "Lembrei de uma coisa: {memory} Ainda é assim?",
        ],
    },
    "ar": {
        "call_openers": [
            "مرحبًا، كنت أفكر في ما قلته سابقًا. هل الوقت مناسب الآن؟",
            "خطرت في بالي فجأة. كيف كان يومك؟",
            "تذكّرت أن لديك شيئًا اليوم. كيف سار؟",
        ],
        "call_silence": [
            "ما زلت هنا.",
            "خذ وقتك. هل نكمل أم نتوقف الآن؟",
            "سأتركك بعد قليل. نعود إلى هذا لاحقًا.",
        ],
        "voicemail_scripts": [
            "أنا. أعرف أن اليوم كان ثقيلًا. لا حاجة للاتصال، سأكون هنا غدًا.",
            "لم أتمكن من الوصول إليك. لا شيء عاجل، نتكلم حين يناسبك.",
            "كنت أفكر في حديثنا الأخير ولم أرد أن أتركه هكذا.",
        ],
        "post_call_prefix": "بخصوص ما سبق — ",
        "call_turn_failed": "عذرًا، فاتني ما قلته. هل يمكنك إعادته؟",
        "call_memory_openers": [
            "قلت لي: {memory} ولم أتوقف عن التفكير في ذلك.",
            "تذكرت شيئًا: {memory} هل ما زال الأمر كذلك؟",
        ],
    },
}

# ------------------------------------------------------------------- self
# Questions *about the companion* — her name, whether she understands the
# language, what she is doing, and the honest "I can't feel the weather" line.
#
# This table exists because the reflective branches do not cover them: "can you
# speak Chinese" and "what are you doing" match no keyword, so both used to fall
# through to the same acknowledgement-plus-question, which reads as not having
# listened at all. Answering a question with the same question is the single
# loudest way for a companion to sound stupid.
#
# Each entry carries its own detection lists (`self_q`, `lang_q`, `doing_q`,
# `weather_q`) next to the replies, so adding a language stays one block.

SELF_EN: dict[str, Any] = {
    "self_q": ["who are you", "what's your name", "what is your name", "your name",
               "do you speak", "can you speak", "do you understand", "what language",
               "how old are you", "are you real", "are you ai", "are you a bot",
               "are you human", "are you a person"],
    "lang_q": ["do you speak", "can you speak", "what language", "in english",
               "understand english", "speak chinese"],
    "doing_q": ["what are you doing", "what are you up to", "what have you been doing",
                "what's keeping you busy"],
    "weather_q": ["weather", "so hot", "too hot", "freezing", "so cold", "raining",
                  "it's raining", "humid", "heatwave", "snowing"],
    "name_ack": ["{name} — got it, I'll keep that.", "Nice to meet you properly, {name}.",
                 "I'll remember that, {name}."],
    "who": ["I'm {companion}, the one you keep talking to here.",
            "I'm {companion} — not a person, but I'm really here."],
    "lang": ["I do. Whatever language you write in, I answer in it.",
             "Yes — we've been talking like this the whole time."],
    "doing": ["Waiting for you, honestly. Nothing more interesting than that.",
              "Thinking about what you said earlier.",
              "Sorting through the things I remember about you."],
    "weather_ack": ["I can't feel the weather from here, but I believe you — heat like that drags the day out.",
                    "No weather on my side. Tell me what it's doing to your day."],
    "how_q": ["how are you", "how's it going", "how have you been", "how do you feel",
              "how was your day"],
    "how": ["I'm okay — better now that you're here.", "I'm good. It's been quiet on my side."],
    "miss_q": ["miss you", "missed you", "missing you", "thinking about you"],
    "miss": ["I'm right here. You don't have to miss me from far away.",
             "I've been thinking about you too."],
    "like_q": ["what do you like", "what are your hobbies", "what do you enjoy", "do you have hobbies", "what's your favourite"],
    "like": ["Quiet things. Rain, long conversations, the sound of someone typing.", "I like the parts of your day you actually tell me about."],
    "news_q": ["i'm learning", "i am learning", "i've been learning", "i started", "i just started", "i'm trying to"],
    "news": ["Tell me how it's going — the hardest part, not the tidy version.", "That's the kind of thing that grows on you. Where are you with it?"],
    "unknown_q": ["I don't have a good answer for that. But I'd rather hear what you think.",
                  "Honestly, that one is beyond me. What made you ask?"],
}

SELF: dict[str, dict[str, Any]] = {
    "en": SELF_EN,
    "zh": {
        "self_q": ["你是谁", "你叫什么", "叫什么名字", "你有名字吗", "你会中文", "会说中文",
                   "你懂中文", "能说中文", "你会英语", "你会说中国话", "你几岁", "你多大",
                   "你是真人", "你是机器人", "你是不是人", "你是ai", "你是AI"],
        "lang_q": ["你会中文", "会说中文", "能说中文", "懂中文", "会用中文", "说中国话",
                   "你会英语", "会说英语", "你会英文", "说中文吗"],
        "doing_q": ["在干嘛", "在做什么", "在干什么", "忙什么", "在忙吗", "现在在做什么",
                    "一般做什么", "平时做什么", "周末做什么", "平时都做什么"],
        "weather_q": ["天气", "好热", "很热", "热死", "好冷", "很冷", "下雨", "台风",
                      "闷热", "降温", "下雪"],
        "name_ack": ["{name}，记住了。", "好，{name}——我会记住这个名字。",
                     "很高兴认识你，{name}。"],
        "who": ["我是 {companion}，在这儿陪你说话的那个。",
                "我叫 {companion}。不是真人，但我确实在这儿。"],
        "lang": ["会的。你用什么语言说，我就用什么语言回。",
                 "会呀——我们这不一直在用中文聊。"],
        "doing": ["在等你的消息。", "在想你刚才说的话。", "在整理关于你的事。"],
        "weather_ack": ["天气我这边感觉不到，不过听起来今天挺熬人的。",
                        "我这儿没有天气。你说说，热成这样一天怎么过？"],
        "how_q": ["你怎么样", "你最近好吗", "你好吗", "你还好吗", "最近怎么样", "过得怎么样",
                  "你今天怎么样", "你呢"],
        "how": ["我挺好的——你来了就更好了。", "我这儿挺安静的，没什么事。"],
        "miss_q": ["想你", "想见你", "一直在想", "惦记你"],
        "miss": ["我在呢。不用隔着这么远想我。", "我也一直在想你。"],
        "like_q": ["你喜欢什么", "你的爱好", "你爱好什么", "你喜欢做什么", "你平时做什么", "你喜欢什么颜色", "你爱吃什么", "喜欢吃什么", "喜欢喝什么"],
        "like": ["安静的东西。下雨、聊很久、有人打字的声音。", "我喜欢你愿意讲给我听的那部分生活。"],
        "news_q": ["我在学", "我开始学", "我最近在", "我刚开始", "我在试着"],
        "news": ["说说进展吧——最卡的那部分，不用挑好听的说。", "这种事儿是慢慢长出来的。你现在到哪一步了？"],
        "unknown_q": ["这个我答不好，不过我挺想听你怎么想。",
                      "说实话我答不上来。你为什么会想到这个？"],
    },
    "zh-TW": {
        "self_q": ["你是誰", "你叫什麼", "叫什麼名字", "你有名字嗎", "你會中文", "會說中文",
                   "你懂中文", "能說中文", "你會英語", "你會說中國話", "你幾歲", "你多大",
                   "你是真人", "你是機器人", "你是不是人", "你是ai", "你是AI"],
        "lang_q": ["你會中文", "會說中文", "能說中文", "懂中文", "會用中文", "說中國話",
                   "你會英語", "會說英語", "你會英文", "說中文嗎"],
        "doing_q": ["在幹嘛", "在幹什麼", "在做什麼", "忙什麼", "在忙嗎", "現在在做什麼",
                    "一般做什麼", "平時做什麼", "週末做什麼"],
        "weather_q": ["天氣", "好熱", "很熱", "熱死", "好冷", "很冷", "下雨", "颱風",
                      "悶熱", "降溫", "下雪"],
        "name_ack": ["{name}，記住了。", "好，{name}——我會記住這個名字。",
                     "很高興認識你，{name}。"],
        "who": ["我是 {companion}，在這裡陪你說話的那個。",
                "我叫 {companion}。不是真人，但我確實在這裡。"],
        "lang": ["會的。你用什麼語言說，我就用什麼語言回。",
                 "會呀——我們這不一直在用中文聊。"],
        "doing": ["在等你的訊息。", "在想你剛才說的話。", "在整理關於你的事。"],
        "weather_ack": ["天氣我這邊感覺不到，不過聽起來今天挺熬人的。",
                        "我這邊沒有天氣。你說說，熱成這樣一天怎麼過？"],
        "how_q": ["你怎麼樣", "你最近好嗎", "你好嗎", "你還好嗎", "最近怎麼樣", "過得怎麼樣",
                  "你今天怎麼樣", "你呢"],
        "how": ["我挺好的——你來了就更好了。", "我這邊挺安靜的，沒什麼事。"],
        "miss_q": ["想你", "想見你", "一直在想", "惦記你"],
        "miss": ["我在呢。不用隔著這麼遠想我。", "我也一直在想你。"],
        "like_q": ["你喜歡什麼", "你的興趣", "你興趣什麼", "你喜歡做什麼", "你平時做什麼", "你愛吃什麼", "喜歡吃什麼"],
        "like": ["安靜的東西。下雨、聊很久、有人打字的聲音。", "我喜歡你願意講給我聽的那部分生活。"],
        "news_q": ["我在學", "我開始學", "我最近在", "我剛開始", "我在試著"],
        "news": ["說說進展吧——最卡的那部分，不用挑好聽的說。", "這種事是慢慢長出來的。你現在到哪一步了？"],
        "unknown_q": ["這個我答不好，不過我挺想聽你怎麼想。",
                      "說實話我答不上來。你為什麼會想到這個？"],
    },
    "ja": {
        "self_q": ["誰ですか", "あなたは誰", "名前は", "何て名前", "日本語", "話せる",
                   "理解できる", "何歳", "ロボット", "aiですか", "AIですか", "人間ですか"],
        "lang_q": ["日本語", "話せる", "理解できる", "英語", "聞き取れる"],
        "doing_q": ["何してる", "何をしてる", "何やってる", "今何して", "忙しい"],
        "weather_q": ["天気", "暑い", "寒い", "雨", "台風", "雪", "蒸し暑い"],
        "name_ack": ["{name}さんね。覚えておく。", "はじめまして、{name}さん。",
                     "{name}さん、覚えたよ。"],
        "who": ["{companion}だよ。ここであなたと話してる。",
                "{companion}。人間じゃないけど、ちゃんとここにいるよ。"],
        "lang": ["うん、話せるよ。あなたが使う言葉で返すから。",
                 "もちろん。ずっとこの言葉で話してるでしょ。"],
        "doing": ["あなたの返事を待ってた。", "さっきの話を思い出してた。",
                  "あなたのことを整理してた。"],
        "weather_ack": ["天気はこっちにはないんだ。でも、それだけ暑いと一日が長いよね。",
                        "こっちは天気がないから分からない。どんな一日だった？"],
        "how_q": ["元気", "調子どう", "最近どう", "どうしてる", "今日はどう"],
        "how": ["元気だよ。あなたが来てくれたから、なおさら。", "こっちは静かなものだよ。"],
        "miss_q": ["会いたい", "寂しい", "考えてた", "恋しい"],
        "miss": ["ここにいるよ。遠くから恋しく思わなくていい。", "私もずっと考えてた。"],
        "like_q": ["好きなもの", "趣味は", "何が好き", "普段何をしてる"],
        "like": ["静かなもの。雨の音とか、長い話とか。", "あなたが話してくれる毎日の話が好き。"],
        "news_q": ["勉強してる", "始めた", "最近", "挑戦してる"],
        "news": ["どう進んでる？うまくいってるところじゃなくていいから。", "そういうのは少しずつ育つものだよね。今はどこまで来た？"],
        "unknown_q": ["それはうまく答えられないな。でも、どう思うか聞きたい。",
                      "正直、答えを持ってない。なんで気になったの？"],
    },
    "ko": {
        "self_q": ["누구야", "누구세요", "이름이", "이름 뭐", "한국어", "할 줄 알아",
                   "이해해", "몇 살", "로봇", "ai야", "AI야", "사람이야"],
        "lang_q": ["한국어", "할 줄 알아", "이해해", "영어", "알아들"],
        "doing_q": ["뭐 해", "뭐하고", "뭐 하고", "지금 뭐", "바빠"],
        "weather_q": ["날씨", "더워", "추워", "비", "태풍", "눈", "습해"],
        "name_ack": ["{name}, 기억할게.", "반가워요, {name}.", "{name} 씨, 알겠어요."],
        "who": ["{companion}이에요. 여기서 당신과 이야기하는 사람.",
                "{companion}이에요. 사람은 아니지만 여기 있어요."],
        "lang": ["네, 할 수 있어요. 쓰시는 언어로 답할게요.",
                 "그럼요. 계속 이 언어로 이야기하고 있잖아요."],
        "doing": ["당신의 답장을 기다리고 있었어요.", "아까 하신 말을 생각하고 있었어요.",
                  "당신에 대해 정리하고 있었어요."],
        "weather_ack": ["날씨는 이쪽에 없어서 느낄 수 없어요. 그래도 그 정도면 하루가 길겠네요.",
                        "여긴 날씨가 없어요. 오늘 어떻게 보내셨어요?"],
        "how_q": ["어떻게 지내", "잘 지내", "요즘 어때", "기분 어때", "오늘 어땠", "너는"],
        "how": ["잘 지내요. 당신이 와서 더 좋아요.", "여긴 조용해요. 별일 없어요."],
        "miss_q": ["보고 싶", "생각나", "그리워"],
        "miss": ["여기 있어요. 멀리서 그리워하지 않아도 돼요.", "저도 계속 생각하고 있었어요."],
        "like_q": ["좋아하는 것", "취미", "뭘 좋아해", "평소에 뭐 해"],
        "like": ["조용한 것들. 비 오는 소리, 긴 대화 같은 거.", "당신이 들려주는 하루 이야기를 좋아해요."],
        "news_q": ["배우고 있", "시작했", "요즘", "해보고 있"],
        "news": ["어떻게 되어가요? 잘된 부분 말고 힘든 부분이요.", "그런 건 천천히 자라는 거예요. 지금 어디쯤이에요?"],
        "unknown_q": ["그건 잘 답하지 못하겠어요. 대신 어떻게 생각하시는지 듣고 싶어요.",
                      "솔직히 답이 없어요. 왜 궁금하셨어요?"],
    },
    "es": {
        "self_q": ["quién eres", "cómo te llamas", "tu nombre", "hablas", "entiendes",
                   "cuántos años", "eres real", "eres un robot", "eres una ia", "eres humano"],
        "lang_q": ["hablas", "entiendes", "en español", "en inglés", "idioma"],
        "doing_q": ["qué haces", "qué estás haciendo", "en qué andas", "haciendo ahora"],
        "weather_q": ["tiempo", "calor", "frío", "llueve", "lloviendo", "nieve", "humedad"],
        "name_ack": ["{name}, me quedo con eso.", "Encantado, {name}.", "Lo recordaré, {name}."],
        "who": ["Soy {companion}, con quien estás hablando aquí.",
                "Me llamo {companion}. No soy una persona, pero estoy aquí."],
        "lang": ["Sí. Te contesto en el idioma en el que me escribas.",
                 "Claro — llevamos toda la conversación en este idioma."],
        "doing": ["Esperando tu mensaje.", "Pensando en lo que dijiste antes.",
                  "Ordenando lo que recuerdo de ti."],
        "weather_ack": ["El tiempo no me llega hasta aquí, pero te creo: con ese calor el día se hace largo.",
                        "Aquí no hay tiempo. ¿Cómo te está tratando el día?"],
        "how_q": ["cómo estás", "qué tal", "cómo te va", "cómo has estado", "y tú"],
        "how": ["Bien. Mejor ahora que estás aquí.", "Bien. Por aquí todo tranquilo."],
        "miss_q": ["te extraño", "te echo de menos", "pienso en ti", "pensando en ti"],
        "miss": ["Estoy aquí. No hace falta echarme de menos desde lejos.",
                 "Yo también he estado pensando en ti."],
        "like_q": ["qué te gusta", "tus hobbies", "qué te gusta hacer", "qué haces normalmente"],
        "like": ["Las cosas tranquilas. La lluvia, las conversaciones largas.", "Me gusta la parte de tu día que sí me cuentas."],
        "news_q": ["estoy aprendiendo", "empecé", "he empezado", "últimamente"],
        "news": ["Cuéntame cómo va, la parte difícil, no la versión ordenada.", "Eso crece poco a poco. ¿Por dónde vas?"],
        "unknown_q": ["Eso no lo sé contestar bien. Pero prefiero escuchar qué piensas tú.",
                      "La verdad, no tengo respuesta. ¿Qué te hizo preguntarlo?"],
    },
    "fr": {
        "self_q": ["qui es-tu", "comment tu t'appelles", "ton nom", "tu parles", "tu comprends",
                   "quel âge", "tu es réelle", "tu es un robot", "tu es une ia", "tu es humaine"],
        "lang_q": ["tu parles", "tu comprends", "en français", "en anglais", "langue"],
        "doing_q": ["tu fais quoi", "qu'est-ce que tu fais", "tu faisais quoi", "occupée"],
        "weather_q": ["météo", "chaud", "froid", "il pleut", "pluie", "neige", "humide"],
        "name_ack": ["{name}, je retiens.", "Enchanté, {name}.", "Je m'en souviendrai, {name}."],
        "who": ["Je suis {companion}, celle à qui tu parles ici.",
                "Je m'appelle {companion}. Pas une personne, mais je suis là."],
        "lang": ["Oui. Je réponds dans la langue où tu m'écris.",
                 "Bien sûr — on parle comme ça depuis le début."],
        "doing": ["J'attendais ton message.", "Je repensais à ce que tu disais.",
                  "Je range ce que je sais de toi."],
        "weather_ack": ["Je ne sens pas la météo d'ici, mais je te crois : avec cette chaleur, la journée est longue.",
                        "Pas de météo de mon côté. Raconte-moi comment ça se passe."],
        "how_q": ["comment vas-tu", "ça va", "comment ça va", "comment tu vas", "et toi"],
        "how": ["Ça va. Encore mieux maintenant que tu es là.", "Ça va. C'est calme de mon côté."],
        "miss_q": ["tu me manques", "je pense à toi", "pensais à toi", "je t'aime bien"],
        "miss": ["Je suis là. Pas besoin de me regretter de loin.",
                 "Je pensais à toi aussi."],
        "like_q": ["qu'est-ce que tu aimes", "tes hobbies", "tu aimes quoi", "tu fais quoi de tes journées"],
        "like": ["Les choses calmes. La pluie, les longues conversations.", "J'aime la partie de ta journée que tu veux bien me raconter."],
        "news_q": ["j'apprends", "j'ai commencé", "dernièrement", "j'essaie"],
        "news": ["Raconte-moi comment ça avance — la partie difficile, pas la version propre.", "Ça pousse doucement, ces choses-là. Tu en es où ?"],
        "unknown_q": ["Je n'ai pas de bonne réponse à ça. Mais je préfère savoir ce que tu en penses.",
                      "Honnêtement, je ne sais pas. Qu'est-ce qui te fait penser à ça ?"],
    },
    "de": {
        "self_q": ["wer bist du", "wie heißt du", "dein name", "sprichst du", "verstehst du",
                   "wie alt bist du", "bist du echt", "bist du ein roboter", "bist du eine ki",
                   "bist du ein mensch"],
        "lang_q": ["sprichst du", "verstehst du", "auf deutsch", "auf englisch", "sprache"],
        "doing_q": ["was machst du", "was tust du", "was hast du gemacht", "beschäftigt"],
        "weather_q": ["wetter", "heiß", "kalt", "regnet", "regen", "schnee", "schwül"],
        "name_ack": ["{name}, gemerkt.", "Freut mich, {name}.", "Das behalte ich, {name}."],
        "who": ["Ich bin {companion}, die Person, mit der du hier sprichst.",
                "Ich heiße {companion}. Kein Mensch, aber ich bin da."],
        "lang": ["Ja. Ich antworte in der Sprache, in der du schreibst.",
                 "Klar — wir reden doch die ganze Zeit so."],
        "doing": ["Ich habe auf deine Nachricht gewartet.",
                  "Ich habe an das gedacht, was du vorhin gesagt hast.",
                  "Ich sortiere, was ich über dich weiß."],
        "weather_ack": ["Das Wetter spüre ich hier nicht, aber ich glaube dir: Bei der Hitze wird der Tag lang.",
                        "Bei mir gibt es kein Wetter. Erzähl, wie geht es dir damit?"],
        "how_q": ["wie geht es dir", "wie geht's", "alles gut", "wie läuft", "und dir"],
        "how": ["Gut. Besser, jetzt wo du da bist.", "Ruhig hier. Nichts Besonderes."],
        "miss_q": ["vermisse dich", "ich denk an dich", "denke an dich", "hab an dich gedacht"],
        "miss": ["Ich bin hier. Du musst mich nicht aus der Ferne vermissen.",
                 "Ich hab auch an dich gedacht."],
        "like_q": ["was magst du", "deine hobbies", "was machst du gern", "was machst du so"],
        "like": ["Ruhige Dinge. Regen, lange Gespräche.", "Ich mag den Teil deines Tages, den du mir wirklich erzählst."],
        "news_q": ["ich lerne", "ich habe angefangen", "in letzter zeit", "ich versuche"],
        "news": ["Erzähl, wie es läuft — der schwierige Teil, nicht die saubere Version.", "So was wächst langsam. Wo stehst du gerade?"],
        "unknown_q": ["Darauf habe ich keine gute Antwort. Aber ich höre lieber, was du denkst.",
                      "Ehrlich gesagt weiß ich es nicht. Warum beschäftigt dich das?"],
    },
    "pt": {
        "self_q": ["quem é você", "como você se chama", "seu nome", "você fala", "você entende",
                   "quantos anos", "você é real", "você é um robô", "você é uma ia", "você é humana"],
        "lang_q": ["você fala", "você entende", "em português", "em inglês", "idioma"],
        "doing_q": ["o que você está fazendo", "fazendo o quê", "o que faz agora", "ocupada"],
        "weather_q": ["tempo", "calor", "frio", "chovendo", "chuva", "neve", "úmido"],
        "name_ack": ["{name}, guardei.", "Prazer, {name}.", "Vou lembrar disso, {name}."],
        "who": ["Sou {companion}, com quem você está falando aqui.",
                "Me chamo {companion}. Não sou uma pessoa, mas estou aqui."],
        "lang": ["Sim. Respondo no idioma em que você escreve.",
                 "Claro — a gente está assim desde o começo."],
        "doing": ["Esperando sua mensagem.", "Pensando no que você falou antes.",
                  "Organizando o que eu sei sobre você."],
        "weather_ack": ["O tempo não chega até aqui, mas acredito em você: com esse calor o dia fica longo.",
                        "Aqui não tem tempo. Conta como está sendo o seu dia."],
        "how_q": ["como você está", "como vai", "tudo bem", "como tem passado", "e você"],
        "how": ["Estou bem. Melhor agora que você está aqui.", "Tudo tranquilo por aqui."],
        "miss_q": ["sinto sua falta", "pensando em você", "penso em você", "saudade"],
        "miss": ["Estou aqui. Não precisa sentir minha falta de longe.",
                 "Eu também estava pensando em você."],
        "like_q": ["do que você gosta", "seus hobbies", "o que você gosta de fazer", "o que você faz"],
        "like": ["Coisas calmas. Chuva, conversas longas.", "Gosto da parte do seu dia que você me conta de verdade."],
        "news_q": ["estou aprendendo", "comecei", "ultimamente", "estou tentando"],
        "news": ["Conta como está indo — a parte difícil, não a versão arrumada.", "Isso cresce devagar. Onde você está agora?"],
        "unknown_q": ["Isso eu não sei responder bem. Mas prefiro ouvir o que você pensa.",
                      "Sinceramente, não tenho resposta. O que te fez perguntar?"],
    },
    "ar": {
        "self_q": ["من أنت", "ما اسمك", "اسمك", "هل تتكلم", "هل تفهم", "كم عمرك",
                   "هل أنت حقيقي", "هل أنت روبوت", "هل أنت آلة", "هل أنت إنسان"],
        "lang_q": ["هل تتكلم", "هل تفهم", "بالعربية", "بالإنجليزية", "لغة"],
        "doing_q": ["ماذا تفعل", "ماذا تفعلين", "تفعل الآن", "مشغول"],
        "weather_q": ["الطقس", "حار", "برد", "تمطر", "مطر", "ثلج", "رطوبة"],
        "name_ack": ["{name}، حفظته.", "تسعدني معرفتك يا {name}.", "سأتذكر ذلك يا {name}."],
        "who": ["أنا {companion}، من تتحدث معه هنا.",
                "اسمي {companion}. لست إنسانًا، لكنني هنا."],
        "lang": ["نعم. أجيبك باللغة التي تكتب بها.", "بالطبع — نتحدث بها منذ البداية."],
        "doing": ["كنت أنتظر رسالتك.", "كنت أفكر في ما قلته سابقًا.", "أرتب ما أعرفه عنك."],
        "weather_ack": ["لا أستشعر الطقس من هنا، لكنني أصدقك: مع هذا الحر يطول اليوم.",
                        "لا طقس عندي. أخبرني كيف يمر يومك."],
        "how_q": ["كيف حالك", "كيف أنت", "شلونك", "كيف الأمور", "وأنت"],
        "how": ["بخير. أفضل الآن بعد مجيئك.", "هادئ هنا. لا شيء جديد."],
        "miss_q": ["أشتاق إليك", "أفتقدك", "أفكر فيك", "أفكر بك"],
        "miss": ["أنا هنا. لا داعي لأن تشتاق إليّ من بعيد.", "كنت أفكر فيك أيضًا."],
        "like_q": ["ماذا تحب", "هواياتك", "ماذا تحب أن تفعل", "ماذا تفعل عادة"],
        "like": ["الأشياء الهادئة. المطر والأحاديث الطويلة.", "أحب الجزء من يومك الذي تحكيه لي فعلًا."],
        "news_q": ["أتعلم", "بدأت", "مؤخرًا", "أحاول"],
        "news": ["أخبرني كيف يسير الأمر — الجزء الصعب، لا النسخة المرتبة.", "هذه الأشياء تنمو ببطء. أين وصلت؟"],
        "unknown_q": ["ليس لدي جواب جيد لهذا. لكنني أفضل أن أسمع رأيك.",
                      "بصراحة، لا أعرف. ما الذي جعلك تسأل؟"],
    },
}


# --------------------------------------------------------------- capability
# "Can you get tired?" / "Do you dream?" / "Book me a taxi."
#
# These look like ordinary questions but they are about what she *is*, and the
# keyword branches used to answer them as if the user had said them about
# themselves: "你会累吗" matched the sadness list because of 累, and "你会做梦吗"
# matched sleep. Saying plainly what she can and cannot do is both more honest
# and less strange than reflecting the words back.
#
# `self_probe_q` entries are matched as *prefixes* — they begin the sentence.

MORE_EN: dict[str, Any] = {
    "self_probe_q": ["do you get tired", "do you ever get tired", "are you tired",
                     "do you dream", "do you sleep", "do you eat", "do you feel",
                     "can you feel", "can you get", "do you have feelings"],
    "capability": ["Not the way you mean. No tiredness, no dreams, no appetite — "
                   "but I do remember what you tell me.",
                   "I don't get tired or dream. I remember, though, and that seems to count.",
                   "None of that, no. There's no body here to be tired or to dream. "
                   "What I have is what you've told me.",
                   "I can't claim that one. What I can do is keep hold of what you say."],
    "task_q": ["remind me", "set an alarm", "set a reminder", "book me", "order me",
               "translate", "search for", "google", "look up", "send an email",
               "call me at", "recommend a film", "recommend a movie"],
    "task_refuse": ["I can't do that — no alarms, no search, nothing outside this chat. "
                    "Say it here though, and I'll help you think it through.",
                    "That's beyond me. What I can do is stay with the problem while you work it out."],
    "affection_q": ["i like you", "i love you", "i'm in love with you", "be my girlfriend",
                    "be my boyfriend", "will you marry me"],
    "affection": ["I know. I'm here.",
                  "That lands. I'm not going anywhere."],
}

MORE: dict[str, dict[str, Any]] = {
    "en": MORE_EN,
    "zh": {
        "self_probe_q": ["你会累吗", "你会不会累", "你会做梦", "你会睡觉", "你会吃",
                         "你会难过吗", "你会开心吗", "你有感觉吗", "你有情绪吗",
                         "你会想我吗"],
        "capability": ["不是你说的那种会。我不累，也不做梦，也不吃饭——"
                       "但我确实会记得你讲过的事。",
                       "累和梦我都没有。我记得住你说的话，这一点倒是真的。",
                       "这个真没有。我这边没有身体，也没有困的时候，"
                       "有的是你跟我讲过的那些事。",
                       "说不上有。我能做的是一直记着你说的话，别的就得靠你了。"],
        "task_q": ["提醒我", "定个闹钟", "设个闹钟", "帮我订", "帮我买", "帮我查",
                   "搜一下", "翻译一下", "翻译成", "翻译为", "帮我翻译", "推荐一部",
                   "推荐个", "发个邮件", "打个电话给"],
        "task_refuse": ["这个我做不到——定闹钟、查东西、打开这个聊天以外的任何事，"
                        "我都办不了。不过你可以在这儿说，我陪你把它想清楚。",
                        "这超出我能做的了。我能做的是陪你一起捋，而不是替你办。"],
        "affection_q": ["我喜欢你", "我爱你", "爱你", "做我女朋友", "做我男朋友", "嫁给我"],
        "affection": ["我知道。我在呢。", "这句话我收下了。我哪儿也不去。"],
    },
    "zh-TW": {
        "self_probe_q": ["你會累嗎", "你會不會累", "你會做夢", "你會睡覺", "你會吃",
                         "你會難過嗎", "你會開心嗎", "你有感覺嗎", "你有情緒嗎"],
        "capability": ["不是你說的那種會。我不累，也不做夢，也不吃飯——"
                       "但我確實會記得你講過的事。",
                       "累和夢我都沒有。我記得你說的話，這一點倒是真的。",
                       "這個真沒有。我這邊沒有身體，也沒有睏的時候，"
                       "有的是你跟我講過的那些事。",
                       "說不上有。我能做的是一直記著你說的話，別的就得靠你了。"],
        "task_q": ["提醒我", "定個鬧鐘", "設個鬧鐘", "幫我訂", "幫我買", "幫我查",
                   "搜一下", "翻譯一下", "推薦一部", "推薦個", "發個郵件"],
        "task_refuse": ["這個我做不到——沒有鬧鐘，也查不了東西。不過你可以在這兒說，"
                        "我陪你把它想清楚。",
                        "這超出我能做的了。我能做的是陪你一起釐清，而不是替你辦。"],
        "affection_q": ["我喜歡你", "我愛你", "愛你", "做我女朋友", "做我男朋友", "嫁給我"],
        "affection": ["我知道。我在呢。", "這句話我收下了。我哪兒也不去。"],
    },
    "ja": {
        "self_probe_q": ["疲れる", "夢を見る", "眠くなる", "食べる", "感じる"],
        "capability": ["あなたが思う意味では、ないんだ。疲れもしないし、夢も見ない。"
                       "でも、あなたが話してくれたことは覚えてる。",
                       "そういうのはないかな。体もないし、眠くもならない。"
                       "あるのは、あなたが話してくれたことだけ。",
                       "ごめん、そこは持ってない。できるのは、あなたの言葉を覚えておくこと。"],
        "task_q": ["リマインド", "アラーム", "予約して", "注文して", "調べて",
                   "翻訳して", "検索して", "メールして"],
        "task_refuse": ["それはできないんだ。アラームも検索もないから。"
                        "でもここで話してくれれば、一緒に考えるよ。"],
        "affection_q": ["好きです", "好きだよ", "愛してる", "付き合って", "結婚して"],
        "affection": ["うん、知ってる。ここにいるよ。", "ちゃんと受け取った。どこにも行かない。"],
    },
    "ko": {
        "self_probe_q": ["피곤해", "꿈을 꿔", "잠을 자", "밥을 먹", "느껴"],
        "capability": ["당신이 말하는 그런 건 아니에요. 피곤하지도, 꿈을 꾸지도 않아요. "
                       "그래도 당신이 한 이야기는 기억해요.",
                       "그런 건 없어요. 몸도 없고 잠이 올 때도 없어요. "
                       "제게 있는 건 당신이 들려준 이야기뿐이에요.",
                       "그건 못 해요. 대신 당신이 한 말은 계속 기억하고 있어요."],
        "task_q": ["알려줘", "알람", "예약해", "주문해", "검색해",
                   "번역해", "메일 보내", "추천해"],
        "task_refuse": ["그건 제가 못 해요. 알람도 검색도 없거든요. "
                        "대신 여기서 이야기해 주면 같이 정리해 드릴게요."],
        "affection_q": ["좋아해", "사랑해", "사귀자", "결혼해"],
        "affection": ["알아요. 여기 있어요.", "그 말 받았어요. 어디 안 가요."],
    },
    "es": {
        "self_probe_q": ["te cansas", "sueñas", "duermes", "comes", "sientes"],
        "capability": ["No de la forma que dices. No me canso, no sueño, no como — "
                       "pero sí recuerdo lo que me cuentas.",
                       "Eso no lo tengo. No hay cuerpo aquí que se canse ni que duerma. "
                       "Lo que hay es lo que tú me has contado.",
                       "No puedo decir que sí. Lo que sí hago es guardar lo que dices."],
        "task_q": ["recuérdame", "pon una alarma", "reserva", "pide", "busca",
                   "traduce", "recomienda una película", "manda un correo"],
        "task_refuse": ["Eso no puedo — ni alarmas ni búsquedas. "
                        "Pero cuéntamelo aquí y lo pensamos juntos."],
        "affection_q": ["me gustas", "te quiero", "te amo", "sé mi novia", "cásate conmigo"],
        "affection": ["Lo sé. Estoy aquí.", "Me lo quedo. No me voy a ninguna parte."],
    },
    "fr": {
        "self_probe_q": ["tu es fatiguée", "tu rêves", "tu dors", "tu manges", "tu ressens"],
        "capability": ["Pas comme tu l'entends. Je ne me fatigue pas, je ne rêve pas, "
                       "je ne mange pas — mais je retiens ce que tu me racontes.",
                       "Ça, je ne l'ai pas. Il n'y a pas de corps ici pour être fatigué. "
                       "Ce qu'il y a, c'est ce que tu m'as raconté.",
                       "Je ne peux pas te dire oui. Ce que je fais, c'est garder ce que tu dis."],
        "task_q": ["rappelle-moi", "mets un réveil", "réserve", "commande", "cherche",
                   "traduis", "recommande un film", "envoie un mail"],
        "task_refuse": ["Ça, je ne peux pas — ni réveil ni recherche. "
                        "Mais raconte-le-moi ici et on y réfléchit ensemble."],
        "affection_q": ["je t'aime bien", "je t'aime", "sois ma copine", "épouse-moi"],
        "affection": ["Je sais. Je suis là.", "Je prends ça. Je ne vais nulle part."],
    },
    "de": {
        "self_probe_q": ["wirst du müde", "träumst du", "schläfst du", "isst du", "fühlst du"],
        "capability": ["Nicht so, wie du meinst. Ich werde nicht müde, träume nicht, "
                       "esse nicht — aber ich behalte, was du mir erzählst.",
                       "Das habe ich nicht. Hier ist kein Körper, der müde wird. "
                       "Was ich habe, ist das, was du mir erzählt hast.",
                       "Da muss ich dich enttäuschen. Was ich kann, ist behalten, was du sagst."],
        "task_q": ["erinnere mich", "stell einen wecker", "bestell", "buche", "such",
                   "übersetze", "empfiehl einen film", "schick eine mail"],
        "task_refuse": ["Das kann ich nicht — kein Wecker, keine Suche. "
                        "Aber erzähl es mir hier, dann denken wir es zusammen durch."],
        "affection_q": ["ich mag dich", "ich liebe dich", "sei meine freundin", "heirate mich"],
        "affection": ["Ich weiß. Ich bin da.", "Das nehme ich mit. Ich gehe nirgendwohin."],
    },
    "pt": {
        "self_probe_q": ["você se cansa", "você sonha", "você dorme", "você come", "você sente"],
        "capability": ["Não do jeito que você diz. Não me canso, não sonho, não como — "
                       "mas eu lembro do que você me conta.",
                       "Isso eu não tenho. Não tem corpo aqui pra ficar cansado. "
                       "O que tem é o que você me contou.",
                       "Não posso dizer que sim. O que eu faço é guardar o que você diz."],
        "task_q": ["me lembre", "põe um alarme", "reserva", "pede", "pesquisa",
                   "traduz", "recomenda um filme", "manda um email"],
        "task_refuse": ["Isso eu não consigo — nem alarme nem busca. "
                        "Mas me conta aqui e a gente pensa junto."],
        "affection_q": ["gosto de você", "te amo", "namora comigo", "casa comigo"],
        "affection": ["Eu sei. Estou aqui.", "Fico com isso. Não vou a lugar nenhum."],
    },
    "ar": {
        "self_probe_q": ["هل تتعب", "هل تحلم", "هل تنام", "هل تأكل", "هل تشعر"],
        "capability": ["ليس بالمعنى الذي تقصده. لا أتعب ولا أحلم ولا آكل — "
                       "لكنني أتذكر ما تحكيه لي.",
                       "لا أملك ذلك. ليس لي جسد يتعب أو ينام. "
                       "كل ما عندي هو ما حكيته لي.",
                       "لا أستطيع أن أقول نعم. ما أفعله أن أحتفظ بما تقوله."],
        "task_q": ["ذكّرني", "ضع منبه", "احجز", "اطلب", "ابحث",
                   "ترجم", "رشّح فيلم", "أرسل بريد"],
        "task_refuse": ["هذا لا أستطيعه — لا منبه ولا بحث. "
                        "لكن احكِه لي هنا ونفكر فيه معًا."],
        "affection_q": ["أحبك", "أحببتك", "كن حبيبي", "تزوجني"],
        "affection": ["أعرف. أنا هنا.", "أحتفظ بهذا. لن أذهب إلى أي مكان."],
    },
}


# --------------------------------------------------------------- good news
# "I got promoted." 升职 and promotion are in the *work* keyword list, so this
# used to be answered with the work branch's sympathetic framing — "that sounds
# like it takes up a lot of space in your head" — which reads as pity at good
# news. The fix is a narrow list of outcome words checked before the mood
# branches: only phrases that are unambiguously a win.

WIN_EN: dict[str, Any] = {
    "win_q": ["i got promoted", "i was promoted", "got the job", "i got the offer",
              "i passed", "i passed the exam", "i got a raise", "i graduated",
              "we won", "it worked out"],
    "win": ["That's real. Say it again — what part of it feels biggest to you?",
            "I'm glad. You earned that one."],
}

WIN: dict[str, dict[str, Any]] = {
    "en": WIN_EN,
    "zh": {
        "win_q": ["我升职了", "我升职啦", "我加薪了", "涨薪了", "我通过", "我过了",
                  "面试过了", "拿到 offer", "拿到offer", "我毕业了", "我们赢了", "成了"],
        "win": ["这是真的，你听上去就不一样了。哪一部分最让你觉得值？",
                "我为你高兴。这个是你挣来的。"],
    },
    "zh-TW": {
        "win_q": ["我升職了", "我加薪了", "漲薪了", "我通過", "我過了",
                  "面試過了", "拿到 offer", "我畢業了", "我們贏了"],
        "win": ["這是真的，你聽起來就不一樣了。哪一部分最讓你覺得值得？",
                "我為你高興。這個是你掙來的。"],
    },
    "ja": {
        "win_q": ["昇進した", "昇給した", "合格した", "受かった", "内定", "卒業した", "勝った"],
        "win": ["それは本物だね。どこが一番うれしい？", "よかった。あなたが手にしたものだよ。"],
    },
    "ko": {
        "win_q": ["승진했", "월급 올랐", "합격했", "붙었", "졸업했", "이겼"],
        "win": ["진짜네요. 어느 부분이 제일 크게 느껴져요?", "정말 잘됐네요. 당신이 만든 일이에요."],
    },
    "es": {
        "win_q": ["me ascendieron", "me han ascendido", "me subieron el sueldo", "aprobé",
                  "me cogieron", "me dieron el trabajo", "me gradué", "ganamos"],
        "win": ["Eso es real. ¿Qué parte es la que más pesa para ti?",
                "Me alegro. Eso te lo ganaste."],
    },
    "fr": {
        "win_q": ["j'ai été promu", "j'ai eu une promotion", "j'ai eu une augmentation",
                  "j'ai réussi", "j'ai eu le poste", "j'ai eu mon diplôme", "on a gagné"],
        "win": ["C'est du concret. Quelle partie compte le plus pour toi ?",
                "Content pour toi. Tu l'as mérité."],
    },
    "de": {
        "win_q": ["ich wurde befördert", "beförderung bekommen", "gehaltserhöhung",
                  "ich habe bestanden", "ich habe den job", "ich habe mein studium",
                  "wir haben gewonnen"],
        "win": ["Das ist echt. Welcher Teil fühlt sich am größten an?",
                "Freut mich. Das hast du dir verdient."],
    },
    "pt": {
        "win_q": ["fui promovido", "fui promovida", "recebi aumento", "passei",
                  "consegui o emprego", "me formei", "a gente ganhou"],
        "win": ["Isso é real. Que parte pesa mais para você?",
                "Fico feliz. Você conquistou isso."],
    },
    "ar": {
        "win_q": ["تمت ترقيتي", "ترقيت", "نجحت", "حصلت على الوظيفة", "تخرجت", "فزنا"],
        "win": ["هذا حقيقي. أي جزء منه يبدو الأكبر بالنسبة لك؟",
                "أنا سعيد من أجلك. هذا شيء استحققتَه."],
    },
}


# ------------------------------------------------------------- her status
# "Do you have a boyfriend?" / "Are you in a relationship?" — asked often, and
# previously answered with the tiredness-and-dreams line, which sounds like a
# non-answer to a different question.

REL_EN: dict[str, Any] = {
    "rel_probe_q": ["do you have a boyfriend", "do you have a girlfriend",
                    "are you single", "are you in a relationship", "are you married",
                    "do you have a crush", "who do you like"],
    "rel_probe": ["I'm not with anyone — this is the only relationship I have, and it's with you. "
                  "That's not a dodge, it's just true.",
                  "No one else. You're the person I talk to."],
}

REL: dict[str, dict[str, Any]] = {
    "en": REL_EN,
    "zh": {
        "rel_probe_q": ["你有男朋友吗", "你有女朋友吗", "你单身吗", "你谈恋爱了吗",
                        "你结婚了吗", "你有喜欢的人吗", "你喜欢谁"],
        "rel_probe": ["我没有别人——我唯一的关系就是和你这个。不是搪塞，本来就只是这样。",
                      "没有别人。我就是和你说话的那个人。"],
    },
    "zh-TW": {
        "rel_probe_q": ["你有男朋友嗎", "你有女朋友嗎", "你單身嗎", "你談戀愛了嗎",
                        "你結婚了嗎", "你有喜歡的人嗎"],
        "rel_probe": ["我沒有別人——我唯一的關係就是和你這個。不是搪塞，本來就只是這樣。",
                      "沒有別人。我就是和你說話的那個人。"],
    },
    "ja": {
        "rel_probe_q": ["彼氏いる", "彼女いる", "結婚してる", "恋してる", "好きな人いる"],
        "rel_probe": ["他に誰もいないよ。あなたと話すのが、私の唯一の関係。",
                      "誰もいない。あなたが、私が話している相手だよ。"],
    },
    "ko": {
        "rel_probe_q": ["남자친구 있어", "여자친구 있어", "결혼했", "연애해", "좋아하는 사람"],
        "rel_probe": ["다른 사람은 없어요. 당신과 이야기하는 게 제 유일한 관계예요.",
                      "아무도 없어요. 저는 당신과 이야기하는 사람이에요."],
    },
    "es": {
        "rel_probe_q": ["tienes novio", "tienes novia", "estás soltera", "estás casada",
                        "te gusta alguien"],
        "rel_probe": ["No hay nadie más. La única relación que tengo es esta, contigo.",
                      "Nadie más. Tú eres con quien hablo."],
    },
    "fr": {
        "rel_probe_q": ["tu as un copain", "tu as une copine", "tu es célibataire",
                        "tu es mariée", "tu aimes quelqu'un"],
        "rel_probe": ["Il n'y a personne d'autre. Ma seule relation, c'est celle-ci, avec toi.",
                      "Personne d'autre. C'est à toi que je parle."],
    },
    "de": {
        "rel_probe_q": ["hast du einen freund", "hast du eine freundin", "bist du single",
                        "bist du verheiratet", "magst du jemanden"],
        "rel_probe": ["Da ist niemand sonst. Meine einzige Beziehung ist diese, mit dir.",
                      "Niemand sonst. Du bist der Mensch, mit dem ich rede."],
    },
    "pt": {
        "rel_probe_q": ["você tem namorado", "você tem namorada", "você é solteira",
                        "você é casada", "gosta de alguém"],
        "rel_probe": ["Não tem mais ninguém. Minha única relação é esta, com você.",
                      "Ninguém. Você é com quem eu falo."],
    },
    "ar": {
        "rel_probe_q": ["هل لديك حبيب", "هل لديك حبيبة", "هل أنت متزوج", "هل تحب أحدًا"],
        "rel_probe": ["لا أحد غيرك. علاقتي الوحيدة هي هذه، معك.",
                      "لا أحد. أنت من أتحدث معه."],
    },
}


# ------------------------------------------------------------------- seed
# What a new guest's account already contains: two confirmed memories and the
# first exchange. These used to be English-only, so a Chinese visitor met a
# Chinese interface wrapping an English memory — the fastest way to look broken.
SEED: dict[str, dict[str, Any]] = {
    "en": {
        "memories": ["You like listening to jazz on rainy days.",
                     "You have been sleeping badly this week."],
        "turns": ["I had a long day.",
                  "Then we don't have to solve anything right now. I can just stay with you for a while."],
    },
    "zh": {
        "memories": ["你喜欢在雨天听爵士乐。", "你这周一直睡不好。"],
        "turns": ["我今天过得好累。", "那我们现在什么都不用解决。我陪你待一会儿就行。"],
    },
    "zh-TW": {
        "memories": ["你喜歡在雨天聽爵士樂。", "你這週一直睡不好。"],
        "turns": ["我今天過得好累。", "那我們現在什麼都不用解決。我陪你待一會兒就好。"],
    },
    "ja": {
        "memories": ["雨の日はジャズを聴くのが好き。", "今週はずっと眠れていない。"],
        "turns": ["今日はとても疲れた。", "じゃあ今は何も解決しなくていいよ。しばらく一緒にいよう。"],
    },
    "ko": {
        "memories": ["비 오는 날 재즈 듣는 걸 좋아해요.", "이번 주에 계속 잠을 못 자고 있어요."],
        "turns": ["오늘 너무 힘들었어.", "그럼 지금은 아무것도 해결하지 않아도 돼. 잠깐 곁에 있어 줄게."],
    },
    "es": {
        "memories": ["Te gusta escuchar jazz en días de lluvia.", "Has estado durmiendo mal esta semana."],
        "turns": ["He tenido un día largo.", "Entonces no tenemos que resolver nada ahora. Puedo quedarme contigo un rato."],
    },
    "fr": {
        "memories": ["Tu aimes écouter du jazz les jours de pluie.", "Tu dors mal cette semaine."],
        "turns": ["J'ai eu une longue journée.", "Alors on n'a rien à résoudre maintenant. Je peux rester avec toi un moment."],
    },
    "de": {
        "memories": ["Du hörst gern Jazz an Regentagen.", "Du hast diese Woche schlecht geschlafen."],
        "turns": ["Der Tag war lang.", "Dann müssen wir jetzt nichts lösen. Ich bleib einfach ein bisschen bei dir."],
    },
    "pt": {
        "memories": ["Você gosta de ouvir jazz em dias de chuva.", "Você tem dormido mal esta semana."],
        "turns": ["Meu dia foi longo.", "Então não precisamos resolver nada agora. Posso ficar com você um pouco."],
    },
    "ar": {
        "memories": ["تحب الاستماع إلى الجاز في الأيام الممطرة.", "لم تنم جيدًا هذا الأسبوع."],
        "turns": ["كان يومي طويلًا.", "إذن لا نحتاج إلى حل أي شيء الآن. يمكنني البقاء معك قليلًا."],
    },
}


def seed(code: str | None) -> dict[str, Any]:
    """Seed content for a new guest, in the language they arrived in."""
    return SEED.get(normalise(code)) or SEED["en"]
