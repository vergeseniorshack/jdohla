# free signals: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from email.message import EmailMessage

import pytest

from card_tcg_ia.notifications.mailer import (
    EmailMessagePayload,
    NotificationMailer,
    SMTPConfig,
    SMTPProtocol,
    SMTPProviderPreset,
)


@pytest.mark.parametrize(
    ("preset", "expected_host", "expected_port", "expected_proto"),
    [
        (SMTPProviderPreset.GMAIL, "smtp.gmail.com", 587, SMTPProtocol.STARTTLS),
        (SMTPProviderPreset.OUTLOOK, "smtp-mail.outlook.com", 587, SMTPProtocol.STARTTLS),
        (SMTPProviderPreset.APPLE_MAIL, "smtp.mail.me.com", 587, SMTPProtocol.STARTTLS),
        (SMTPProviderPreset.YAHOO, "smtp.mail.yahoo.com", 465, SMTPProtocol.SSL_TLS),
        (SMTPProviderPreset.MAIL_COM, "smtp.mail.com", 587, SMTPProtocol.STARTTLS),
    ],
)
def test_smtp_provider_presets_resolve_expected_defaults(
    preset: SMTPProviderPreset,
    expected_host: str,
    expected_port: int,
    expected_proto: SMTPProtocol,
) -> None:
    cfg = SMTPConfig.from_provider(
        preset,
        username="duelist@example.com",
        password="app-secret-password",
        enabled=True,
    )
    assert cfg.host == expected_host
    assert cfg.port == expected_port
    assert cfg.protocol == expected_proto
    assert cfg.from_email == "duelist@example.com"


def test_mailer_simulated_mode_when_disabled() -> None:
    cfg = SMTPConfig.from_provider(SMTPProviderPreset.GMAIL, enabled=False)
    mailer = NotificationMailer(config=cfg)
    result = mailer.send_welcome_registration(
        to_email="Akira@Example.com",
        alias="Akira99",
        preferred_tcgs=["duel_monsters", "magic"],
        verification_code="842910",
    )
    assert result.delivered is False
    assert result.simulated is True
    assert result.recipient == "akira@example.com"


def test_mailer_delivers_welcome_and_security_alerts_via_transport() -> None:
    sent_messages: list[EmailMessage] = []

    def fake_transport(cfg: SMTPConfig, message: EmailMessage) -> None:
        assert cfg.password.get_secret_value() == "super-app-pass"
        sent_messages.append(message)

    cfg = SMTPConfig.from_provider(
        SMTPProviderPreset.OUTLOOK,
        username="notify@cardtcgia.com",
        password="super-app-pass",
        enabled=True,
    )
    mailer = NotificationMailer(config=cfg, transport=fake_transport)

    r1 = mailer.send_welcome_registration(
        to_email="player@example.com",
        alias="Seto",
        preferred_tcgs=["duel_monsters"],
    )
    r2 = mailer.send_email_change_alert(
        to_email="player@example.com",
        alias="Seto",
        new_email="new_player@example.com",
        is_new_address=False,
    )
    r3 = mailer.send_password_changed_alert(
        to_email="new_player@example.com",
        alias="Seto",
    )

    assert r1.delivered and r2.delivered and r3.delivered
    assert len(sent_messages) == 3
    assert "Bienvenido" in sent_messages[0]["Subject"]


def test_mailer_rejects_header_injection_and_missing_credentials() -> None:
    with pytest.raises(ValueError):
        EmailMessagePayload(
            to_email="victim@example.com",
            subject="Hola\r\nBcc: attacker@example.com",
            text_body="Prueba",
        )

    cfg = SMTPConfig.from_provider(SMTPProviderPreset.YAHOO, enabled=True, username="", password="")
    mailer = NotificationMailer(config=cfg)
    res = mailer.send_password_changed_alert(to_email="user@example.com", alias="Yugi")
    assert res.delivered is False
    assert res.error == "missing_smtp_credentials"