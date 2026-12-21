import unittest

from core import classify, normalize, skills


class Review(unittest.TestCase):
    def test_explicit_job_before_fullstack(self):
        for title, role in [
            ("Fullstack QA-инженер", "QA-инженер"),
            ("QA-инженер (Fullstack с уклоном в автоматизацию)", "QA-инженер"),
            ("Fullstack-аналитик", "Системный аналитик"),
            ("Fullstack разработчик", "Fullstack"),
        ]:
            with self.subTest(title=title):
                self.assertEqual(classify({"title": title, "text": ""}), role)

    def test_outside_market(self):
        from analytics import is_it

        for title in [
            "Фельдшер ФАП",
            "Методист",
            "Аналитик валютного риска",
            "Руководитель тестирования маркетинговых гипотез",
            "Руководитель группы вирусных векторов",
        ]:
            self.assertFalse(is_it({"title": title, "role": "Аналитик данных"}))
        self.assertTrue(
            is_it({"title": "Разработчик финансовых систем", "role": "Backend"})
        )

    def test_financial_roles_with_python_are_not_it(self):
        from analytics import is_it

        for title, role in [
            (
                "Руководитель направления по рыночным рискам (деривативы)",
                "Техническая поддержка",
            ),
            (
                "Руководитель по агрегированным рискам и риск-методологии",
                "Аналитик данных",
            ),
            (
                "Руководитель проекта по рискам финансовых рынков",
                "Руководитель проекта",
            ),
            (
                "Руководитель направления рыночной аналитики и прогнозирования",
                "Аналитик данных",
            ),
        ]:
            with self.subTest(title=title):
                self.assertFalse(
                    is_it({"title": title, "role": role, "skills": ["Python"]})
                )
        for title in [
            "Системный администратор финансового управления",
            "Разработчик платформы управления рыночными рисками",
            "Руководитель проекта по внедрению системы управления рисками",
        ]:
            self.assertTrue(is_it({"title": title, "role": "Разработка"}))

    def test_explicit_technical_responsibilities(self):
        for title, text, role in [
            (
                "Инженер",
                "Администрирование и поддержка сетевого оборудования (коммутаторы, маршрутизаторы).",
                "Сетевой инженер",
            ),
            (
                "Техник",
                "Создание и тестирование программных приложений, мониторинг и контроль существующих цифровых решений.",
                "Разработка",
            ),
            (
                "Эксперт сопровождения IAM",
                "Управление идентификацией и доступом (IAM, SSO).",
                "Информационная безопасность",
            ),
            (
                "Инженер",
                "Удаленная техническая поддержка работников предприятия. Работа системного администратора.",
                "Системный администратор",
            ),
        ]:
            with self.subTest(title=title, text=text):
                self.assertEqual(classify({"title": title, "text": text}), role)

    def test_generic_titles(self):
        for title, body, role in [
            (
                "IT-специалист",
                "Поддержка и администрирование компьютерных сетей и серверов",
                "Системный администратор",
            ),
            (
                "IT-специалист",
                "Согласно должностной инструкции",
                "ИТ-специалист общего профиля",
            ),
            (
                "Ведущий специалист отдела поддержки пользователей",
                "Ответственность",
                "Техническая поддержка",
            ),
            (
                "Начальник отдела информационных технологий",
                "Планирование",
                "Управление ИТ",
            ),
            ("Менеджер продукта", "Развитие продукта", "Менеджер продукта"),
            ("Упаковщик (ИТ)", "Работа на складе", "Вне ИТ"),
            ("Дворник ИТ", "Уборка двора", "Вне ИТ"),
            ("Дата-инженер", "Потоки данных", "Инженер данных"),
        ]:
            with self.subTest(title=title):
                self.assertEqual(classify({"title": title, "text": body}), role)

    def test_catalog(self):
        from lexicon import TECH

        for name in TECH:
            with self.subTest(name=name):
                self.assertIn(name, skills(name))
        self.assertNotIn("Pyramid", skills("Pyramid of Testing"))
        self.assertNotIn("Go", skills("We go to the office"))
        self.assertIn("Go", skills("Разработка на Go"))
        self.assertEqual(skills("Linux Mint"), ["Linux Mint"])

    def test_structured(self):
        r = normalize(
            {"id": "1", "job-name": "QA", "skills": [{"name": "Python", "id": "abc"}]}
        )
        self.assertIn("Python", r["text"])
        self.assertNotIn("abc", r["text"])

    def test_link_checks(self):
        from links import status, validate

        url = "https://trudvsem.ru/vacancy/card/123/abc-888"
        self.assertEqual(validate(url), url)
        for link in [
            "https://trudvsem.ru.example.org/vacancy/card/123/abc",
            "https://trudvsem.ru/@evil",
            "https://localhost/",
            url + "?redirect=localhost",
        ]:
            self.assertIsNone(validate(link))
        self.assertEqual(status(404, "", "Title"), "missing")
        self.assertEqual(
            status(200, "Вакансия была скрыта или удалена работодателем", "Title"),
            "missing",
        )
        self.assertEqual(status(200, "<h1>Title</h1>", "Title"), "available")
        self.assertEqual(status(200, "<html>Captcha</html>", "Title"), "unknown")
        self.assertEqual(status(403, "", "Title"), "unknown")

    def test_outside_it(self):
        from analytics import breakdown

        row = {
            "title": "Охранник ИТ",
            "region": "",
            "role": "Вне ИТ",
            "low": 50000,
            "skills": [],
        }
        self.assertEqual(breakdown([row])["count"], 0)
        for role in ["Вне ИТ", "Другое"]:
            group = breakdown([dict(row, role=role)], role)
            self.assertEqual(group["count"], 0)
            self.assertEqual(group["roles"], [])

    def test_outside_it_model(self):
        from core import model

        self.assertIn("Вне ИТ", model()[0])
        for title in ["Мерчендайзер-грузчик", "Грузчик-мерчандайзер", "Врач-методист"]:
            self.assertEqual(
                classify({"title": title, "text": "Работа по инструкции"}), "Вне ИТ"
            )
