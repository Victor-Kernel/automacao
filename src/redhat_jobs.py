"""Cliente para consulta e filtragem de vagas da Red Hat no Workday."""

from __future__ import annotations

import os
import re
import unicodedata
from dataclasses import dataclass
from typing import Iterable

import requests

WORKDAY_API_URL = "https://redhat.wd5.myworkdayjobs.com/wday/cxs/redhat/jobs/jobs"
CAREERS_BASE_URL = "https://redhat.wd5.myworkdayjobs.com/jobs"
# ID do filtro de país ("a=" na URL da página de vagas). Padrão: Brasil.
# Para monitorar outro país, defina REDHAT_COUNTRY_ID (veja o README).
BRAZIL_COUNTRY_ID = "1a29bb1357b240ab99a2fa755cc87c0e"


def get_country_id() -> str:
    """Retorna o ID do país a monitorar (variável REDHAT_COUNTRY_ID ou Brasil)."""
    return os.environ.get("REDHAT_COUNTRY_ID", "").strip() or BRAZIL_COUNTRY_ID


def get_careers_url() -> str:
    """URL da página de vagas já filtrada pelo país configurado."""
    return f"{CAREERS_BASE_URL}/?a={get_country_id()}"

PAGE_SIZE = 20

# Padrões que indicam cargos efetivos de entrada / júnior / associate.
JUNIOR_INCLUDE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("associate", re.compile(r"\bassociate\b")),
    ("junior", re.compile(r"\b(?:junior|jr\.?)(?=\s|$|[-/,)])")),
    ("entry-level", re.compile(r"\bentry[- ]level\b")),
    ("early career", re.compile(r"\bearly[- ]career\b")),
    ("graduate", re.compile(r"\b(?:new[- ]grad|graduate|recem[- ]formad[oa])\b")),
    ("trainee", re.compile(r"\btrainee\b")),
    (
        "level I",
        re.compile(
            r"\b(?:engineer|developer|analyst|consultant|specialist|sre|architect)\s+i\b"
        ),
    ),
    ("level/tier 1", re.compile(r"\b(?:level|tier)\s+1\b")),
)

# Qualificadores de senioridade, gestão ou estágio que devem ser ignorados.
EXCLUDED_TITLE_PATTERN = re.compile(
    r"\b(?:"
    r"intern|internship|co[- ]op|estagio|estagiari[oa]|aprendiz|apprentice|"
    r"associate\s+principal|"
    r"senior\s+associate|"
    r"sr\.?\s+associate|"
    r"associate\s+(?:manager|director)|"
    r"senior|sr\.?|principal|staff|distinguished|fellow|director|vp|vice\s+president"
    r")\b"
)


@dataclass(frozen=True)
class JobPosting:
    """Representa uma vaga retornada pela API do Workday da Red Hat."""

    job_id: str
    title: str
    location: str
    posted_on: str
    remote_type: str
    external_path: str
    url: str
    matched_term: str = ""


def normalize_text(text: str) -> str:
    """Remove acentos e converte o texto para minúsculas."""
    decomposed = unicodedata.normalize("NFKD", text)
    without_accents = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return without_accents.lower().strip()


def match_junior_title(title: str) -> str | None:
    """Retorna o termo correspondente se o título indicar vaga júnior/associate/entrada."""
    normalized = normalize_text(title)
    if not normalized:
        return None
    if EXCLUDED_TITLE_PATTERN.search(normalized):
        return None
    for label, pattern in JUNIOR_INCLUDE_PATTERNS:
        if pattern.search(normalized):
            return label
    return None


def _build_job_url(external_path: str) -> str:
    if not external_path:
        return get_careers_url()
    if external_path.startswith("http://") or external_path.startswith("https://"):
        return external_path
    path = external_path if external_path.startswith("/") else f"/{external_path}"
    return f"{CAREERS_BASE_URL}{path}"


def fetch_brazil_jobs(
    session: requests.Session | None = None,
    timeout: int = 20,
) -> list[JobPosting]:
    """Busca todas as vagas abertas da Red Hat no Brasil com paginação completa."""
    http = session or requests.Session()
    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "User-Agent": "redhat-brazil-jobs-watcher/1.0",
    }

    jobs: list[JobPosting] = []
    offset = 0
    total: int | None = None

    while total is None or offset < total:
        payload = {
            "appliedFacets": {"a": [get_country_id()]},
            "limit": PAGE_SIZE,
            "offset": offset,
            "searchText": "",
        }
        response = http.post(WORKDAY_API_URL, json=payload, headers=headers, timeout=timeout)
        response.raise_for_status()
        data = response.json()

        if total is None:
            raw_total = data.get("total")
            total = int(raw_total) if isinstance(raw_total, int) else 0

        postings = data.get("jobPostings") or []
        if not postings:
            break

        for item in postings:
            external_path = str(item.get("externalPath") or "").strip()
            bullets = item.get("bulletFields") or []
            job_id = str(bullets[0]).strip() if bullets else external_path
            if not job_id:
                job_id = str(item.get("title") or "")

            jobs.append(
                JobPosting(
                    job_id=job_id,
                    title=str(item.get("title") or "").strip(),
                    location=str(item.get("locationsText") or "Brasil").strip(),
                    posted_on=str(item.get("postedOn") or "").strip(),
                    remote_type=str(item.get("remoteType") or "").strip(),
                    external_path=external_path,
                    url=_build_job_url(external_path),
                )
            )

        offset += len(postings)

    return jobs


def filter_junior_jobs(jobs: Iterable[JobPosting]) -> list[JobPosting]:
    """Filtra apenas vagas que correspondam a níveis júnior/associate/entrada."""
    matched: list[JobPosting] = []
    for job in jobs:
        term = match_junior_title(job.title)
        if term is not None:
            matched.append(
                JobPosting(
                    job_id=job.job_id,
                    title=job.title,
                    location=job.location,
                    posted_on=job.posted_on,
                    remote_type=job.remote_type,
                    external_path=job.external_path,
                    url=job.url,
                    matched_term=term,
                )
            )
    return matched
