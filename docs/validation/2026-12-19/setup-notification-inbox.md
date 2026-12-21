# FQ-V2-05 and FQ-V2-06 · Setup notification inbox

An eligible H1 candidate creates an initial notice, a halfway reminder, and a final notice due at the next expected close. The verified broker candle grid sets the deadline. The dispatcher publishes each stage once to the database inbox.

For an M5 test signal at 10:00, publication is due at 10:00, 10:02:30, and 10:05. For M15 it is 10:00, 10:07:30, and 10:15. For H1 it is 10:00, 10:30, and 11:00. The scheduler uses the same calculation for shortened broker candles.

Reject disqualifies the setup and cancels unpublished messages. Wait suppresses the remaining reminder and retains the final notice after the next close. A recorded Confirm cancels unpublished notices. The final notice expires the old signal. After an outage that lasts beyond expiry, the worker publishes the final notice and skips overdue initial notices and reminders.

Apply migration `0006_setup_notifications` in the environment used for the watcher. Run `python manage.py publish_setup_notifications --watch` for the local inbox. Use `python manage.py record_setup_review PROPOSAL_UUID wait --reason "Review the next candle"` or substitute `reject` to record a human decision. `python manage.py show_setup_review PROPOSAL_UUID` shows the notification states and saved review. The notification worker prints new inbox messages. An external delivery channel and its end-to-end timing remain open.

## Verification

All 116 Django tests passed on isolated UTF-8 PostgreSQL. A two-worker test verified one published inbox record for the same stage. The separate quote and replay suites passed 30 tests. Notification timing and human actions were exercised with controlled clocks. Production migration, external delivery, and any resulting order activity were outside these tests.
