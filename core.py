import html
import json
import math
import re
from collections import Counter
from functools import lru_cache

from lexicon import extract, skills
from skill_model import skill_evidence

__all__ = [
    "analyze",
    "classify",
    "clean",
    "document",
    "extract",
    "normalize",
    "predict",
    "salary",
    "skills",
]


def salary(value):
    try:
        n = int(float(value))
        return n if 0 < n < 100_000_000 else 0
    except (ValueError, TypeError, OverflowError):
        return 0


def clean(text):
    text = re.sub("<[^>]+>", " ", html.unescape(text))
    return re.sub(r"[\w.+-]+@[\w.-]+|\+?[78](?:[ ()\-]*\d){10}\b", "[контакт]", text)[
        :8000
    ]


def normalize(v):
    uid = v.get("id")
    title = v.get("job-name")
    if type(uid) is int:
        uid = str(uid)
    if (
        not isinstance(uid, str)
        or not uid.strip()
        or not isinstance(title, str)
        or not title.strip()
    ):
        raise ValueError("Нет ID или названия")
    region = (v.get("region") or {}).get("name") or "—"
    url = v.get("vac_url") or ""
    date = v.get("creation-date") or ""
    if not all(isinstance(x, str) for x in (region, url, date)):
        raise ValueError("Неверный формат полей вакансии")
    req = v.get("requirement") or {}
    tags = v.get("skills") or []
    if not isinstance(tags, list):
        tags = [tags]
    tags = [
        (x.get("name") or x.get("skillName") or x.get("skill_name") or "")
        if isinstance(x, dict)
        else str(x)
        for x in tags
    ]
    text = "\n".join(
        str(x or "")
        for x in [
            v.get("duty"),
            req.get("qualification"),
            req.get("education"),
            ", ".join(tags),
        ]
    )
    return {
        "id": uid.strip(),
        "title": title.strip(),
        "region": region,
        "text": clean(text),
        "url": url,
        "low": salary(v.get("salary_min")),
        "high": salary(v.get("salary_max")),
        "date": date,
        "modified": v.get("date_modify", ""),
    }


ROLE_TOKEN = r"(?u)(?<!\w)(?:\.net\b|[cс](?:\+\+|#)\d*|(?:node|vue|next)\.js\b|ci/cd\b|\w\w+\b|r\b)"


def document(r):
    return (r["title"] + " ") * 3 + r["text"]


@lru_cache
def model():
    with open("data/model.json", encoding="utf8") as f:
        return json.load(f)


# Явно названная профессия имеет приоритет над прогнозом по всему описанию.
titles = [
    (r"\bчпу\b|\bcnc\b", "Программист ЧПУ"),
    (
        r"администратор[ау]?\s+(?:баз\w* данных|бд|субд)|\bdba\b|database administrator",
        "Администратор БД",
    ),
    (
        r"сетевой инженер|инженер (?:по )?(?:сетям|сетевой инфраструктур)|network engineer",
        "Сетевой инженер",
    ),
    (r"системн\w* аналитик|system[s]? analyst", "Системный аналитик"),
    (
        r"бизнес[- ]аналитик|аналитик бизнес[- ]процесс|business analyst",
        "Бизнес-аналитик",
    ),
    (r"технический писатель|technical writer", "Технический писатель"),
    (r"full[ -]?stack|фул[л]?ст[еэ]к", "Fullstack"),
    (
        r"\b(?:android|ios|flutter)\b|мобильн\w* приложени|mobile developer",
        "Мобильная разработка",
    ),
    (
        r"встраиваем\w+ систем|\bembedded\b|микроконтроллер|прошивок",
        "Встраиваемые системы",
    ),
    (r"асу тп|программист плк", "Промышленная автоматизация"),
    (r"data scient|дата[- ]сайентист", "Data Scientist"),
    (r"\bmlops\b", "MLOps"),
    (
        r"специалист по работе с (?:нейросет|искусственн|системами искусственн)|оператор нейросет|промпт[- ]инженер",
        "Специалист по применению ИИ",
    ),
    (
        r"руководитель (?:ит[- ]|it[- ])?проект|менеджер (?:ит[- ]|it[- ])?проект|project manager",
        "Руководитель проекта",
    ),
    (
        r"начальник отдела информационных технологий|директор (?:по )?(?:ит|it)|руководитель (?:отдела )?(?:ит|it)\b",
        "Управление ИТ",
    ),
    (
        r"архитектор (?:управления технологий|по\b|решений|информационн)|системный архитектор|solution architect",
        "Архитектор",
    ),
    (r"\b(ui|ux)\b|веб[- ]дизайнер|дизайнер интерфейс", "Дизайнер"),
    (r"аналитик 1[сc]|консультант 1[сc]", "Консультант 1С"),
    (
        r"(?:программист|разработчик|developer).{0,30}1[сc]|1[сc].{0,20}(?:программист|разработчик)",
        "Разработчик 1С",
    ),
    (
        r"\bml\b|machine learning|машинн\w* обучени|искусственн\w* интеллект|нейросет",
        "ML-инженер",
    ),
    (
        r"data engineer|дата[- ]инженер|инженер данных|инженер по данным",
        "Инженер данных",
    ),
    (r"\bqa\b|тестиров", "QA-инженер"),
    (r"devops|девопс|\bsre\b", "DevOps"),
    (r"front.?end|фронт.?енд|фронт.?энд", "Frontend"),
    (r"back.?end|б[эе]к.?енд|б[эе]к.?энд", "Backend"),
    (r"аналитик данных|data analyst", "Аналитик данных"),
    (r"системн\w+ администратор|сисадмин", "Системный администратор"),
    (r"информационной безопасности|защите информации", "Информационная безопасность"),
    (
        r"технической поддержки|техподдержки|help[ -]?desk|service[ -]?desk",
        "Техническая поддержка",
    ),
]


# Здесь важна полная должность, включая подразделение.
full_titles = [
    (
        r"^(?:грузчик|мерч[еа]ндайзер|врач-методист|сторож|упаковщик|уборщик|охранник|столяр|дворник|подсобный рабочий|рабочий по благоустройству|машинист котельной|дорожно-путевой рабочий|культорганизатор|оперуполномоченный|следователь)\b",
        "Вне ИТ",
    ),
    (
        r"(?:начальник|заведующ\w*|руководитель) (?:отдел\w*|службы) (?:ит\b|it\b|информационн\w* (?:технолог|систем))|(?:ит|it) директор|team lead|тимлид",
        "Управление ИТ",
    ),
    (r"менеджер продукта|product manager|product owner", "Менеджер продукта"),
    (
        r"поддержки пользователей|отдела поддержки государственных|оператор [12]-й линии",
        "Техническая поддержка",
    ),
    (
        r"архитектор (?:данных|государственных информационных|ит\b)|пресейл-архитектор|корпоративный архитектор",
        "Архитектор",
    ),
    (
        r"^(?:педагог|методист|преподаватель).{0,80}(?:программирован|информационн\w* технолог|it\b|ит\b)",
        "Обучение ИТ",
    ),
    (
        r"(?:отдела информационной безопасности|по комплексной защите информации|техническая защита информации)",
        "Информационная безопасность",
    ),
    (r"(?:консультант по (?:ит|it|информационн))", "ИТ-консультант"),
    (r"специалист по внедрению ии", "Специалист по применению ИИ"),
]

duties = [
    (
        r"администрировани\w* (?:компьютерных сетей|серверов|локальн\w* сет\w*)|обеспечение бесперебойной работы (?:компьютерной техники|персональных компьютеров)|настройк\w* сетевого оборудования",
        "Системный администратор",
    ),
    (
        r"техническ\w* поддержк\w* (?:пользовател|сотрудник)|консультировани\w* пользовател|help[ -]?desk",
        "Техническая поддержка",
    ),
    (
        r"разработк\w* (?:и сопровождение по|программного обеспечения|веб-ресурсов|программных модулей)|создание сайтов",
        "Разработка",
    ),
    (r"моделировани\w* бизнес-процессов", "Бизнес-аналитик"),
    (
        r"средств\w* защиты информации|защит\w* персональных данных",
        "Информационная безопасность",
    ),
]


def technical_role(title, text):
    """Уточняем общие должности только по явно указанной работе в ИТ."""
    if re.search(r"\b(?:iam|sso)\b", title, re.IGNORECASE) and re.search(
        r"управлени\w* (?:идентификаци\w* и )?доступом|управлени\w* (?:учётными|учетными) записями",
        text,
        re.IGNORECASE,
    ):
        return "Информационная безопасность"
    if not re.search(
        r"\b(?:инженер|техник|специалист|программист)\b", title, re.IGNORECASE
    ):
        return None
    for expr, role in (
        (
            r"администрировани\w* (?:и поддержк\w* )?сетевого оборудования",
            "Сетевой инженер",
        ),
        (
            r"(?:работа|обязанности|функции) системного администратора|системное администрирование [^\n.]{0,40}серверов",
            "Системный администратор",
        ),
        (
            r"(?:создание|разработка) (?:и тестирование )?программных (?:приложений|модулей)",
            "Разработка",
        ),
        (
            r"диагностика и устранение неисправностей (?:пк|компьютеров)|техническая поддержка (?:сотрудников|пользователей) (?:компьютерной техники|по вопросам работы с по\b)",
            "Техническая поддержка",
        ),
    ):
        if re.search(expr, text, re.IGNORECASE):
            return role
    return None


def fullstack_role(title):
    # Fullstack может относиться к тестированию или аналитике.
    if re.search(r"\bqa\b|тестиров", title, re.IGNORECASE):
        return "QA-инженер"
    if re.search(r"\bаналитик\b|analyst", title, re.IGNORECASE):
        return "Системный аналитик"
    return "Fullstack"


def classify(r):
    full = " ".join(r["title"].split())
    for expr, name in full_titles:
        if re.search(expr, full, re.IGNORECASE):
            return name
    title = re.split(
        r"\s+(?:отдела|департамента|подразделения|службы|центра)\s+",
        full,
        maxsplit=1,
        flags=re.IGNORECASE,
    )[0]
    if re.search("применение ии для работы", r["text"], re.IGNORECASE) and re.search(
        "специалист по искусственному интеллекту", title, re.IGNORECASE
    ):
        return "Специалист по применению ИИ"
    for expr, name in titles:
        if re.search(expr, title, re.IGNORECASE):
            return fullstack_role(title) if name == "Fullstack" else name
    prediction = predict(r)
    if prediction in ("Вне ИТ", "Другое"):
        specific = technical_role(title, r["text"])
        if specific:
            return specific
    if prediction != "Другое":
        return prediction
    for expr, name in duties:
        if re.search(expr, r["text"], re.IGNORECASE):
            return name
    if re.search(r"программист|специалиста-разработчика", full, re.IGNORECASE):
        return "Разработка"
    if re.search(r"(?:ит|it)[ -]*аналитик", full, re.IGNORECASE):
        return "Системный аналитик"
    if re.search(
        r"\b(?:ит|it)[ -]*специалист|(?:специалист|инженер|техник).{0,60}(?:\bит\b|\bit\b|инфо(?:коммуникационн|рмационн)\w* (?:технолог|систем))|системный инженер",
        full,
        re.IGNORECASE,
    ):
        return "ИТ-специалист общего профиля"
    return prediction


def predict(r):
    labels, bias, weights = model()
    scores = bias.copy()
    norm = 0
    for word, count in Counter(re.findall(ROLE_TOKEN, document(r).lower())).items():
        if word in weights:
            idf, *coefs = weights[word]
            value = idf * (1 + math.log(count))
            norm += value**2
            for i, c in enumerate(coefs):
                scores[i] += c * value
    if not norm:
        return "Другое"
    return labels[
        max(
            range(len(labels)),
            key=lambda i: (scores[i] - bias[i]) / math.sqrt(norm) + bias[i],
        )
    ]


def analyze(r):
    return {
        "role": classify(r),
        "skills": sorted(skill_evidence(r["title"], r["text"])),
    }
