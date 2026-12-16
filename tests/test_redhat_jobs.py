"""Testes unitários para o monitor de vagas da Red Hat Brasil."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

from src.notifier import build_email_content
from src.main import load_history, save_history, select_jobs_to_notify
from src.redhat_jobs import JobPosting, fetch_brazil_jobs, filter_junior_jobs, match_junior_title


class MatchJuniorTitleTests(unittest.TestCase):
    def test_matches_expected_entry_level_titles(self) -> None:
        positive_titles = [
            "Associate Software Engineer",
            "Associate Technical Support Engineer",
            "Junior Cloud Consultant",
            "Desenvolvedor Júnior",
            "Analista de Suporte Jr.",
            "Early Career Solutions Architect",
            "Entry Level Software Engineer",
            "Graduate Consultant",
            "Trainee Red Hat",
            "Software Engineer I",
        ]
        for title in positive_titles:
            with self.subTest(title=title):
                self.assertIsNotNone(match_junior_title(title))

    def test_excludes_internships_senior_and_management_false_positives(self) -> None:
        negative_titles = [
            "Cloud Services Intern",
            "Tech Sales Intern",
            "Associate Software Engineer Intern",
            "Estágio em Engenharia de Software",
            "Estagiário Cloud",
            "Jovem Aprendiz TI",
            "OpenShift Technical Account Manager",
            "Openshift Architect",
            "AI Sales Specialist",
            "Associate Principal Software Engineer",
            "Senior Associate Consultant",
            "Sr. Associate Solutions Architect",
            "Senior Software Engineer",
            "Associate Manager, Support",
            "Associate Director of Engineering",
        ]
        for title in negative_titles:
            with self.subTest(title=title):
                self.assertIsNone(match_junior_title(title))


class FetchAndFilterTests(unittest.TestCase):
    def test_fetch_brazil_jobs_handles_pagination(self) -> None:
        page_1 = MagicMock()
        page_1.json.return_value = {
            "total": 2,
            "jobPostings": [
                {
                    "title": "Associate Software Engineer",
                    "externalPath": "/job/Sao-Paulo/Associate-Software-Engineer_R-100",
                    "locationsText": "Sao Paulo",
                    "postedOn": "Posted Today",
                    "remoteType": "Hybrid",
                    "bulletFields": ["R-100"],
                }
            ],
        }
        page_2 = MagicMock()
        page_2.json.return_value = {
            "total": 2,
            "jobPostings": [
                {
                    "title": "Senior Architect",
                    "externalPath": "/job/Remote-Brazil/Senior-Architect_R-101",
                    "locationsText": "Remote Brazil",
                    "postedOn": "Posted 2 Days Ago",
                    "remoteType": "Remote",
                    "bulletFields": ["R-101"],
                }
            ],
        }

        session = MagicMock()
        session.post.side_effect = [page_1, page_2]

        jobs = fetch_brazil_jobs(session=session)
        self.assertEqual(len(jobs), 2)
        self.assertEqual(session.post.call_count, 2)

        junior_jobs = filter_junior_jobs(jobs)
        self.assertEqual(len(junior_jobs), 1)
        self.assertEqual(junior_jobs[0].job_id, "R-100")
        self.assertEqual(
            junior_jobs[0].url,
            "https://redhat.wd5.myworkdayjobs.com/jobs/job/Sao-Paulo/Associate-Software-Engineer_R-100",
        )


class HistoryAndEmailTests(unittest.TestCase):
    def _sample_job(self, job_id: str, title: str) -> JobPosting:
        return JobPosting(
            job_id=job_id,
            title=title,
            location="Sao Paulo",
            posted_on="Posted Today",
            remote_type="Hybrid",
            external_path=f"/job/Sao-Paulo/{job_id}",
            url=f"https://redhat.wd5.myworkdayjobs.com/jobs/job/Sao-Paulo/{job_id}",
            matched_term="associate",
        )

    def test_select_jobs_to_notify_only_new_and_prunes_closed(self) -> None:
        job_open_old = self._sample_job("R-1", "Associate Engineer")
        job_new = self._sample_job("R-2", "Junior Consultant")
        history = {
            "R-1": {"title": "Associate Engineer", "first_notified_at": "2026-01-01T00:00:00Z"},
            "R-CLOSED": {"title": "Old Intern", "first_notified_at": "2026-01-01T00:00:00Z"},
        }

        to_notify, updated = select_jobs_to_notify([job_open_old, job_new], history, only_new=True)
        self.assertEqual([j.job_id for j in to_notify], ["R-2"])
        self.assertIn("R-1", updated)
        self.assertIn("R-2", updated)
        self.assertNotIn("R-CLOSED", updated)

    def test_select_jobs_to_notify_ignore_history(self) -> None:
        job_open = self._sample_job("R-1", "Associate Engineer")
        history = {"R-1": {"title": "Associate Engineer"}}

        to_notify, _ = select_jobs_to_notify([job_open], history, only_new=False)
        self.assertEqual(len(to_notify), 1)

    def test_history_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "notified_jobs.json"
            save_history(path, {"R-1": {"title": "Associate Engineer"}})
            loaded = load_history(path)
            self.assertEqual(loaded, {"R-1": {"title": "Associate Engineer"}})
            self.assertTrue(json.loads(path.read_text(encoding="utf-8"))["notified"])

    def test_build_email_content_escapes_html(self) -> None:
        job = self._sample_job("R-1", "Associate <Dev> & SRE")
        subject, text_body, html_body = build_email_content([job])
        self.assertIn("1 vaga", subject)
        self.assertIn("Associate <Dev> & SRE", text_body)
        self.assertIn("Associate &lt;Dev&gt; &amp; SRE", html_body)


if __name__ == "__main__":
    unittest.main()
