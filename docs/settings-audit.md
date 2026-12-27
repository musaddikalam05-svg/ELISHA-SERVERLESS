# Settings audit

Reference is Python main at a4882d0. This is a focused repair, with the remaining parity gaps called out below. No live Telegram tests were performed.

| Item | Result |
|---|---|
| Media | Per-type actions and durations now enforce for photos, video, voice, audio, files, stickers, GIFs, video notes, contacts, locations and polls. |
| Alphabets | Per-script actions and durations now enforce. |
| Adult filter | Added per-item controls. Media detection remains metadata-based, without Python AI image analysis. |
| Message length | Existing limits retained. Deletions now notify and log. |
| Tag limit | Hidden text mentions now count with visible mentions. |
| Forwards | Added per-item actions and durations. |
| Deleting messages | Exposed title/photo service toggle. Commands, joins, leaves and pin rules retained. |
| Channel posts | Per-item actions connected. Anonymous group admins bypass ordinary user guards. |
| Checks and Bio Link | Exposed profile photo and required-channel inputs. Rechecks wizard authorization. Bio lookup still requires the worker. |
| Topic | General-topic action and duration connected. |
| Banned words | Existing themed notice retained. Mute status reflects configured action. Exact failure-aware threshold notice remains incomplete. |
| Blocks | Existing bot and silent blocklist routes retained. Full member/bot enumeration requires MTProto. |
| Personal commands | Existing add/clear routes retained. Wizard permissions rechecked. |
| Magic triggers | Existing add/clear routes retained. Wizard permissions rechecked. |
| @admin | Existing toggle/cooldown retained. |
| Log channel | Deletion log delivery connected for the newly centralized guard branches. Validates channel input. |
| Permissions | Existing Telegram permission updates retained. |
| Members management | Existing warn-limit and silence-release routes retained. Deleted-account scan requires worker. |
| Easy Buttons | Existing external panel route retained. No changes in this patch. |
| Sticker ban | Existing list/clear and command routes retained. |
| Flood | Existing counter and punishment retained. Added English group action notice with 15-second cooldown. |
| Links and invites | Saved 20-category panel rules now consulted. Preserves older settings when no panel rules saved. Category heuristics differ from full Python domain lists. |
| QR | Added Python English title, reason and action lines. QR detection and manual approval unchanged. |
| Raid | Added group notice when a raid member message is removed. Existing burst tracking retained. |
| Warnings and punishment | Existing threshold logic retained. This patch does not reproduce every Python threshold announcement or all moderator action buttons. |
| Dispatch | Guards moved before tracking, welcome work and wizards. Edited messages retain guard dispatch without flood increments. |
| Group notifications | Core QR/link/flood text uses Python layout. Other notices use the same layout with rule descriptions. Full exact wording and inline-action parity remain incomplete. Quiet/silence branches retain silent deletion. |

Run the committed regression suite with `node tests/settings-runtime.mjs`. The SDK and Telegram are mocked. Six regression groups cover panel rendering, persistence and enforcement, link configuration, hidden mentions, dispatch ordering and failed delivery.
