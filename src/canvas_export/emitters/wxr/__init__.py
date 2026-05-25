"""Emit a course as a WordPress eXtended RSS (WXR 1.2) XML file.

Content mapping:
  syllabus       → wp:post_type=page,  slug=syllabus
  pages          → wp:post_type=page,  category: Pages + module(s)
  assignments    → wp:post_type=post,  category: Assignments + module(s)
  discussions    → wp:post_type=post,  category: Discussions or Announcements + module(s)
  quizzes        → wp:post_type=post,  category: Quizzes + module(s)
                   Emitted as TWO posts: published student view + private
                   answer-key companion (``<title> — Answer Key``,
                   wp:status=private). WordPress shows ``private`` posts
                   only to authenticated editors.
  question banks → wp:post_type=page,  category: Question Banks
                   Always wp:status=private — instructor content.

Module names become categories so the module structure is preserved on import.

Canvas shadow assignments (the hidden Assignment row Canvas creates for
every gradeable quiz / graded discussion to power the gradebook) are
skipped — emitting them would create duplicate Assignments posts that
compete with the real quiz/discussion. Inline ``/courses/{id}/assignments/{shadow_id}``
links in page bodies are rewritten to the underlying quiz/discussion slug.

Inline cross-content hrefs are rewritten to slug-relative URLs
(``href="/<slug>/"``). This assumes the importing WordPress site uses
pretty permalinks; non-pretty sites (``?p=<id>`` style) will see broken
links.
"""

from canvas_export.emitters.wxr._entry import build_wxr

__all__ = ["build_wxr"]
