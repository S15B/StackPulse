"""Словарь технологий и выражений из русскоязычных описаний вакансий."""

import re
from functools import lru_cache

VERSION = "1.2"
PRODUCTS = """
SQLAlchemy|Flask|asyncio|ORM|SCCM|OSI|Atlassian|ГЛОНАСС|Pydantic|Pyramid|aiohttp|Alembic|Express.js|NestJS|SvelteKit|Podman|Argo CD|Docker Swarm|JupyterLab|Kotlin Multiplatform|OpenStack|FastText|spaCy|Asterisk|Eltex|Huawei|UserGate|OpenShift|Helm|GitOps|IaC|Loki|MinIO|ELK|Kibana|RHEL|FTP|macOS|GitFlow|Bitbucket|SVN|Markdown|DeepSeek|Kandinsky|Superset|Data Vault|DWH|Tarantool|ActiveMQ|XSD|Draw.io|VBA|WMS|ЗУП|СКД|БСП|УПП|InDesign|After Effects|ASP.NET|MVC|Entity Framework|Visual Studio|Celery|Seaborn|Qt|SoapUI|SPI|UART|I2C|I2S|Keil|Verilog|FreeRTOS|MATLAB|RS-485|Xilinx|Modbus|SLA|Waterfall|SOLID|SEO
TensorFlow|Keras|OpenCV|NLP|LLM|DAX|ETL|Jira|Selenium|Postman|REST|GraphQL|RabbitMQ|GitLab|Jenkins|Zabbix|Cisco|Unity|Kotlin|Swift|Rust|BPMN|UML|AutoCAD|Java|Git|Docker|Kafka|Excel|React|Redis|Django|FastAPI|PHP|MySQL|Angular|MongoDB|Spark|Hadoop|Airflow|ClickHouse|Bash|Oracle|Figma|HTML|CSS|Spring|Pandas|PyTorch|Elasticsearch|Grafana|Ansible|Terraform
DHCP|DNS|VPN|VLAN|WAN|NAT|SNMP|OSPF|BGP|RDP|SSH|SIP|VoIP|Ethernet|FortiGate|Juniper|Ubiquiti|Veeam|Proxmox|VMware|ESXi|VirtualBox|KVM|Docker Compose|Nginx|Apache|PowerShell|Ubuntu|Debian|CentOS|Unix|FreeBSD|Samba|GPO|LDAP|Exchange|SharePoint|Outlook|WSUS|IIS|Prometheus|Kaspersky|Dr.Web|ViPNet|DLP|IDS|IPS|NGFW|SIEM|SOC|WAF|EDR|СКУД|СКЗИ|СЗИ|КИИ|КриптоПро|Secret Net|Dallas Lock
SQLite|MariaDB|PL/SQL|T-SQL|NoSQL|Cassandra|Greenplum|HDFS|Airbyte|Flink|Hive|dbt|Jupyter|Matplotlib|CatBoost|XGBoost|LightGBM|NumPy|SciPy|Transformers|ChatGPT|GigaChat|YandexGPT|RAG|MLOps|Tableau|DataLens|Qlik|Power Query|SAP|ERP|CRM|JSON|XML|REST API|SOAP|gRPC|Swagger|OpenAPI|WebSocket|HTTP|HTTPS|API|GitHub|Confluence|Scrum|Agile|Kanban|ITIL|ITSM|Redmine|JMeter|Pytest|Playwright|Allure|JUnit|TestRail|Jest|JVM|Scala|Hibernate|Maven|Gradle|Symfony|Laravel|Bootstrap|Redux|Svelte|jQuery|Dart|Flutter|Android|iOS|Xcode|Delphi|Assembler|Linux Mint|ALT Linux|РЕД ОС|SCADA|HMI|Siemens|STM32|Arduino|SolidWorks|Revit|КОМПАС-3D|Photoshop|Illustrator|CorelDRAW|Word|Visio|PowerPoint|Yandex Cloud|AWS|Azure
"""

# Более длинные имена имеют приоритет при пересечении с короткими.
TECH = {
    "GPO": r"gpo|group policy|группов\w* политик\w*",
    "CSS": r"css3?",
    "HTML": r"html5?",
    "Python": r"python(?:\s?3(?:\.\d+)?)?|питон",
    "PostgreSQL": r"postgres(?:ql)?|постгрес(?:ql)?",
    "Kubernetes": r"kubernetes|k8s|кубернетес",
    "JavaScript": r"javascript|(?<!\.)js",
    "TypeScript": r"typescript|(?<!\.)ts",
    "1С": r"1[сc](?:8(?:\.\d)?)?",
    "C++": r"[cс]\+\+\d*",
    "C#": r"[cс]#|c sharp",
    "Go": r"golang|(?-i:GO|Go)|(?<=на )go|(?<=язык )go",
    "Pyramid": r"pyramid(?!\s+of\s+test)",
    "Linux Mint": r"linux\s+mint",
    "Vue": r"vue(?:\.js)?",
    "Node.js": r"node\.?js",
    "Next.js": r"next\.?js",
    ".NET": r"\.net(?: core)?|dotnet",
    "MS SQL Server": r"ms\s*sql(?: server)?|microsoft sql server|sql server",
    "SQL": r"sql",
    "Linux": r"linux|линукс\w*",
    "Windows": r"windows|виндовс|win(?:7|10|11|32|64)",
    "Astra Linux": r"astra\s?linux|астра линукс",
    "Active Directory": r"active\s*directory|ad ds|(?-i:AD)",
    "MS Office": r"(?:(?:ms|microsoft|мс)\s*office|office 365|майкрософт офис)",
    "TCP/IP": r"tcp\s*/\s*ip|tcpip",
    "IP-телефония": r"ip[- ]телефони\w*",
    "Wi-Fi": r"wi[ -]?fi",
    "Hyper-V": r"hyper[- ]?v",
    "MikroTik": r"mikrotik|микротик",
    "Power BI": r"power\s?bi",
    "Битрикс": r"(?:bitrix|битрикс)(?:24)?",
    "Scikit-learn": r"scikit[- ]learn|sklearn",
    "CI/CD": r"ci\s*/\s*cd",
    "ЧПУ": r"чпу|cnc",
    "ПЛК": r"плк|plc",
    "АСУ ТП": r"асу\s*тп",
    "Электронная подпись": r"эцп|укэп|электронн\w* (?:цифров\w* )?подпис\w*",
}
for line in PRODUCTS.strip().splitlines():
    for name in line.split("|"):
        TECH.setdefault(name, re.escape(name))
PRACTICE = {
    "Администрирование систем": r"администрировани\w* (?:информационн\w* |компьютерн\w* |корпоративн\w* )?систем\w*",
    "Обслуживание ПО": r"(?:обслуживани\w*|сопровождени\w*) (?:прикладн\w* )?(?:программн\w* обеспечени\w*|(?-i:ПО))",
    "Настройка рабочих мест": r"(?:настройк\w*|установк\w*|подготовк\w*|обслуживани\w*) (?:автоматизированн\w* )?рабоч\w* мест\w*",
    "Обслуживание компьютеров": r"(?:обслуживани\w*|подготовк\w*|настройк\w*|поддержани\w*|обслужива\w*|ремонт\w*) (?:и (?:ремонт|настройк\w*) )?(?:компьютер\w*|пк|вычислительной техники|электронной техники|рабочих станций)",
    "Поддержка клиентов": r"входящ\w* (?:звонк\w*|обращени\w*)|консультир\w* (?:клиент\w*|абонент\w*)|сообщени\w* пользовател\w*",
    "Обработка заявок": r"(?:при[её]м\w*|регистраци\w*|обработк\w*|выполнени\w*) (?:и обработк\w* )?заявок",
    "Видеонаблюдение": r"видеонаблюдени\w*",
    "Кабельные системы": r"скс|кабельн\w* (?:сет\w*|систем\w*)",
    "Аттестация систем": r"аттестац\w* (?:объект\w* информатизаци\w*|информационн\w* систем\w*)",
    "Контроль доступа": r"несанкционированн\w* доступ\w*|контрол\w* доступа",
    "Защита информации": r"техническ\w* защит\w* информаци\w*|средств\w* защит\w* информаци\w*|защит\w* информаци\w* от",
    "ООП": r"ооп|объектно[- ]ориентированн\w* программировани\w*",
    "Микросервисы": r"микросервис\w*|microservices?",
    "Паттерны проектирования": r"(?:паттерн\w*|шаблон\w*) проектирования|design patterns?",
    "Управление проектами": r"управлени\w* проектами|project management",
    "Пользовательские инструкции": r"(?:пользовательск\w* инструкци\w*|инструкци\w* (?:для )?пользовател\w*)",
    "Тестовая документация": r"тестов\w* документаци\w*",
    "User Story": r"user stor(?:y|ies)",
    "Use Case": r"use cases?",
    "Требования ФСТЭК": r"(?:требовани\w*|приказ\w*|норматив\w*|документ\w*) (?:регулятора )?фстэк",
    "Локальные сети": r"лвс|lan|локальн\w* (?:вычислительн\w* |компьютерн\w* )?сет\w*",
    "Компьютерные сети": r"компьютерн\w* сет\w*|сет\w* передач\w* данных",
    "Сетевое оборудование": r"сетев\w* (?:оборудован\w*|устройств\w*)|маршрутизатор\w*|коммутатор\w*",
    "Маршрутизация": r"маршрутизаци\w*",
    "Серверы": r"сервер(?:а|ов|ы|е|ах|ам|ами|у|ом)?|серверн\w* оборудован\w*",
    "Виртуализация": r"виртуализаци\w*|виртуальн\w* машин\w*",
    "Резервное копирование": r"резервн\w* (?:копирова\w*|копи\w*)|б[эе]кап\w*|backups?",
    "Восстановление данных": r"восстановлени\w* (?:баз\w* )?данных",
    "Мониторинг систем": r"мониторинг\w* (?:работы |состояния )?(?:инфраструктур\w*|сет\w*|сервер\w*|систем\w*|оборудовани\w*|бд)",
    "Операционные системы": r"операционн\w* систем\w*|(?-i:ОС)",
    "Установка ПО": r"(?:установ\w*|инсталл\w*|настро[йи]\w*|обновлени\w*) (?:и настройк\w* )?(?:аппаратн\w* и )?(?:программн?\w* обеспечени\w*|программ|(?-i:ПО))",
    "Оргтехника": r"оргтехник\w*|офисн\w* техник\w*|принтер\w*|мфу|периферийн\w* устройств\w*",
    "Ремонт оборудования": r"(?:ремонт\w*|диагностик\w*) (?:и ремонт\w* )?(?:пк|компьютер\w*|оборудовани\w*|техник\w*|эвм|оргтехник\w*)",
    "Поддержка пользователей": r"(?:поддержк\w*|консультировани\w*|обучени\w*|помощ\w*) (?:конечн\w* )?пользовател\w*|техническ\w* поддержк\w* (?:работник\w*|сотрудник\w*)|help[ -]?desk|service[ -]?desk",
    "Управление доступом": r"прав\w* доступа|разграничени\w* доступа|уч[её]тн\w* запис\w*|управлени\w* доступом",
    "Антивирусная защита": r"антивирус\w*",
    "Защита персональных данных": r"пдн|испдн|152[- ]?фз|защит\w* персональн\w* данных",
    "Межсетевые экраны": r"межсетев\w* экран\w*|firewalls?|брандмауэр\w*",
    "Защита от утечек": r"(?:от |предотвращени\w* )утеч\w*|канал\w* утечки",
    "Анализ уязвимостей": r"(?:анализ\w*|сканировани\w*|выявлени\w*) уязвимост\w*",
    "Реагирование на инциденты": r"(?:реагировани\w* на |расследовани\w* |обработк\w* |устранени\w* )инцидент\w*",
    "Базы данных": r"баз\w* данных|субд|(?-i:БД)",
    "Анализ данных": r"анализ\w* (?:больших |статистическ\w* )?данных|статистическ\w* анализ\w*",
    "Визуализация данных": r"визуализаци\w* данных|дашборд\w*|dashboard\w*",
    "Сбор требований": r"(?:сбор\w*|анализ\w*|выявлени\w*|формализаци\w*) (?:бизнес[- ]|функциональн\w* )?требовани\w*",
    "Бизнес-процессы": r"бизнес[- ]процесс\w*",
    "Технические задания": r"техническ\w* задан\w*|(?-i:ТЗ)",
    "Техническая документация": r"(?:техническ\w*|проектн\w*|эксплуатационн\w*) документаци\w*",
    "Разработка ПО": r"(?:разработк\w*|разрабатыва\w*) (?:прикладн\w* )?(?:программ(?:ы|у|ное обеспечение|ного обеспечения)?|приложени\w*|сервис\w*|(?-i:ПО))",
    "Отладка": r"отладк\w*|отлажива\w*",
    "Алгоритмы": r"алгоритм\w*",
    "Автотесты": r"автотест\w*|автоматизаци\w* тестировани\w*|автоматизированн\w* тестировани\w*",
    "Ручное тестирование": r"ручн\w* тестировани\w*|тест[- ]кейс\w*",
    "Машинное обучение": r"машинн\w* обучени\w*|machine learning",
    "Нейросети": r"нейросет\w*|нейронн\w* сет\w*",
    "Генеративный ИИ": r"генеративн\w* (?:модел\w*|ии)|генераци\w* (?:текст\w*|изображени\w*)|промпт\w*",
    "Компьютерное зрение": r"компьютерн\w* зрени\w*|computer vision",
}


def compile_patterns(vocab):
    return [
        (name, re.compile(r"(?<!\w)(?:" + p + r")(?!\w)", re.IGNORECASE))
        for name, p in vocab.items()
    ]


# Для названий технологий используем одно выражение, чтобы SQL не дублировал MS SQL Server.
_names = [k for k, v in TECH.items() if re.escape(k) != v]
_simple = {k.casefold(): k for k in TECH if k not in _names}
_special = "|".join(f"(?P<t{i}>{TECH[name]})" for i, name in enumerate(_names))
_literal = "|".join(re.escape(k) for k in sorted(_simple, key=len, reverse=True))
_products = re.compile(
    r"(?<!\w)(?:" + _special + "|" + _literal + r")(?!\w)", re.IGNORECASE
)
_tasks = compile_patterns(PRACTICE)
_parts = re.compile(
    r"[\n;!?•]|,\s*(?=но |а также |опыт |без опыта )|\.(?=\s|$)|,\s*(?=желательно|обязательно)",
    re.IGNORECASE,
)
_neg = re.compile(
    r"не требу|не использу|не нуж|без опыта (?:работы )?с ", re.IGNORECASE
)


_boundary = re.compile(r",\s*|\s+(?:и|но|а)\s+", re.IGNORECASE)
_predicate = re.compile(
    r"\b(?:обязател|требу|желател|нуж|необходим|использу|приветству|будет плюсом)",
    re.IGNORECASE,
)


def clauses(value):
    for part in _parts.split(value):
        if not _neg.search(part):
            yield part
            continue
        # У перечисления может быть одно общее отрицание.
        for group in re.split(r",?\s+(?:но|а)\s+", part, flags=re.IGNORECASE):
            if not _neg.search(group):
                yield group
                continue
            current = []
            marked = False
            for piece in _boundary.split(group):
                marker = bool(_neg.search(piece) or _predicate.search(piece))
                if marked and (
                    marker
                    or re.search(
                        r"(?:обязател\w*|желател\w*|нуж\w*|требу\w*|будет плюсом)\s*$",
                        current[-1],
                        re.IGNORECASE,
                    )
                ):
                    if not _neg.search(" ".join(current)):
                        yield ", ".join(current)
                    current = []
                current.append(piece)
                marked = marker or (marked and len(current) > 1)
            if not _neg.search(" ".join(current)):
                yield ", ".join(current)


def mentions(text):
    for m in _products.finditer(text):
        yield (
            (
                _names[int(m.lastgroup[1:])]
                if m.lastgroup
                else _simple.get(m.group().casefold(), m.group())
            ),
            m,
        )
    for name, regex in _tasks:
        for m in regex.finditer(text):
            yield name, m


@lru_cache(maxsize=256)
def extract(title, text):
    evidence = {}
    for source, value in [("Название", title), ("Описание", text)]:
        for part in clauses(value):
            if not part.strip():
                continue
            for name, m in mentions(part):
                if source == "Название" and name in PRACTICE:
                    continue
                if name not in evidence:
                    evidence[name] = {
                        "source": source,
                        "phrase": m.group(),
                        "kind": "Практика" if name in PRACTICE else "Технология",
                    }
    return evidence


def skills(text):
    return sorted(extract("", text))
