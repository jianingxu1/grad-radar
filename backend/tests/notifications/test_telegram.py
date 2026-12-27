import json
import logging

import httpx
import pytest
import respx

from app.notifications.telegram import TelegramClient, TelegramDelivery


def test_send_message_uses_the_configured_destination(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="httpx")
    with respx.mock:
        route = respx.post("https://api.telegram.org/bottest-token/sendMessage").mock(
            return_value=httpx.Response(200, json={"ok": True, "result": {"message_id": 42}})
        )

        with httpx.Client() as http_client:
            client = TelegramClient("test-token", "-100123", client=http_client)
            delivery = client.send_message("A new job was found")

        assert delivery == TelegramDelivery(success=True, message_id=42)
        assert "test-token" not in caplog.text
        assert json.loads(route.calls[0].request.content) == {
            "chat_id": "-100123",
            "text": "A new job was found",
            "parse_mode": "HTML",
            "link_preview_options": {"is_disabled": True},
        }


def test_send_message_can_override_the_configured_destination() -> None:
    with respx.mock:
        route = respx.post("https://api.telegram.org/bottest-token/sendMessage").mock(
            return_value=httpx.Response(200, json={"ok": True, "result": {"message_id": 7}})
        )

        with httpx.Client() as http_client:
            telegram = TelegramClient("test-token", "default-chat", client=http_client)
            delivery = telegram.send_message("Hello", chat_id="other-chat")

        assert delivery.success is True
        assert json.loads(route.calls[0].request.content)["chat_id"] == "other-chat"


def test_send_message_returns_telegram_errors() -> None:
    with respx.mock:
        respx.post("https://api.telegram.org/bottest-token/sendMessage").mock(
            return_value=httpx.Response(
                403,
                json={"ok": False, "description": "Forbidden: bot was kicked from the group chat"},
            )
        )

        with httpx.Client() as http_client:
            telegram = TelegramClient("test-token", "-100123", client=http_client)
            delivery = telegram.send_message("Hello")

        assert delivery == TelegramDelivery(
            success=False,
            error="Forbidden: bot was kicked from the group chat",
            status_code=403,
        )


def test_send_message_reports_a_network_failure(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.WARNING, logger="app.notifications.telegram")
    with respx.mock:
        respx.post("https://api.telegram.org/bottest-token/sendMessage").mock(
            side_effect=httpx.ConnectError("connection failed for bot test-token")
        )

        with httpx.Client() as http_client:
            telegram = TelegramClient("test-token", "-100123", client=http_client)
            delivery = telegram.send_message("Hello")

    assert delivery == TelegramDelivery(
        success=False,
        error="Telegram request failed (ConnectError: connection failed for bot [redacted])",
    )
    assert delivery.error is not None
    assert "test-token" not in delivery.error
    assert "ConnectError" in caplog.text
    assert "test-token" not in caplog.text


def test_send_message_reports_read_timeout_and_redacts_encoded_token(
    caplog: pytest.LogCaptureFixture,
) -> None:
    token = "12345:secret-token"
    caplog.set_level(logging.WARNING, logger="app.notifications.telegram")
    with respx.mock:
        respx.post(f"https://api.telegram.org/bot{token}/sendMessage").mock(
            side_effect=httpx.ReadTimeout(
                f"timed out calling https://api.telegram.org/bot{token}/sendMessage "
                "and 12345%3Asecret-token"
            )
        )

        with httpx.Client() as http_client:
            telegram = TelegramClient(token, "-100123", client=http_client)
            delivery = telegram.send_message("Hello")

    assert delivery.success is False
    assert delivery.status_code is None
    assert delivery.error is not None
    assert "ReadTimeout" in delivery.error
    assert token not in delivery.error
    assert "12345%3Asecret-token" not in delivery.error
    assert "ReadTimeout" in caplog.text
    assert token not in caplog.text
    assert "12345%3Asecret-token" not in caplog.text


def test_send_message_preserves_status_code_on_non_json_http_error(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.WARNING, logger="app.notifications.telegram")
    with respx.mock:
        respx.post("https://api.telegram.org/bottest-token/sendMessage").mock(
            return_value=httpx.Response(502, text="<html>502 Bad Gateway</html>")
        )

        with httpx.Client() as http_client:
            telegram = TelegramClient("test-token", "-100123", client=http_client)
            delivery = telegram.send_message("Hello")

    assert delivery == TelegramDelivery(
        success=False,
        error="Telegram returned HTTP 502",
        status_code=502,
    )
    assert "502" in caplog.text
    assert "test-token" not in caplog.text


@pytest.mark.parametrize("status_code", [200, 500])
def test_send_message_reports_an_invalid_telegram_response(
    status_code: int, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.WARNING, logger="app.notifications.telegram")
    with respx.mock:
        respx.post("https://api.telegram.org/bottest-token/sendMessage").mock(
            return_value=httpx.Response(status_code, json=["unexpected"])
        )

        with httpx.Client() as http_client:
            telegram = TelegramClient("test-token", "-100123", client=http_client)
            delivery = telegram.send_message("Hello")

    assert delivery == TelegramDelivery(
        success=False,
        error="Telegram returned an invalid response",
        status_code=status_code,
    )
    assert str(status_code) in caplog.text
    assert "test-token" not in caplog.text


def test_send_message_reports_missing_configuration_without_calling_telegram() -> None:
    delivery = TelegramClient(None).send_message("Hello")

    assert delivery == TelegramDelivery(success=False, error="Telegram bot token is not configured")


def test_send_message_handles_empty_http_error_message() -> None:
    with respx.mock:
        respx.post("https://api.telegram.org/bottest-token/sendMessage").mock(
            side_effect=httpx.ReadTimeout("")
        )

        with httpx.Client() as http_client:
            telegram = TelegramClient("test-token", "-100123", client=http_client)
            delivery = telegram.send_message("Hello")

    assert delivery == TelegramDelivery(
        success=False,
        error="Telegram request failed (ReadTimeout)",
    )


def test_send_message_marks_auth_error_on_401(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.WARNING, logger="app.notifications.telegram")
    with respx.mock:
        respx.post("https://api.telegram.org/bottest-token/sendMessage").mock(
            return_value=httpx.Response(
                401,
                json={"ok": False, "error_code": 401, "description": "Unauthorized"},
            )
        )

        with httpx.Client() as http_client:
            telegram = TelegramClient("test-token", "-100123", client=http_client)
            delivery = telegram.send_message("Hello")

    assert telegram.had_auth_error is True
    assert delivery == TelegramDelivery(
        success=False,
        error="Unauthorized",
        status_code=401,
    )
    assert "status_code=401" in caplog.text
    assert "test-token" not in caplog.text
