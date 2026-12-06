"""Add the demo-mode strings to all ten locale files (one-off, order-safe)."""
import io
import os
import re

ROOT = r"F:\withyou\web\js\i18n"

NEW = {
    "en": [
        ("welcome.demo", "Try it now — no signup"),
        ("welcome.demoStarting", "Opening your demo…"),
        ("welcome.demoStarted", "Your demo is ready. {name} is waiting."),
        ("welcome.demoNote",
         "A public demo. Guest sessions last {hours} hours, then the account and its audio are deleted."),
    ],
    "zh": [
        ("welcome.demo", "直接试用，不用注册"),
        ("welcome.demoStarting", "正在为你打开演示…"),
        ("welcome.demoStarted", "{name} 在等你了，演示已就绪。"),
        ("welcome.demoNote", "这是公开演示。访客账号保留 {hours} 小时，之后连同语音一起删除。"),
    ],
    "zh-TW": [
        ("welcome.demo", "直接試用，不用註冊"),
        ("welcome.demoStarting", "正在為你開啟示範…"),
        ("welcome.demoStarted", "{name} 在等你了，示範已就緒。"),
        ("welcome.demoNote", "這是公開示範。訪客帳號保留 {hours} 小時，之後連同語音一併刪除。"),
    ],
    "ja": [
        ("welcome.demo", "今すぐ試す（登録不要）"),
        ("welcome.demoStarting", "デモを準備しています…"),
        ("welcome.demoStarted", "デモの準備ができました。{name} が待っています。"),
        ("welcome.demoNote",
         "公開デモです。ゲストのセッションは {hours} 時間で、その後アカウントと音声は削除されます。"),
    ],
    "ko": [
        ("welcome.demo", "지금 바로 체험 (가입 없이)"),
        ("welcome.demoStarting", "데모를 준비하는 중…"),
        ("welcome.demoStarted", "데모가 준비됐어요. {name}, 지금 대화할 수 있어요."),
        ("welcome.demoNote",
         "공개 데모입니다. 게스트 세션은 {hours}시간 유지되며, 이후 계정과 음성은 삭제됩니다."),
    ],
    "es": [
        ("welcome.demo", "Pruébalo ahora — sin registro"),
        ("welcome.demoStarting", "Abriendo tu demo…"),
        ("welcome.demoStarted", "Tu demo está lista. {name} te espera."),
        ("welcome.demoNote",
         "Una demo pública. Las sesiones de invitado duran {hours} horas; después se borran la cuenta y sus audios."),
    ],
    "fr": [
        ("welcome.demo", "Essayer maintenant — sans inscription"),
        ("welcome.demoStarting", "Ouverture de votre démo…"),
        ("welcome.demoStarted", "Votre démo est prête. {name} vous attend."),
        ("welcome.demoNote",
         "Une démo publique. Les sessions invité durent {hours} heures, puis le compte et ses audios sont supprimés."),
    ],
    "de": [
        ("welcome.demo", "Jetzt ausprobieren — ohne Anmeldung"),
        ("welcome.demoStarting", "Deine Demo wird geöffnet…"),
        ("welcome.demoStarted", "Deine Demo ist bereit. {name} wartet auf dich."),
        ("welcome.demoNote",
         "Eine öffentliche Demo. Gastsitzungen laufen {hours} Stunden, danach werden Konto und Audios gelöscht."),
    ],
    "pt": [
        ("welcome.demo", "Experimente agora — sem cadastro"),
        ("welcome.demoStarting", "Abrindo sua demonstração…"),
        ("welcome.demoStarted", "Sua demo está pronta. {name} está esperando."),
        ("welcome.demoNote",
         "Uma demo pública. Sessões de convidado duram {hours} horas; depois, a conta e os áudios são apagados."),
    ],
    "ar": [
        ("welcome.demo", "جرّبه الآن — دون تسجيل"),
        ("welcome.demoStarting", "جارٍ فتح العرض التجريبي…"),
        ("welcome.demoStarted", "عرضك التجريبي جاهز. {name} في انتظارك."),
        ("welcome.demoNote",
         "عرض تجريبي عام. تدوم جلسات الضيوف {hours} ساعات، ثم يُحذف الحساب ومقاطعه الصوتية."),
    ],
}

RATE = {
    "en": "Too many requests from this address. Wait a moment and try again.",
    "zh": "这个地址请求太频繁了，稍等一下再试。",
    "zh-TW": "這個位址請求太頻繁了，稍等一下再試。",
    "ja": "このアドレスからのリクエストが多すぎます。少し待ってからやり直してください。",
    "ko": "이 주소에서 요청이 너무 많습니다. 잠시 후 다시 시도해 주세요.",
    "es": "Demasiadas solicitudes desde esta dirección. Espera un momento y vuelve a intentarlo.",
    "fr": "Trop de requêtes depuis cette adresse. Patientez un instant puis réessayez.",
    "de": "Zu viele Anfragen von dieser Adresse. Warte kurz und versuch es erneut.",
    "pt": "Muitas solicitações deste endereço. Espere um momento e tente de novo.",
    "ar": "طلبات كثيرة جدًا من هذا العنوان. انتظر قليلًا ثم حاول مرة أخرى.",
}


def q(s: str) -> str:
    return s.replace("\\", "\\\\").replace("'", "\\'")


for code, pairs in NEW.items():
    path = os.path.join(ROOT, code + ".js")
    with io.open(path, encoding="utf-8") as fh:
        lines = fh.readlines()

    # 1) welcome.* block, right after the welcome.note line so every locale
    #    keeps en.js's key order.
    idx = next(i for i, l in enumerate(lines) if l.lstrip().startswith("'welcome.note':"))
    block = ["  '%s': '%s',\n" % (k, q(v)) for k, v in pairs]
    lines[idx + 1:idx + 1] = block

    # 2) apiError.RATE_LIMITED after the last apiError key.
    last = max(i for i, l in enumerate(lines) if l.lstrip().startswith("'apiError."))
    lines.insert(last + 1, "  'apiError.RATE_LIMITED': '%s',\n" % q(RATE[code]))

    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.writelines(lines)
    print("\\r\\n".replace("\\r\\n", "") + code, "ok")
