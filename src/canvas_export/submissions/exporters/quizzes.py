from __future__ import annotations

import concurrent.futures
import contextlib
import json
import logging
import os
from pathlib import Path

from canvas_export.canvas_api.rest_client import CanvasClient, CanvasError

from .._csv_filters import strip_sis_columns
from ..config import SubmissionsConfig
from ..csvs import CourseCsvs
from ..downloader import FileDownloader, write_json_atomic
from ..manifest import Manifest
from ..paths import classic_quiz_dir

log = logging.getLogger(__name__)

_QUESTION_FETCH_WORKERS = 8
_REPORT_WORKERS = 8


def _download_quiz_report_csv(
    client: CanvasClient,
    course_id: int,
    quiz: dict,
    q_dir: Path,
    manifest: Manifest,
) -> bool:
    quiz_id = quiz.get("id")
    if quiz_id is None:
        return False
    key = f"{course_id}:{quiz_id}:student_analysis"
    final_path = q_dir / "student_analysis.csv"
    if manifest.is_done("quiz_report", key) and final_path.exists():
        return False

    try:
        report = client.create_quiz_report(course_id, quiz_id, "student_analysis")
    except CanvasError as e:
        log.info("quiz_report skip %s/%s: %s", course_id, quiz_id, e)
        return False

    progress_url = report.get("progress_url")
    report_id = report.get("id")
    file_obj = report.get("file") or {}

    if not file_obj.get("url"):
        if progress_url:
            client.poll_progress(progress_url, max_wait=180.0, interval=2.0)
        if report_id is not None:
            try:
                report = client.get_quiz_report(course_id, quiz_id, report_id) or report
            except CanvasError as e:
                log.warning("quiz_report get failed %s/%s: %s", course_id, quiz_id, e)
                return False
        file_obj = report.get("file") or {}

    file_url = file_obj.get("url")
    if not file_url:
        log.warning("quiz_report %s/%s: no file url after polling", course_id, quiz_id)
        return False

    raw_path = q_dir / "student_analysis.raw.csv"
    q_dir.mkdir(parents=True, exist_ok=True)
    try:
        resp = client.request("GET", file_url, stream=True)
        tmp = raw_path.with_suffix(raw_path.suffix + ".part")
        with tmp.open("wb") as f:
            for chunk in resp.iter_content(chunk_size=65536):
                if chunk:
                    f.write(chunk)
        os.replace(tmp, raw_path)
    except CanvasError as e:
        log.warning("quiz_report download failed %s/%s: %s", course_id, quiz_id, e)
        return False

    try:
        strip_sis_columns(raw_path, final_path)
    finally:
        with contextlib.suppress(OSError):
            raw_path.unlink()

    manifest.mark("quiz_report", key, path=str(final_path))
    return True


def _answer_text(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, (str, int, float, bool)):
        return str(value)
    return json.dumps(value, ensure_ascii=False, default=str)


def _fetch_quiz_questions(
    client: CanvasClient, qs_id: int
) -> list[dict] | CanvasError:
    """The attempt's questions and answers, or why they couldn't be fetched."""
    try:
        return client.list_quiz_submission_questions(qs_id)
    except CanvasError as e:
        log.warning("quiz_submission_questions failed for %s: %s", qs_id, e)
        return e


def export_course_classic_quizzes(
    client: CanvasClient,
    settings: SubmissionsConfig,
    course: dict,
    course_root: Path,
    manifest: Manifest,
    csvs: CourseCsvs,
    downloader: FileDownloader,
) -> tuple[int, int, int, int]:
    """Returns (n_quizzes, n_attempts, n_reports_written, n_failed): the last is how many
    quizzes' attempts, or attempts' answers, couldn't be fetched."""
    course_id = course["id"]
    n_quiz = 0
    n_att = 0
    n_reports = 0
    n_failed = 0
    report_tasks: list[tuple[dict, Path]] = []

    for quiz in client.list_quizzes(course_id):
        if quiz.get("quiz_engine") == "new_quizzes":
            continue

        q_dir = classic_quiz_dir(course_root, quiz)
        write_json_atomic(q_dir / "quiz.json", quiz)
        n_quiz += 1

        quiz_id = quiz.get("id")
        quiz_name = quiz.get("title")

        try:
            submissions = list(client.list_quiz_submissions(course_id, quiz_id))
        except CanvasError as e:
            log.warning("quiz submissions failed for %s/%s: %s", course_id, quiz_id, e)
            downloader.record_failure(f"attempts at quiz {quiz_id}", e.status, str(e))
            n_failed += 1
            continue

        needs_questions: list[tuple[dict, str]] = []
        for qs in submissions:
            user_id = qs.get("user_id")
            attempt = qs.get("attempt") or 1
            qs_id = qs.get("id")

            # A graded quiz's grade came with the course's assignments, and is the one
            # Canvas counts. This is for a quiz that has none there, or a run without them.
            assignment_id = quiz.get("assignment_id")
            if not (assignment_id and csvs.has_grade(assignment_id, user_id)):
                # `score` is the latest attempt's. The kept one goes by the quiz's setting.
                kept = qs.get("kept_score")
                score = kept if kept is not None else qs.get("score")
                csvs.grade({
                    "course_id": course_id,
                    "assignment_id": assignment_id or quiz_id,
                    "assignment_name": quiz_name,
                    "assignment_type": "classic_quiz",
                    "user_id": user_id,
                    "user_name": (qs.get("user") or {}).get("name"),
                    "score": score,
                    "grade": score,
                    "workflow_state": qs.get("workflow_state"),
                    "late": None,
                    "missing": None,
                    "submitted_at": qs.get("finished_at") or qs.get("submitted_at"),
                    "graded_at": qs.get("end_at"),
                    "grader_id": None,
                    "attempt": attempt,
                    "submission_type": "quiz",
                })

            key = f"{course_id}:{quiz_id}:{qs_id}"
            if manifest.is_done("quiz_attempt", key):
                n_att += 1
                continue
            needs_questions.append((qs, key))

        if needs_questions:
            with concurrent.futures.ThreadPoolExecutor(
                max_workers=min(_QUESTION_FETCH_WORKERS, len(needs_questions)),
                thread_name_prefix="quiz-q",
            ) as ex:
                futs = {
                    ex.submit(_fetch_quiz_questions, client, qs.get("id")): (qs, key)
                    for qs, key in needs_questions
                }
                for fut in concurrent.futures.as_completed(futs):
                    qs, key = futs[fut]
                    questions = fut.result()
                    if isinstance(questions, CanvasError):
                        # Not marked done, so that a later run asks again.
                        downloader.record_failure(
                            f"answers for attempt {qs.get('id')} at quiz {quiz_id}",
                            questions.status, str(questions),
                        )
                        n_failed += 1
                        continue
                    user_id = qs.get("user_id")
                    attempt = qs.get("attempt") or 1
                    for q in questions:
                        correct = q.get("correct")
                        pp = q.get("points_possible")
                        if correct is True:
                            points_awarded = pp
                        elif correct is False:
                            points_awarded = 0
                        else:
                            points_awarded = None
                        csvs.quiz_response({
                            "course_id": course_id,
                            "quiz_id": quiz_id,
                            "quiz_name": quiz_name,
                            "user_id": user_id,
                            "attempt": attempt,
                            "question_id": q.get("id"),
                            "question_name": q.get("question_name"),
                            "question_type": q.get("question_type"),
                            "points_possible": pp,
                            "points_awarded": points_awarded,
                            "correct": correct,
                            "answer_text": _answer_text(q.get("answer")),
                        })
                    manifest.mark("quiz_attempt", key)
                    n_att += 1

        if getattr(settings, "do_quiz_reports", True) and submissions:
            report_tasks.append((quiz, q_dir))

    if report_tasks:
        with concurrent.futures.ThreadPoolExecutor(
            max_workers=min(_REPORT_WORKERS, len(report_tasks)),
            thread_name_prefix="quiz-rpt",
        ) as ex:
            futs = {
                ex.submit(_download_quiz_report_csv, client, course_id, quiz, q_dir, manifest): quiz
                for quiz, q_dir in report_tasks
            }
            for fut in concurrent.futures.as_completed(futs):
                quiz = futs[fut]
                try:
                    if fut.result():
                        n_reports += 1
                except Exception as e:
                    log.warning("quiz_report unexpected error %s/%s: %s",
                                course_id, quiz.get("id"), e)

    return (n_quiz, n_att, n_reports, n_failed)
