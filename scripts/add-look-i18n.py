"""Add avatar/look strings to all ten locale files (one-off, order-safe)."""
import io
import os

ROOT = r"F:\withyou\web\js\i18n"

# Every locale gets these in this order (and the same order as en.js, which is
# what the i18n gate compares key sequences against).
KEYS = [
    "look.eyebrow", "look.title", "look.sub",
    "look.hair", "look.hairColor", "look.skin", "look.background",
    "look.reset", "look.savedAuto", "look.saving", "look.saved", "look.saveFail",
    "meLook.eyebrow", "meLook.title", "meLook.sub",
    "meLook.photoTitle", "meLook.photoDesc", "meLook.upload", "meLook.useInitials",
    "meLook.drawnTitle", "meLook.drawnSub", "meLook.useDrawn",
    "meLook.uploading", "meLook.uploaded", "meLook.uploadFail",
    "meLook.savedPhoto", "meLook.savedDrawn", "meLook.savedInitials", "meLook.saveFail",
    "profile.myAvatar", "profile.myAvatarSub",
    "profile.companionLook", "profile.companionLookSub",
]

TEXT = {
"en": [
 "Her look", "Change her look", "Pick how {name} looks. Every choice is saved as you tap.",
 "Hair", "Hair colour", "Skin", "Background", "Start over",
 "Every change saves on its own.", "Saving…", "Saved", "Couldn’t save that. Try again.",
 "Your avatar", "Your avatar", "This is how you appear on your own profile.",
 "A photo", "Pick a picture. It’s cropped square and shrunk before it’s stored.",
 "Upload a photo", "Use my initials",
 "Or draw yourself", "Same choices as hers — no camera needed.",
 "Use this look", "Preparing…", "Photo updated", "That picture didn’t go through.",
 "Photo set", "Look saved", "Back to initials", "Couldn’t save your avatar.",
 "My avatar", "Photo or a drawn face", "Her look", "Change her hair and colours",
],
"zh": [
 "她的样子", "换个样子", "选 {name} 长什么样。每一下选择都会自动保存。",
 "发型", "发色", "肤色", "背景", "恢复默认",
 "每次改动都会自动保存。", "保存中…", "已保存", "没存上，再试一次。",
 "你的头像", "你的头像", "这是你在自己主页上显示的样子。",
 "换张照片", "选一张图片。会先裁成方形、缩小再保存。",
 "上传照片", "用我的缩写",
 "也可以自己画", "和她一样的几个选项，不用相机。",
 "就用这个样子", "处理中…", "照片已更新", "这张照片没能传上去。",
 "照片已设置", "样子已保存", "改回缩写", "头像没存上。",
 "我的头像", "照片或自己画的脸", "她的样子", "换发型和配色",
],
"zh-TW": [
 "她的樣子", "換個樣子", "選 {name} 長什麼樣子。每一下選擇都會自動儲存。",
 "髮型", "髮色", "膚色", "背景", "恢復預設",
 "每次改動都會自動儲存。", "儲存中…", "已儲存", "沒存上，再試一次。",
 "你的頭像", "你的頭像", "這是你在自己主頁上顯示的樣子。",
 "換張照片", "選一張圖片。會先裁成方形、縮小再儲存。",
 "上傳照片", "用我的縮寫",
 "也可以自己畫", "和她一樣的幾個選項，不用相機。",
 "就用這個樣子", "處理中…", "照片已更新", "這張照片沒能傳上去。",
 "照片已設定", "樣子已儲存", "改回縮寫", "頭像沒存上。",
 "我的頭像", "照片或自己畫的臉", "她的樣子", "換髮型和配色",
],
"ja": [
 "彼女の見た目", "見た目を変える", "{name} の見た目を選べます。選ぶたびに自動で保存します。",
 "髪型", "髪の色", "肌", "背景", "最初に戻す",
 "変更は自動で保存されます。", "保存中…", "保存しました", "保存できませんでした。もう一度お試しください。",
 "あなたのアイコン", "あなたのアイコン", "自分のプロフィールに表示される姿です。",
 "写真を使う", "画像を選ぶと、正方形に切り抜いて縮小してから保存します。",
 "写真をアップロード", "イニシャルを使う",
 "自分で描く", "彼女と同じ選択肢。カメラは要りません。",
 "この見た目にする", "準備中…", "写真を更新しました", "写真をアップロードできませんでした。",
 "写真を設定しました", "見た目を保存しました", "イニシャルに戻す", "アイコンを保存できませんでした。",
 "自分のアイコン", "写真、または描いた顔", "彼女の見た目", "髪型と色を変える",
],
"ko": [
 "그녀의 모습", "모습 바꾸기", "{name}의 모습을 골라 보세요. 고를 때마다 자동으로 저장돼요.",
 "머리 모양", "머리색", "피부", "배경", "처음으로",
 "변경 사항은 자동으로 저장돼요.", "저장 중…", "저장했어요", "저장하지 못했어요. 다시 시도해 주세요.",
 "내 프로필 사진", "내 프로필 사진", "내 프로필에 보이는 모습이에요.",
 "사진으로 설정", "사진을 고르면 정사각형으로 자르고 줄여서 저장해요.",
 "사진 올리기", "이니셜 사용",
 "직접 그리기", "그녀와 같은 선택지예요. 카메라가 필요 없어요.",
 "이 모습으로", "준비 중…", "사진을 바꿨어요", "사진을 올리지 못했어요.",
 "사진을 설정했어요", "모습을 저장했어요", "이니셜로 되돌리기", "프로필 사진을 저장하지 못했어요.",
 "내 프로필 사진", "사진 또는 직접 그린 얼굴", "그녀의 모습", "머리 모양과 색 바꾸기",
],
"es": [
 "Su aspecto", "Cambiar su aspecto", "Elige cómo se ve {name}. Se guarda con cada toque.",
 "Pelo", "Color de pelo", "Piel", "Fondo", "Empezar de nuevo",
 "Cada cambio se guarda solo.", "Guardando…", "Guardado", "No se pudo guardar. Inténtalo otra vez.",
 "Tu avatar", "Tu avatar", "Así apareces en tu propio perfil.",
 "Una foto", "Elige una imagen. Se recorta en cuadrado y se reduce antes de guardarla.",
 "Subir una foto", "Usar mis iniciales",
 "O dibújate", "Las mismas opciones que ella, sin cámara.",
 "Usar este aspecto", "Preparando…", "Foto actualizada", "La foto no se subió.",
 "Foto lista", "Aspecto guardado", "Volver a las iniciales", "No se pudo guardar tu avatar.",
 "Mi avatar", "Foto o cara dibujada", "Su aspecto", "Cambia su pelo y sus colores",
],
"fr": [
 "Son apparence", "Changer son apparence", "Choisissez l’apparence de {name}. Chaque choix est enregistré.",
 "Coiffure", "Couleur des cheveux", "Peau", "Fond", "Tout réinitialiser",
 "Chaque changement s’enregistre seul.", "Enregistrement…", "Enregistré",
 "Impossible d’enregistrer. Réessayez.",
 "Votre avatar", "Votre avatar", "Voici comment vous apparaissez sur votre profil.",
 "Une photo", "Choisissez une image. Elle est recadrée en carré et réduite avant d’être stockée.",
 "Importer une photo", "Utiliser mes initiales",
 "Ou dessinez-vous", "Les mêmes choix qu’elle, sans appareil photo.",
 "Garder cette apparence", "Préparation…", "Photo mise à jour", "La photo n’est pas passée.",
 "Photo choisie", "Apparence enregistrée", "Revenir aux initiales",
 "Impossible d’enregistrer votre avatar.",
 "Mon avatar", "Photo ou visage dessiné", "Son apparence", "Changer sa coiffure et ses couleurs",
],
"de": [
 "Ihr Aussehen", "Aussehen ändern", "Wähle, wie {name} aussieht. Jede Wahl wird sofort gespeichert.",
 "Haare", "Haarfarbe", "Haut", "Hintergrund", "Zurücksetzen",
 "Jede Änderung speichert sich selbst.", "Speichern…", "Gespeichert",
 "Konnte nicht speichern. Versuch es noch einmal.",
 "Dein Avatar", "Dein Avatar", "So erscheinst du in deinem Profil.",
 "Ein Foto", "Wähle ein Bild. Es wird quadratisch zugeschnitten und verkleinert, bevor es gespeichert wird.",
 "Foto hochladen", "Initialen verwenden",
 "Oder zeichne dich", "Dieselben Optionen wie bei ihr, ohne Kamera.",
 "So übernehmen", "Wird vorbereitet…", "Foto aktualisiert", "Das Foto kam nicht durch.",
 "Foto gesetzt", "Aussehen gespeichert", "Zurück zu den Initialen",
 "Dein Avatar konnte nicht gespeichert werden.",
 "Mein Avatar", "Foto oder gezeichnetes Gesicht", "Ihr Aussehen",
 "Haare und Farben ändern",
],
"pt": [
 "O jeito dela", "Mudar o jeito dela", "Escolha como {name} aparece. Cada escolha é salva na hora.",
 "Cabelo", "Cor do cabelo", "Pele", "Fundo", "Começar de novo",
 "Cada mudança é salva sozinha.", "Salvando…", "Salvo", "Não consegui salvar. Tente de novo.",
 "Seu avatar", "Seu avatar", "É assim que você aparece no seu perfil.",
 "Uma foto", "Escolha uma imagem. Ela é recortada em quadrado e reduzida antes de ser guardada.",
 "Enviar uma foto", "Usar minhas iniciais",
 "Ou desenhe você", "As mesmas opções dela, sem câmera.",
 "Usar este visual", "Preparando…", "Foto atualizada", "A foto não foi enviada.",
 "Foto definida", "Visual salvo", "Voltar às iniciais", "Não consegui salvar seu avatar.",
 "Meu avatar", "Foto ou rosto desenhado", "O jeito dela", "Mudar o cabelo e as cores",
],
"ar": [
 "مظهرها", "غيّر مظهرها", "اختر كيف تبدو {name}. كل اختيار يُحفظ فورًا.",
 "الشعر", "لون الشعر", "البشرة", "الخلفية", "البدء من جديد",
 "كل تغيير يُحفظ تلقائيًا.", "جارٍ الحفظ…", "تم الحفظ", "لم نتمكن من الحفظ. حاول مرة أخرى.",
 "صورتك", "صورتك", "هكذا تظهر في صفحتك.",
 "صورة", "اختر صورة. تُقص مربعة وتُصغَّر قبل حفظها.",
 "ارفع صورة", "استخدم الأحرف الأولى",
 "أو ارسم نفسك", "نفس الخيارات التي عندها، دون كاميرا.",
 "استخدم هذا المظهر", "جارٍ التحضير…", "تم تحديث الصورة", "لم تُرفع الصورة.",
 "تم تعيين الصورة", "تم حفظ المظهر", "العودة إلى الأحرف", "تعذّر حفظ صورتك.",
 "صورتي", "صورة أو وجه مرسوم", "مظهرها", "غيّر شعرها وألوانها",
],
}

ERR = {
 "en": ("That photo is too large to keep.", "Use a JPEG, PNG or WebP image."),
 "zh": ("这张照片太大，存不下。", "请用 JPEG、PNG 或 WebP 图片。"),
 "zh-TW": ("這張照片太大，存不下。", "請用 JPEG、PNG 或 WebP 圖片。"),
 "ja": ("写真が大きすぎて保存できません。", "JPEG、PNG、WebP のいずれかを使ってください。"),
 "ko": ("사진이 너무 커서 저장할 수 없어요.", "JPEG, PNG, WebP 이미지를 사용해 주세요."),
 "es": ("La foto es demasiado grande para guardarla.", "Usa una imagen JPEG, PNG o WebP."),
 "fr": ("La photo est trop lourde pour être conservée.", "Utilisez une image JPEG, PNG ou WebP."),
 "de": ("Das Foto ist zu groß zum Speichern.", "Verwende ein JPEG-, PNG- oder WebP-Bild."),
 "pt": ("A foto é grande demais para guardar.", "Use uma imagem JPEG, PNG ou WebP."),
 "ar": ("الصورة كبيرة جدًا للحفظ.", "استخدم صورة JPEG أو PNG أو WebP."),
}


def q(s: str) -> str:
    return s.replace("\\", "\\\\").replace("'", "\\'")


for code, values in TEXT.items():
    assert len(values) == len(KEYS), (code, len(values))
    path = os.path.join(ROOT, code + ".js")
    with io.open(path, encoding="utf-8") as fh:
        lines = fh.readlines()

    idx = next(i for i, l in enumerate(lines) if l.lstrip().startswith("'welcome.note':"))
    block = ["  '%s': '%s',\n" % (k, q(v)) for k, v in zip(KEYS, values)]
    lines[idx + 1:idx + 1] = block

    last = max(i for i, l in enumerate(lines) if l.lstrip().startswith("'apiError."))
    big, fmt = ERR[code]
    lines.insert(last + 1, "  'apiError.IMAGE_TOO_LARGE': '%s',\n" % q(big))
    lines.insert(last + 2, "  'apiError.UNSUPPORTED_IMAGE': '%s',\n" % q(fmt))

    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.writelines(lines)
    print(code, "ok")
