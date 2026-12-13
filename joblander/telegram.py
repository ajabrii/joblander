"""The few Telegram Bot API calls needed, on the standard library."""

import json
import urllib.error
import urllib.request
import uuid
from pathlib import Path


class Telegram:
    def __init__(self, token, chat_id):
        self.base = f"https://api.telegram.org/bot{token}/"
        self.chat_id = str(chat_id)

    def _post(self, method, body, content_type, timeout=60):
        req = urllib.request.Request(self.base + method, data=body, headers={"Content-Type": content_type})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as res:
                return json.loads(res.read())["result"]
        except urllib.error.HTTPError as error:
            # never let the URL, which holds the token, into a log
            raise RuntimeError(f"telegram {method}: HTTP {error.code}") from None

    def call(self, method, timeout=60, **params):
        return self._post(method, json.dumps(params).encode(), "application/json", timeout)

    def send(self, text, buttons=None):
        """Plain text on purpose: job titles must not be read as markup."""
        params = {"chat_id": self.chat_id, "text": text[:4000], "disable_web_page_preview": True}
        if buttons:
            params["reply_markup"] = {
                "inline_keyboard": [[{"text": label, "callback_data": data} for label, data in buttons]]
            }
        return self.call("sendMessage", **params)

    def send_file(self, path, caption=""):
        path = Path(path)
        boundary = uuid.uuid4().hex
        parts = []
        for name, value in (("chat_id", self.chat_id), ("caption", caption[:1000])):
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="document"; filename="{path.name}"\r\n'
            "Content-Type: application/octet-stream\r\n\r\n".encode()
        )
        parts.append(path.read_bytes() + f"\r\n--{boundary}--\r\n".encode())
        return self._post("sendDocument", b"".join(parts), f"multipart/form-data; boundary={boundary}")

    def updates(self, offset, wait=30):
        body = json.dumps({"offset": offset, "timeout": wait}).encode()
        return self._post("getUpdates", body, "application/json", wait + 15)
