from __future__ import annotations

import os
import re
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr
from enum import StrEnum
from typing import Callable

from pydantic import BaseModel, Field, SecretStr, field_validator

_EMAIL_REGEX = re.compile(r"^[^@\s\r\n]+@[^@\s\r\n]+\.[^@\s\r\n]+$")


class SMTPProtocol(StrEnum):
    STARTTLS = "starttls"  # Típico en puerto 587 (Gmail, Outlook, Apple Mail, Mail.com)
    SSL_TLS = "ssl_tls"    # Típico en puerto 465 (SSL implícito, común en Yahoo / corporativos)
    PLAIN = "plain"        # Solo para pruebas locales como Mailpit/MailHog en Docker


class SMTPProviderPreset(StrEnum):
    GMAIL = "gmail"
    OUTLOOK = "outlook"
    APPLE_MAIL = "apple_mail"
    YAHOO = "yahoo"
    MAIL_COM = "mail_com"
    CUSTOM = "custom"


PROVIDER_DEFAULTS: dict[SMTPProviderPreset, tuple[str, int, SMTPProtocol]] = {
    SMTPProviderPreset.GMAIL: ("smtp.gmail.com", 587, SMTPProtocol.STARTTLS),
    SMTPProviderPreset.OUTLOOK: ("smtp-mail.outlook.com", 587, SMTPProtocol.STARTTLS),
    SMTPProviderPreset.APPLE_MAIL: ("smtp.mail.me.com", 587, SMTPProtocol.STARTTLS),
    SMTPProviderPreset.YAHOO: ("smtp.mail.yahoo.com", 465, SMTPProtocol.SSL_TLS),
    SMTPProviderPreset.MAIL_COM: ("smtp.mail.com", 587, SMTPProtocol.STARTTLS),
    SMTPProviderPreset.CUSTOM: ("localhost", 587, SMTPProtocol.STARTTLS),
}


def _validate_safe_email(value: str) -> str:
    cleaned = value.strip().lower()
    if "\r" in cleaned or "\n" in cleaned or not _EMAIL_REGEX.match(cleaned):
        raise ValueError("Dirección de correo inválida o con caracteres no permitidos.")
    return cleaned


class SMTPConfig(BaseModel):
    enabled: bool = Field(default=False, description="Activa el envío real por red SMTP.")
    provider: SMTPProviderPreset = Field(default=SMTPProviderPreset.GMAIL)
    host: str = Field(default="smtp.gmail.com")
    port: int = Field(default=587, ge=1, le=65535)
    protocol: SMTPProtocol = Field(default=SMTPProtocol.STARTTLS)
    username: str = Field(default="")
    password: SecretStr = Field(default=SecretStr(""))
    from_email: str = Field(default="noreply@cardtcgia.local")
    from_name: str = Field(default="Card TCG IA")
    timeout_seconds: float = Field(default=10.0, gt=0.0, le=60.0)
    use_auth: bool = Field(default=True)

    @field_validator("from_email")
    @classmethod
    def _check_from_email(cls, value: str) -> str:
        return _validate_safe_email(value)

    @classmethod
    def from_provider(
        cls,
        provider: SMTPProviderPreset | str,
        *,
        username: str = "",
        password: str = "",
        from_email: str | None = None,
        from_name: str = "Card TCG IA",
        host: str | None = None,
        port: int | None = None,
        protocol: SMTPProtocol | str | None = None,
        enabled: bool = False,
        timeout_seconds: float = 10.0,
        use_auth: bool = True,
    ) -> SMTPConfig:
        preset = SMTPProviderPreset(provider)
        default_host, default_port, default_proto = PROVIDER_DEFAULTS[preset]
        resolved_from = (
            from_email
            or (username if username and "@" in username else "noreply@cardtcgia.local")
        )
        return cls(
            enabled=enabled,
            provider=preset,
            host=host or default_host,
            port=port if port is not None else default_port,
            protocol=SMTPProtocol(protocol) if protocol is not None else default_proto,
            username=username,
            password=SecretStr(password),
            from_email=resolved_from,
            from_name=from_name,
            timeout_seconds=timeout_seconds,
            use_auth=use_auth,
        )

    @classmethod
    def from_env(cls) -> SMTPConfig:
        raw_provider = os.getenv("SMTP_PROVIDER", "gmail").strip().lower()
        preset = (
            SMTPProviderPreset(raw_provider)
            if raw_provider in SMTPProviderPreset._value2member_map_
            else SMTPProviderPreset.CUSTOM
        )
        default_host, default_port, default_proto = PROVIDER_DEFAULTS[preset]

        raw_port = os.getenv("SMTP_PORT", "").strip()
        raw_proto = os.getenv("SMTP_PROTOCOL", "").strip().lower()
        username = os.getenv("SMTP_USERNAME", "").strip()
        from_email = os.getenv("SMTP_FROM_EMAIL", "").strip() or (
            username if "@" in username else "noreply@cardtcgia.local"
        )

        return cls(
            enabled=os.getenv("SMTP_ENABLED", "false").strip().lower() in {"1", "true", "yes", "on"},
            provider=preset,
            host=os.getenv("SMTP_HOST", "").strip() or default_host,
            port=int(raw_port) if raw_port else default_port,
            protocol=SMTPProtocol(raw_proto) if raw_proto else default_proto,
            username=username,
            password=SecretStr(os.getenv("SMTP_PASSWORD", "")),
            from_email=from_email,
            from_name=os.getenv("SMTP_FROM_NAME", "Card TCG IA").strip() or "Card TCG IA",
            timeout_seconds=float(os.getenv("SMTP_TIMEOUT_SECONDS", "10.0")),
            use_auth=os.getenv("SMTP_USE_AUTH", "true").strip().lower() in {"1", "true", "yes", "on"},
        )


class EmailMessagePayload(BaseModel):
    to_email: str
    subject: str = Field(min_length=1, max_length=200)
    text_body: str = Field(min_length=1)
    html_body: str | None = None
    reply_to: str | None = None

    @field_validator("to_email")
    @classmethod
    def _check_to_email(cls, value: str) -> str:
        return _validate_safe_email(value)

    @field_validator("reply_to")
    @classmethod
    def _check_reply_to(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return _validate_safe_email(value)

    @field_validator("subject")
    @classmethod
    def _check_subject_no_crlf(cls, value: str) -> str:
        cleaned = value.strip()
        if "\r" in cleaned or "\n" in cleaned:
            raise ValueError("El asunto del correo no puede contener saltos de línea.")
        return cleaned


class EmailDeliveryResult(BaseModel):
    delivered: bool
    simulated: bool
    provider: SMTPProviderPreset
    protocol: SMTPProtocol
    recipient: str
    subject: str
    error: str | None = None


SMTPTransportFn = Callable[[SMTPConfig, EmailMessage], None]


def _default_smtp_transport(config: SMTPConfig, message: EmailMessage) -> None:
    tls_context = ssl.create_default_context()

    if config.protocol == SMTPProtocol.SSL_TLS:
        with smtplib.SMTP_SSL(
            host=config.host,
            port=config.port,
            timeout=config.timeout_seconds,
            context=tls_context,
        ) as server:
            if config.use_auth:
                server.login(config.username, config.password.get_secret_value())
            server.send_message(message)
        return

    with smtplib.SMTP(
        host=config.host,
        port=config.port,
        timeout=config.timeout_seconds,
    ) as server:
        server.ehlo()
        if config.protocol == SMTPProtocol.STARTTLS:
            server.starttls(context=tls_context)
            server.ehlo()
        if config.use_auth:
            server.login(config.username, config.password.get_secret_value())
        server.send_message(message)


class NotificationMailer:
    """Servicio unificado de notificaciones transaccionales por SMTP."""

    def __init__(
        self,
        config: SMTPConfig | None = None,
        transport: SMTPTransportFn | None = None,
    ) -> None:
        self.config = config or SMTPConfig.from_env()
        self._transport = transport or _default_smtp_transport

    def configure(self, config: SMTPConfig) -> None:
        """Reemplaza en caliente la configuración SMTP activa de esta instancia."""
        self.config = config

    def with_account_config(
        self,
        *,
        provider: SMTPProviderPreset | str,
        username: str,
        password: str,
        from_email: str | None = None,
        from_name: str | None = None,
        host: str | None = None,
        port: int | None = None,
        protocol: SMTPProtocol | str | None = None,
        enabled: bool = True,
        use_auth: bool = True,
    ) -> NotificationMailer:
        """Devuelve una copia del mailer configurada para una cuenta/cliente SMTP específico."""
        scoped_cfg = SMTPConfig.from_provider(
            provider,
            username=username,
            password=password,
            from_email=from_email,
            from_name=from_name or self.config.from_name,
            host=host,
            port=port,
            protocol=protocol,
            enabled=enabled,
            timeout_seconds=self.config.timeout_seconds,
            use_auth=use_auth,
        )
        return NotificationMailer(config=scoped_cfg, transport=self._transport)

    def build_mime_message(self, payload: EmailMessagePayload) -> EmailMessage:
        msg = EmailMessage()
        msg["Subject"] = payload.subject
        msg["From"] = formataddr((self.config.from_name, self.config.from_email))
        msg["To"] = payload.to_email
        if payload.reply_to:
            msg["Reply-To"] = payload.reply_to

        msg.set_content(payload.text_body)
        if payload.html_body:
            msg.add_alternative(payload.html_body, subtype="html")
        return msg

    def send(self, payload: EmailMessagePayload) -> EmailDeliveryResult:
        mime_msg = self.build_mime_message(payload)

        if not self.config.enabled:
            return EmailDeliveryResult(
                delivered=False,
                simulated=True,
                provider=self.config.provider,
                protocol=self.config.protocol,
                recipient=payload.to_email,
                subject=payload.subject,
            )

        if self.config.use_auth and (
            not self.config.username or not self.config.password.get_secret_value()
        ):
            return EmailDeliveryResult(
                delivered=False,
                simulated=False,
                provider=self.config.provider,
                protocol=self.config.protocol,
                recipient=payload.to_email,
                subject=payload.subject,
                error="missing_smtp_credentials",
            )

        try:
            self._transport(self.config, mime_msg)
            return EmailDeliveryResult(
                delivered=True,
                simulated=False,
                provider=self.config.provider,
                protocol=self.config.protocol,
                recipient=payload.to_email,
                subject=payload.subject,
            )
        except Exception as exc:  # noqa: BLE001
            return EmailDeliveryResult(
                delivered=False,
                simulated=False,
                provider=self.config.provider,
                protocol=self.config.protocol,
                recipient=payload.to_email,
                subject=payload.subject,
                error=f"{type(exc).__name__}: {exc}",
            )

    def send_welcome_registration(
        self,
        *,
        to_email: str,
        alias: str,
        preferred_tcgs: list[str],
        verification_code: str | None = None,
    ) -> EmailDeliveryResult:
        tcg_label = ", ".join(preferred_tcgs)
        code_line = (
            f"\nCódigo de verificación de cuenta: {verification_code}\n"
            if verification_code
            else ""
        )
        text = (
            f"Hola {alias},\n\n"
            f"Tu cuenta en Card TCG IA fue registrada correctamente.\n"
            f"TCG seleccionados: {tcg_label}.\n"
            f"{code_line}\n"
            f"Si no realizaste este registro, ignora este mensaje."
        )
        return self.send(
            EmailMessagePayload(
                to_email=to_email,
                subject="Bienvenido a Card TCG IA — Confirmación de registro",
                text_body=text,
            )
        )

    def send_email_change_alert(
        self,
        *,
        to_email: str,
        alias: str,
        new_email: str,
        is_new_address: bool = False,
        verification_code: str | None = None,
    ) -> EmailDeliveryResult:
        if is_new_address:
            code_txt = (
                f"\nCódigo para confirmar tu nuevo correo: {verification_code}\n"
                if verification_code
                else ""
            )
            subject = "Card TCG IA — Confirma tu nuevo correo electrónico"
            body = (
                f"Hola {alias},\n\n"
                f"Solicitaste actualizar el correo de tu perfil a {new_email}.{code_txt}\n"
                f"Si no fuiste tú, contacta soporte de inmediato."
            )
        else:
            subject = "Card TCG IA — Alerta de seguridad: cambio de correo solicitado"
            body = (
                f"Hola {alias},\n\n"
                f"Se solicitó cambiar el correo asociado a tu cuenta hacia {new_email}.\n"
                f"Si no reconoces esta actividad, cambia tu contraseña de inmediato."
            )
        return self.send(
            EmailMessagePayload(
                to_email=to_email,
                subject=subject,
                text_body=body,
            )
        )

    def send_password_changed_alert(
        self,
        *,
        to_email: str,
        alias: str,
    ) -> EmailDeliveryResult:
        body = (
            f"Hola {alias},\n\n"
            f"La contraseña de tu perfil en Card TCG IA acaba de actualizarse y las sesiones "
            f"anteriores fueron cerradas por seguridad.\n"
            f"Si no realizaste este cambio, recupera tu acceso de inmediato."
        )
        return self.send(
            EmailMessagePayload(
                to_email=to_email,
                subject="Card TCG IA — Alerta de seguridad: contraseña actualizada",
                text_body=body,
            )
        )