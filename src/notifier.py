"""Construção e envio de notificações por e-mail via Gmail SMTP."""

from __future__ import annotations

import html
import smtplib
from email.message import EmailMessage
from typing import Sequence

from src.redhat_jobs import JobPosting, get_careers_url

GMAIL_SMTP_HOST = "smtp.gmail.com"
GMAIL_SMTP_PORT = 465


def build_email_content(
    jobs_to_notify: Sequence[JobPosting],
    all_matching_jobs: Sequence[JobPosting] | None = None,
    careers_url: str | None = None,
) -> tuple[str, str, str]:
    """Gera assunto, corpo em texto puro e corpo em HTML para o alerta de vagas."""
    careers_url = careers_url or get_careers_url()
    count = len(jobs_to_notify)
    plural = "vaga" if count == 1 else "vagas"
    subject = f"[Red Hat Brasil] {count} {plural} júnior/associate disponível(is)!"

    text_lines = [
        "Olá!",
        "",
        f"Temos {count} {plural} de nível júnior/associate/entrada aberta(s) na Red Hat no Brasil:",
        "",
    ]

    html_items: list[str] = []

    for job in jobs_to_notify:
        details = [part for part in (job.location, job.remote_type, job.posted_on) if part]
        details_str = " | ".join(details)
        text_lines.append(f"- {job.title} ({job.job_id})")
        if details_str:
            text_lines.append(f"  {details_str}")
        text_lines.append(f"  Candidatar-se: {job.url}")
        text_lines.append("")

        html_details = html.escape(details_str) if details_str else "Brasil"
        html_items.append(
            f"""
            <li style="margin-bottom: 16px; padding: 12px; border: 1px solid #e5e7eb; border-radius: 8px; background: #ffffff;">
              <div style="font-size: 16px; font-weight: 600; color: #111827;">
                {html.escape(job.title)}
                <span style="font-size: 12px; font-weight: 500; color: #6b7280;">({html.escape(job.job_id)})</span>
              </div>
              <div style="margin-top: 4px; font-size: 13px; color: #4b5563;">
                {html_details}
              </div>
              <div style="margin-top: 8px;">
                <a href="{html.escape(job.url, quote=True)}"
                   style="display: inline-block; padding: 8px 14px; background: #cc0000; color: #ffffff; text-decoration: none; border-radius: 6px; font-size: 13px; font-weight: 600;">
                  Ver vaga e candidatar-se
                </a>
              </div>
            </li>
            """.strip()
        )

    other_jobs = [
        job
        for job in (all_matching_jobs or ())
        if all(job.job_id != notified.job_id for notified in jobs_to_notify)
    ]
    other_html = ""
    if other_jobs:
        text_lines.append("Outras vagas júnior que continuam abertas no Brasil:")
        other_list_items: list[str] = []
        for job in other_jobs:
            text_lines.append(f"  * {job.title} ({job.job_id}) - {job.url}")
            other_list_items.append(
                f'<li><a href="{html.escape(job.url, quote=True)}">{html.escape(job.title)}</a> '
                f'({html.escape(job.job_id)} - {html.escape(job.location)})</li>'
            )
        text_lines.append("")
        other_html = (
            "<h3 style='margin-top: 20px; font-size: 14px; color: #374151;'>"
            "Outras vagas júnior que continuam abertas:"
            "</h3>"
            f"<ul style='font-size: 13px; color: #4b5563; padding-left: 20px;'>{''.join(other_list_items)}</ul>"
        )

    text_lines.extend(
        [
            f"Página geral de vagas da Red Hat no Brasil: {careers_url}",
            "",
            "Boa sorte na candidatura!",
        ]
    )

    html_body = f"""
    <html>
      <body style="font-family: Arial, Helvetica, sans-serif; background-color: #f9fafb; padding: 20px; color: #111827;">
        <div style="max-width: 640px; margin: 0 auto; background: #f9fafb;">
          <div style="background: #cc0000; color: #ffffff; padding: 16px 20px; border-radius: 8px 8px 0 0;">
            <h2 style="margin: 0; font-size: 18px;">Red Hat Brasil — Alerta de Vagas Júnior / Associate</h2>
          </div>
          <div style="padding: 20px; background: #f3f4f6; border-radius: 0 0 8px 8px;">
            <p style="margin-top: 0; font-size: 14px; color: #1f2937;">
              Olá! Foram encontrada(s) <strong>{count}</strong> {plural} de nível júnior/associate/entrada na Red Hat no Brasil para você enviar seu currículo:
            </p>
            <ul style="list-style: none; padding: 0; margin: 16px 0;">
              {''.join(html_items)}
            </ul>
            {other_html}
            <p style="margin-top: 20px; font-size: 13px; color: #4b5563;">
              Você também pode conferir todas as vagas filtradas no Brasil aqui:
              <a href="{html.escape(careers_url, quote=True)}">{html.escape(careers_url)}</a>
            </p>
          </div>
        </div>
      </body>
    </html>
    """.strip()

    return subject, "\n".join(text_lines), html_body


def send_email(
    sender: str,
    app_password: str,
    recipient: str,
    jobs_to_notify: Sequence[JobPosting],
    all_matching_jobs: Sequence[JobPosting] | None = None,
) -> None:
    """Envia o e-mail de alerta usando Gmail SMTP SSL."""
    if not jobs_to_notify:
        return

    clean_password = app_password.replace(" ", "").strip()
    subject, text_body, html_body = build_email_content(
        jobs_to_notify=jobs_to_notify,
        all_matching_jobs=all_matching_jobs,
    )

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = recipient
    msg.set_content(text_body, charset="utf-8")
    msg.add_alternative(html_body, subtype="html", charset="utf-8")

    with smtplib.SMTP_SSL(GMAIL_SMTP_HOST, GMAIL_SMTP_PORT, timeout=20) as smtp:
        smtp.login(sender, clean_password)
        smtp.send_message(msg)
