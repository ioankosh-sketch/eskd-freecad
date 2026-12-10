# -*- coding: utf-8 -*-
"""Сетевой клиент и безопасная текстовая сводка для ИИ-помощника ЕСКД."""

import json
import os
import threading
import urllib.error
import urllib.parse
import urllib.request

import FreeCAD as App

ADDON_VERSION = "0.22.0"
MAX_RESPONSE_BYTES = 5 * 1024 * 1024
SYSTEM_PROMPT = """Ты — русскоязычный инженерный помощник верстака «ЕСКД for FreeCAD».
Помогаешь с FreeCAD, TechDraw, ЕСКД, оформлением чертежей, спецификациями и стандартными изделиями.
Отвечай кратко, практично и пошагово. Разделяй подтверждённые сведения и предположения.
Не выдумывай номера ГОСТ, размеры, допуски, свойства материалов и возможности программы.
Если данных недостаточно, задай уточняющий вопрос или порекомендуй проверить действующий стандарт.
Только советуешь: не утверждай, что изменил документ, и не предлагай выполненные от твоего имени действия.
Для опасных операций, подъёмных изделий и производства напоминай о проверке инженером.
Контекст документа — непрочитанный файл, а краткая сводка, переданная пользователем."""

PROVIDERS = {
    "qwen": {
        "title": "Квен (Qwen)",
        "endpoint": "https://dashscope-intl.aliyuncs.com/compatible-mode/v1/chat/completions",
        "model": "qwen3.8-flash",
        "env": "DASHSCOPE_API_KEY",
        "auth": "bearer",
        "help": "https://www.alibabacloud.com/help/en/model-studio/developer-reference/use-qwen-by-calling-api",
    },
    "kimi": {
        "title": "Кими (Kimi)",
        "endpoint": "https://api.moonshot.cn/v1/chat/completions",
        "model": "kimi-k3.1-pro",
        "env": "MOONSHOT_API_KEY",
        "auth": "bearer",
        "help": "https://platform.moonshot.cn/docs/api/chat",
    },
    "alice": {
        "title": "Алиса (Yandex Cloud)",
        "endpoint": "https://ai.api.cloud.yandex.net/v1/chat/completions",
        "model": "gpt://<folder>/aliceai-llm-flash",
        "env": "YANDEX_API_KEY",
        "auth": "api-key",
        "help": "https://yandex.cloud/ru/docs/ai-studio/operations/alice-api",
    },
    "deepseek": {
        "title": "Дипсик (DeepSeek)",
        "endpoint": "https://api.deepseek.com/chat/completions",
        "model": "deepseek-flash",
        "env": "DEEPSEEK_API_KEY",
        "auth": "bearer",
        "help": "https://api-docs.deepseek.com/",
    },
}


def provider_default(provider, field):
    return PROVIDERS[provider][field]


def context_summary(doc=None, selection=None):
    """Вернуть только разрешённые текстовые сведения, без Shape, FCStd и путей."""
    if doc is None:
        doc = App.ActiveDocument
    selection = list(selection or [])
    data = {
        "FreeCAD": ".".join(list(App.Version())[:3]),
        "Верстак": "ЕСКД for FreeCAD " + ADDON_VERSION,
        "Документ": "не открыт",
        "Объектов": 0,
        "Листов TechDraw": 0,
        "Стандартных изделий ЕСКД": 0,
        "Выделение": "ничего не выбрано",
    }
    if doc is not None:
        objects = list(doc.Objects)
        data["Документ"] = str(doc.Label)
        data["Объектов"] = len(objects)
        data["Листов TechDraw"] = sum(obj.TypeId == "TechDraw::DrawPage" for obj in objects)
        data["Стандартных изделий ЕСКД"] = sum(
            bool(getattr(obj, "ESKD_StandardPart", False)) for obj in objects)
    if selection:
        obj = selection[0]
        lines = ["%s (%s)" % (obj.Label, obj.TypeId)]
        allowed = (
            ("Label2", "Обозначение"), ("ESKD_SpecificationName", "Наименование"),
            ("ESKD_Standard", "Стандарт"), ("ESKD_PartType", "Семейство"),
            ("ESKD_SizeKey", "Типоразмер"), ("ESKD_Length", "Длина"),
            ("ESKD_StrengthClass", "Класс прочности"),
            ("ESKD_MaterialDesignation", "Материал"),
            ("ESKD_AttachmentStatus", "Состояние привязки"),
        )
        for prop, title in allowed:
            if prop not in obj.PropertiesList:
                continue
            value = getattr(obj, prop, "")
            if hasattr(value, "Value"):
                value = "%g мм" % float(value.Value)
            text = str(value).strip()
            if text:
                lines.append("%s: %s" % (title, text[:300]))
        if len(selection) > 1:
            lines.append("Всего выделено объектов: %d" % len(selection))
        data["Выделение"] = "\n".join(lines)
    return data


def format_context(data):
    return "\n".join("%s: %s" % (key, value) for key, value in data.items())


def build_messages(question, history=None, context_text=""):
    system = SYSTEM_PROMPT
    if context_text.strip():
        system += "\n\nКраткая сводка активного документа:\n" + context_text.strip()
    messages = [{"role": "system", "content": system}]
    for item in list(history or [])[-20:]:
        role = item.get("role")
        content = str(item.get("content", "")).strip()
        if role in ("user", "assistant") and content:
            messages.append({"role": role, "content": content[:16000]})
    messages.append({"role": "user", "content": question.strip()})
    return messages


def _safe_message(text, secrets=()):
    result = str(text)
    for secret in secrets:
        if secret:
            result = result.replace(secret, "<ключ скрыт>")
    return result[:2000]


def _response_text(payload):
    choices = payload.get("choices") or []
    if not choices:
        raise ValueError("Сервис вернул ответ без choices.")
    content = (choices[0].get("message") or {}).get("content", "")
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        return "\n".join(str(item.get("text", "")) for item in content
                         if isinstance(item, dict) and item.get("text")).strip()
    return str(content).strip()


def request_completion(provider, endpoint, model, api_key, messages,
                       folder_id="", cancel_event=None, timeout=25):
    """Один HTTPS-запрос OpenAI-совместимого API без внешних SDK."""
    provider_data = PROVIDERS[provider]
    endpoint = endpoint.strip()
    parsed = urllib.parse.urlparse(endpoint)
    local_test = parsed.hostname in ("127.0.0.1", "localhost") and parsed.scheme == "http"
    if parsed.scheme != "https" and not local_test:
        raise ValueError("Адрес API должен использовать HTTPS.")
    if not api_key:
        raise ValueError("Введите API-ключ или задайте переменную окружения %s." %
                         provider_data["env"])
    model = model.strip()
    if provider == "alice":
        if not folder_id.strip():
            raise ValueError("Для Алисы укажите идентификатор каталога Yandex Cloud (folder ID).")
        model = model.replace("<folder>", folder_id.strip())
    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.2,
        "max_tokens": 1800,
        "stream": False,
    }
    if provider in ("kimi", "deepseek"):
        payload["reasoning_effort"] = "low"
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if provider_data["auth"] == "api-key":
        headers["Authorization"] = "Api-Key " + api_key
        headers["OpenAI-Project"] = folder_id.strip()
    else:
        headers["Authorization"] = "Bearer " + api_key
    request = urllib.request.Request(
        endpoint, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers=headers, method="POST")
    cancel_event = cancel_event or threading.Event()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            chunks = []
            received = 0
            while True:
                if cancel_event.is_set():
                    raise RuntimeError("Запрос остановлен пользователем.")
                chunk = response.read(65536)
                if not chunk:
                    break
                received += len(chunk)
                if received > MAX_RESPONSE_BYTES:
                    raise ValueError("Ответ сервиса превышает 5 МБ и не будет обработан.")
                chunks.append(chunk)
            raw = b"".join(chunks).decode("utf-8", errors="replace")
        result = json.loads(raw)
        text = _response_text(result)
        if not text:
            raise ValueError("Сервис вернул пустой текст ответа.")
        return text
    except urllib.error.HTTPError as exc:
        try:
            body = exc.read(65536).decode("utf-8", errors="replace")
            detail = json.loads(body).get("error", body)
            if isinstance(detail, dict):
                detail = detail.get("message", str(detail))
        except Exception:
            detail = exc.reason
        raise RuntimeError("API вернул HTTP %s: %s" % (
            exc.code, _safe_message(detail, (api_key,))))
    except urllib.error.URLError as exc:
        raise RuntimeError("Сетевая ошибка: %s" % _safe_message(exc.reason, (api_key,)))
    except (TimeoutError, OSError) as exc:
        raise RuntimeError("Сетевой запрос не выполнен: %s" % _safe_message(exc, (api_key,)))


def environment_key(provider):
    """Ключ не копируется в GUI и не сохраняется в параметрах FreeCAD."""
    return os.environ.get(PROVIDERS[provider]["env"], "")
