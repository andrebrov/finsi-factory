# Founder decisions (dated, newest last)

- **2026-12-12** Drain, not cutover: old fleets finish in-flight work, take no new beans, then retire. Landing stays on the lander.
- **2026-12-12/13** The factory runs on its own Mac. One foreman session. Teams are ephemeral per bean; three standing reviewers; reviews capped at two rounds.
- **2026-12-13** Founder approved the harness hooks and "all ideas for the next 10 hours"; goal: finish the BigQuery migration (epic app4-jet7). Kilo coders run DeepSeek by default; pi seats run local models.
- **2026-12-13** Design A for the Google ad-set exposure rule (whole-campaign, all-days). Bump the repo's pinned Bun (app4-2pns).
- **2026-12-14** One extra narrow third review pass allowed for named beans (ytz8, eq60, kg8p).
- **2026-12-14** Kilo free router allowed for 8328, ghb2, 2pns when paid credits ran out; extended later the same day to 7y1z and gbx7 when the local model host ran out of memory. The founder will top up paid credits.
- **2026-12-14** The foreman lands beans itself via the lander (ssh key added by the founder; lander roster gained the two Studio reviewers). Sulu runs releases; the foreman mails the sha first and runs `--check`.
- **2026-12-14** Reviewers are used only for complex tasks. The foreman does not read diffs itself; the team already reads everything.
- **2026-12-14** Read-only production measurement authorised (app4-hzt1); the laptop `.env` was copied to the factory host for it. Per-brand counts only.
- **2026-12-14** Focus is the BigQuery migration; non-BigQuery teams are not started.
- **2026-12-14** This repository holds the factory rules and the board, private, under the founder's personal account.
- **2026-12-15** Two review rounds is a hard maximum. Extra rounds crept in as "final verification"; they are not allowed without the founder's word. Restamps of a new tip are not rounds.
- **2026-12-15** The Kilo free-models router is the default for all coders; paid Kilo only on request.
- **2026-12-15** Standing rule: after round 2 with CHANGES on fixable blockers, one Claude-lead finish round then a restamp-only check, without asking the founder (applied to 7y1z and gbx7). A second CHANGES at the restamp goes to the founder.
- **2026-12-15** Keeping the fleet full, landing and releasing are deterministic: a conductor job (launchd) with tested pure decisions replaces the foreman remembering them.
