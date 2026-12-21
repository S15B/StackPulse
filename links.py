"""Проверка ссылки по запросу пользователя, отдельно от потока Kafka."""

import html
import re

import httpx


def validate(url):
    if not isinstance(url, str):
        return None
    match = re.fullmatch(
        r"https?://(?:www\.)?trudvsem\.ru(/vacancy/card/[a-zA-Z0-9-]+/[a-zA-Z0-9-]+/?)",
        url,
    )
    return "https://trudvsem.ru" + match[1] if match else None


def plain(value):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", value)).casefold().split())


def status(code, body, title):
    if code in (404, 410):
        return "missing"
    if code != 200:
        return "unknown"
    if "вакансия была скрыта или удалена" in plain(body):
        return "missing"
    headings = re.findall(
        r"<(?:title|h1)\b[^>]*>(.*?)</(?:title|h1)>", body, re.IGNORECASE | re.DOTALL
    )
    if plain(title) and any(plain(title) in plain(h) for h in headings):
        return "available"
    return "unknown"


async def check(row):
    url = validate(row["url"])
    if not url:
        return "absent"
    try:
        async with httpx.AsyncClient(timeout=20, follow_redirects=False) as client:
            response = await client.get(url)
            return status(response.status_code, response.text, row["title"])
    except httpx.HTTPError:
        return "unknown"
