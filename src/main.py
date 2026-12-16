"""Ponto de entrada da automação diária de vagas da Red Hat no Brasil."""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.notifier import send_email
from src.redhat_jobs import JobPosting, fetch_brazil_jobs, filter_junior_jobs

DEFAULT_HISTORY_PATH = Path(__file__).resolve().parent.parent / "data" / "notified_jobs.json"
DEFAULT_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"


def load_dotenv_file(env_path: Path = DEFAULT_ENV_PATH) -> None:
    """Carrega variáveis de um arquivo .env local sem sobrescrever variáveis já definidas."""
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def parse_bool_env(name: str, default: bool) -> bool:
    """Converte uma variável de ambiente booleana com valor padrão seguro."""
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in {"1", "true", "yes", "sim", "on"}


def load_history(history_path: Path) -> dict[str, dict[str, Any]]:
    """Lê o histórico de vagas já notificadas."""
    if not history_path.is_file():
        return {}
    try:
        data = json.loads(history_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    notified = data.get("notified")
    return notified if isinstance(notified, dict) else {}


def save_history(history_path: Path, notified: dict[str, dict[str, Any]]) -> None:
    """Salva o histórico atualizado de vagas notificadas."""
    history_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"notified": notified}
    history_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def select_jobs_to_notify(
    matching_jobs: list[JobPosting],
    history: dict[str, dict[str, Any]],
    only_new: bool,
) -> tuple[list[JobPosting], dict[str, dict[str, Any]]]:
    """Define quais vagas devem gerar notificação e sincroniza o histórico com vagas ativas."""
    active_ids = {job.job_id for job in matching_jobs}
    # Mantém no histórico apenas vagas ainda abertas; se uma vaga fechar e reabrir depois, volta a avisar.
    updated_history = {
        job_id: meta for job_id, meta in history.items() if job_id in active_ids
    }

    if only_new:
        to_notify = [job for job in matching_jobs if job.job_id not in updated_history]
    else:
        to_notify = list(matching_jobs)

    now_iso = datetime.now(timezone.utc).isoformat()
    for job in to_notify:
        updated_history.setdefault(
            job.job_id,
            {
                "title": job.title,
                "url": job.url,
                "first_notified_at": now_iso,
            },
        )

    return to_notify, updated_history


def run(
    dry_run: bool = False,
    ignore_history: bool = False,
    history_path: Path = DEFAULT_HISTORY_PATH,
) -> int:
    """Executa a verificação de vagas e envia e-mail apenas se houver vagas para notificar."""
    load_dotenv_file()

    only_new = False if ignore_history else parse_bool_env("NOTIFY_ONLY_NEW", default=True)
    sender = os.environ.get("EMAIL_SENDER", "").strip()
    app_password = os.environ.get("EMAIL_APP_PASSWORD", "").strip()
    # Se EMAIL_RECIPIENT não for definido, o alerta é enviado para o próprio remetente.
    recipient = os.environ.get("EMAIL_RECIPIENT", "").strip() or sender

    all_brazil_jobs = fetch_brazil_jobs()
    matching_jobs = filter_junior_jobs(all_brazil_jobs)

    print(
        f"Total de vagas no Brasil: {len(all_brazil_jobs)} | "
        f"Vagas júnior/associate/entrada encontradas: {len(matching_jobs)}"
    )

    history = load_history(history_path)
    jobs_to_notify, updated_history = select_jobs_to_notify(
        matching_jobs=matching_jobs,
        history=history,
        only_new=only_new,
    )

    if not jobs_to_notify:
        if matching_jobs and only_new:
            print("Nenhuma vaga nova encontrada (todas as vagas atuais já foram notificadas). Nenhum e-mail enviado.")
        else:
            print("Nenhuma vaga júnior/associate encontrada no Brasil hoje. Nenhum e-mail enviado.")
        if not dry_run and updated_history != history:
            save_history(history_path, updated_history)
        return 0

    print(f"Vagas selecionadas para notificação ({len(jobs_to_notify)}):")
    for job in jobs_to_notify:
        print(f"  - [{job.job_id}] {job.title} ({job.location}) -> {job.url}")

    if dry_run:
        print("Modo --dry-run ativo: e-mail não enviado e histórico não alterado.")
        return 0

    if not sender or not app_password:
        raise RuntimeError(
            "Credenciais ausentes: defina EMAIL_SENDER e EMAIL_APP_PASSWORD "
            "(variáveis de ambiente ou Secrets do GitHub) para enviar o e-mail."
        )

    send_email(
        sender=sender,
        app_password=app_password,
        recipient=recipient,
        jobs_to_notify=jobs_to_notify,
        all_matching_jobs=matching_jobs,
    )
    print(f"E-mail enviado com sucesso para {recipient}.")

    save_history(history_path, updated_history)
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Monitora vagas júnior/associate da Red Hat no Brasil e envia alerta por e-mail."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Consulta e exibe as vagas sem enviar e-mail nem atualizar o histórico.",
    )
    parser.add_argument(
        "--ignore-history",
        action="store_true",
        help="Ignora o histórico de vagas já enviadas e notifica todas as vagas abertas.",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    raise SystemExit(run(dry_run=args.dry_run, ignore_history=args.ignore_history))
