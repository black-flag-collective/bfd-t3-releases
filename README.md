# BFD T3 releases

This repository publishes the [team T3 theme](themes/bfd-agora.json). A merge to
`main` releases it. The enrolled computers fetch each release automatically and
compose the ticker from the sessions available on that computer.

The team runs [official upstream T3 Code Nightly](https://github.com/pingdotgg/t3code).

## Who runs this theme

| Where | How the theme arrives |
| --- | --- |
| Keith’s Pro, Air and Keith Cloud | Minion’s scheduled upkeep downloads the release, composes local stories and selects it with `t3 theme set`. Each Mac’s Nightly window uses its own T3 server. |
| Teammate cloud computers and client Minion images | The [keeper](https://github.com/black-flag-collective/minion-keith/blob/main/config/team-computers/t3_keeper.py) checks the configured theme URL on its regular interval. The web app served by that computer uses its theme. |
| Central hosted web app at `app.t3.codes` | Its browser profile stores its own appearance. To show a server’s current rundown, import that server’s installed `bfd-agora.json` in **Settings → Appearance** and choose **Update existing** when prompted. |
| Native T3 phone app | The native list shows the saved thread title. `NEEDS <NAME>:` identifies a human action, `UPDATE:` a finished result and `AUTOMATION:` a scheduled job. |

Run `t3 theme show` on the server to check that it selected `bfd-agora`. The installed
file is `userdata/themes/bfd-agora.json` under `T3CODE_HOME`, which defaults to
`~/.t3`. The ticker can give two machines different file hashes on the same release.

On the Pro, Air and Keith Cloud, `~/.local/state/minion-computer/t3-theme/applied.json`
records two SHA-256 hashes. Compare `releaseSha256` with the downloaded file on
`main` and `sha256` with the installed file. The teammate keeper records its installed
content hash in `runtime/keeper/theme` under `T3CODE_HOME`.

## Reading the forecasts

When a session has forecasts, its thread details show three next likely actions
ordered by their estimated likelihood. The percentages assume the next request is one of
the three suggestions. On a phone the selected session title wraps below the
project and controls. It stays visible when you open or close the forecasts.
A linked session can also show which computer it came from.

## Why it is called "releases"

The repository was created to publish **BFD Agora**, a re-signed copy of each upstream nightly
with Black Flag's name and icon, as GitHub Releases. The team moved to official T3 Code
Nightly instead, so those builds have no users and the scheduled stamping is off. The
[`stamp-nightly`](.github/workflows/stamp-nightly.yml) workflow and its scripts remain for a
manual run, and the old builds remain under
[Releases](https://github.com/black-flag-collective/bfd-t3-releases/releases). Don't install
them. The theme kept the repository's name because every computer already fetches it from this URL.

## The sidebar

The sidebar is the desk a person sits down to. It answers two questions, in this order: what can
only I do, and what should I know. Everything else belongs to the factory and stays out of the way.
Which computer runs a thread never shows.

A row is one picture and one plain line. The picture is the client's mark when the work is a
client's, otherwise the project's own icon. The small circle on it is who asked: a teammate's
portrait when the title ends with a middle dot and a first name (`UPDATE: Invite sent · Eli`), the
viewer's own portrait on work they started where it sits among other people's (inside their own
sections it is left off, since everything there is theirs), and a spark on work the factory
started itself. Status
is shown without words: the picture breathes while a turn runs, is ringed red when a run failed, and
a blue dot with a heavier line marks finished work that has not been opened. Opening it clears both.

The title's label, the app's own state and who started the thread decide the section. Nothing is
sorted by hand, and a section appears only while it has rows. Work a person started always sits
above what the factory did on its own, and it is filed under what it is about, not under a status:

- **Only you can do**: a thread stopped on an approval, question or request, and `NEEDS <NAME>:
  <exact action>` titles: pay, sign, enter a code, approve outgoing text. This is the only section
  that counts as waiting on a person.
- **One section per subject** for work a person started: `Healthspan Wealth`, `PowerAdvice`,
  `NCEE`, `The blog and site` and so on, ending with `Everything else you started`. The subjects
  and the words that match them are the `SUBJECTS` list in `scripts/build-theme.py`; a subject
  shows only while it has a thread. Each row says where it stands in a word beside the time:
  `Still going`, `Ready` (finished and not opened yet) or `Being fixed`.
- **The factory finished**: finished, unopened threads an agent started, `UPDATE: <result>` or not. A `NEEDS` title
  that only asks someone to look (`Review`, `Brief`, `Read`, `Look at`, `Watch`, `See`) lands here
  too: something to look at is news, never a task. Only the newest five show.
- **The factory is working on**: in-flight threads an agent started, in compact one-line rows. The
  newest eight show.
- **Seen**: the last five updates that were opened, compact and muted.
- **Later** and **Settled**: the app's own shelves.

Those fixed sections are only the fallback. Where the minion-keith desk runs, a model edits the
sidebar every few minutes and only when the open threads changed: it writes the section headings
itself, about what is in them right now ("Your Healthspan pitch is ready to read"), picks the
order, says a word beside a row when that helps, and leaves out what nobody will open. Each
computer lays that arrangement over this theme (`minion_keith.t3_desk_editor`), so headings and
grouping change with the work. A row the editor did not place keeps its fixed section below.

A row nobody opens is not a to-do list. Past those limits rows leave the sidebar (search still
finds them), and the factory settles opened and stale updates itself.

`AUTOMATION: <plain name>` threads are hidden unless a run failed. The labels stay in titles because
the phone app shows no theme; on the desktop the label is moved out of view, since the section
already says it. With no bulletin to read, the header says whether anything is waiting on the person.

Portraits and client marks are embedded in `design/images.json`, so a new teammate or client needs
an image added there. The released theme cannot know who is looking; each computer's theme follower
adds the viewer's portrait.

Edit `design/desk.css` (sidebar and chrome), `design/newsroom.css` and `design/forecast-panel.css`
(header), then run `python3 scripts/build-theme.py`. `themes/bfd-agora.json` is generated.

## Company branding

The company is BFD. The BFD wordmark is the only company mark. Never use the retired flag, ensign, full-name lockup or Black Flag as the current company name. Existing asset paths and selectors for historical titles remain compatible.
