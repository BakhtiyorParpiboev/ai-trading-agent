# FQ-V2-05 · Setup score implementation

The owner-approved [rubric](../../setup-quality-scoring.md) is stored as `setup-quality/1`. Live H1 tests returned 83% for a two-reaction continuation line with aligned H4/Daily conditions and 1.40× RVOL. Development fixtures returned 100% for an M15 sideways range with three independent reactions at both edges. H1 and H4 range fixtures returned 90% with one edge earning the extra reaction points. The missing Daily context in the M15 and H1 fixtures was preserved without a point deduction.

Tests exercise exact RVOL boundaries, independent line reactions, optional context, the strict comparison at 70%, draft review visibility, and deduplication without score changes. An unverified score or a score at the threshold remains stored without opening human review. CLI review output preserves the original score and shows the latest recorded human decision. The two proposed additional scores remain outside this implementation.

The full suite passed all 109 tests on an isolated UTF-8 PostgreSQL instance. In the parallel H1 test, both workers returned the same candidate ID and the same 83% score. The database stored one proposal with the original score evidence. The initial test instance used SQL_ASCII and rejected the multiplication sign in the JSON explanation. The rerun used UTF-8 and the temporary database was dropped after the tests.

Run `python manage.py test market.test_setup_quality` with an isolated test database to exercise the rubric fixtures. Reviewer-annotated development examples and live notification delivery remain separate verification work. The frozen archive retains its original checksums and remains the source for the untouched evaluation.
