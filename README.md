# Claude Mascot

A tiny pixel-art desk buddy for Windows and macOS that runs [Claude Code](https://claude.com/claude-code)
for you. Tap a key (the Copilot key on Windows, ⌃⌥C on a Mac), type a task, and it works on it in the background: the
speech bubble shows what Claude is doing, the mascot acts it out (a sheet of paper
while reading, a little terminal while running commands), waves when a command needs
your OK, and the answer lands in the bubble when it is done. No terminal, no app window.

![demo](assets/demo.gif)

Between tasks it behaves like a desk pet: it follows your mouse, falls asleep when you
leave, grabs popcorn when you watch a video, puts on headphones for Spotify, dodges to
your other monitor when a game goes fullscreen, speed-blitzes along the taskbar now and
then, pings your own websites and worries when one is down, and wears a Santa hat in
December.

*Unofficial. Not affiliated with or endorsed by Anthropic. "Claude" and "Claude Code"
are Anthropic's trademarks; this is a fan project that drives the Claude Code CLI you
already have.*

## What you need

- Windows 10 or 11, or macOS 11 or newer.
- The [Claude Code CLI](https://claude.com/claude-code), installed and logged in once
  (`claude` in a terminal). The mascot runs `claude -p` under the hood, so it uses
  your subscription or API key the same way the CLI does.
- A keyboard key to spare. On Windows the Copilot key is the default; any key or combo
  works (see below), which matters on desktop keyboards without one. On a Mac it is
  Control-Option-C until you pick another.

## Install on Windows

**Download:** grab `ClaudeMascot-win64.zip` from the
[latest release](../../releases/latest), unzip it anywhere, run `ClaudeMascot.exe`.
It is not code-signed, so SmartScreen may ask once: *More info → Run anyway*. To start
it with Windows, put a shortcut to the exe in `shell:startup`.

**From source** (Python 3.11 or newer):

```powershell
git clone https://github.com/pizzabro69/claude-mascot
cd claude-mascot
.\install.ps1
```

`install.ps1` creates a venv, installs PySide6, starts the mascot and adds a
Startup-folder shortcut. `.\install.ps1 -Remove` stops it and removes the shortcut.
To run once without installing: `.\run.bat`.

## Install on a Mac

**Download:** grab `ClaudeMascot-macos-arm64.zip` (Apple silicon) from the
[latest release](../../releases/latest), unzip it and move `ClaudeMascot.app` to
Applications. The app is not signed with an Apple developer ID, so macOS refuses the
first start: open *System Settings → Privacy & Security*, scroll down and click
*Open Anyway*, or clear the download flag yourself:

```sh
xattr -dr com.apple.quarantine /Applications/ClaudeMascot.app
```

It lives in the menu bar, not in the Dock. Its menu there has *Start at login*.

**From source** (Python 3.10 or newer; this is also the way on an Intel Mac):

```sh
git clone https://github.com/pizzabro69/claude-mascot
cd claude-mascot
./install.sh
```

`install.sh` creates a venv, installs PySide6 and pyobjc, starts the mascot and adds a
LaunchAgent so it starts at login. `./install.sh --remove` stops it and removes that.

It asks for no permissions. One is worth giving anyway: with *Screen Recording*
(System Settings → Privacy & Security) macOS lets it read window titles, which is how
it knows the browser tab in front is YouTube and gets the popcorn. Without it, it
goes by the app's name alone. See [On a Mac](#on-a-mac) for the other differences.

## First start

It looks for the Claude Code CLI; if it cannot find it, it says so in a bubble with a
button that opens the settings file.

## The key

- **Tap** (under 0.4 s): opens the input bubble. Tap again or Esc closes it.
- **Hold** (0.4 s or longer): the mascot vanishes. Hold again to bring it back.
  The tray menu toggles the same thing.
- **Windows:** the default is the Copilot key (really Shift+Win+F23; a keyboard hook
  catches it before Windows, so Copilot never opens). Change `hotkey` in the settings
  to any combo (`ctrl+alt+space`, `win+c`) or list several: `"copilot, apps"` adds the
  Application (menu) key next to right Ctrl. `tools\keyid.py` prints what any key sends.
- **macOS:** the default is ⌃⌥C (`ctrl+alt+c`). Any combo with `ctrl`, `alt` (Option),
  `shift` or `cmd` works, and so does a bare function key such as `f13`; several can
  be listed with commas. The combo is registered with the system, so the app in front
  never sees it and no Accessibility permission is needed.

## How it works

- **Runs Claude Code itself.** Each task is `claude -p` with
  `--output-format stream-json`, started from the folder in `cwd`. The event stream
  drives the status line (what Claude is doing, elapsed time, step count). When nothing
  came in for a minute and a half the line says so ("no news for 3 min"), so a long
  command does not look like a hang.
- **Shows what it is doing.** The same stream picks the working animation: reading a
  file is a sheet of paper, editing is a pencil on a page, a command is a little
  terminal, a search is a magnifier, thinking is a thought cloud, planning is a
  checklist, a subagent is a mini-me on a string, any other tool is a turning gear, and
  a long silent wait is an hourglass with a yawn.
- **Permissions.** Claude Code's permission prompt is routed to the mascot through a
  tiny MCP server (the same program, started with `--permission-tool`). Allow, Deny, or
  "Allow everything for this task". `"permissions": "auto"` never asks. Read-only
  commands never ask; Claude Code allows those itself.
- **Follow up.** The answer bubble has a Follow up button that continues the same
  session. "Open in app" hands that session to the Claude desktop app, if you have it.
- **Files and copied text.** Drop files on the mascot, or use the + button; their paths
  are added to the task. Copy some text and the input bubble offers a "Use copied
  text" chip that attaches it as context.
- **History.** ↑ and ↓ in the input bubble walk through earlier prompts.
- **Sprites in code.** `mascot/sprites.py` draws every frame from pixel grids: three
  body shapes, eyes, mouths, arms, effects and props, combined into idle, sleep,
  working, waiting, done and error loops plus one-shot clips. The situational scenes
  live in `mascot/scenes_*.py`, the hats in `mascot/holidays.py`.
  `tools\sheet.py out.png` renders a contact sheet of every loop.

## Side by side with the Claude desktop app

The mascot and the Claude desktop app (or Claude Code in a terminal) can work as
one. Right-click → *Link with the Claude app* (or `--install-hooks`) adds five
[hooks](https://docs.claude.com/en/docs/claude-code/hooks) to
`~/.claude/settings.json`; they run the mascot's own hook client, async, so
Claude Code never waits for it. From the next session on:

- A prompt you send in the app puts the mascot to work: the bubble shows what
  Claude is doing there, with the same props as for its own tasks.
- When Claude in the app waits for a permission or for you, the mascot waves.
- When the turn ends, the answer lands in the mascot's bubble too, with a *Show
  in app* button that brings the app to the front. While you are away it goes
  into the "while you were gone" report instead.
- A task you start at the mascot is handed to the app when it is done, so the
  conversation appears there without a click (`open_in_app: "never"` turns that
  off; it waits while you play, are in a call, or a fullscreen window is on).

**Several at once.** The mascot acts out one session: its own task, or the app
session that spoke last. Every other session that is working meanwhile gets a
half-size clone beside it, with its own tiny prop for what that session is doing
(a terminal, a paper, a magnifier, a waving arm with a *!* when it needs your
OK). Clones pop in when a session starts and puff away when it ends; the big
one glances over now and then. The bubble lists what each of them is doing under
its own status line, hovering a clone tells you which session it is, and clicking
one makes the bubble follow that session. *Unlink from the Claude app* takes the
hooks out again; nothing else in the settings file is touched.

## On a Mac

The same buddy, with the differences the system asks for:

- It stands on the Dock instead of the taskbar, shows on every Space and next to
  fullscreen apps, and its icon and menu sit in the menu bar. There is no Dock icon.
- Apps are recognised by name (Safari, Xcode, Terminal, Finder, Final Cut, Music…).
  Page titles in a browser need the Screen Recording permission mentioned above.
- Spotify and Music put the headphones on when they are the app in front; macOS does
  not put the song in the window title, so it cannot tell playing from paused.
- Typing along uses the system's count of key presses. It never sees which keys.
- When the input bubble closes, the keyboard goes back to the app you were in.
- The Mac version is new in 1.3.0. Every change is run on GitHub's macOS machines
  (it starts, draws, takes hook events, registers the hotkey), but it has had far less
  desk time than the Windows one. If something is off on yours, open an issue.

## A buddy, not a widget

Everything below is on by default and switchable in the settings.

- Its eyes follow your mouse, and it glances at the window you just switched to.
- Hover it for a moment and it blushes with a heart. Click it four times fast and it
  goes dizzy. Drag it anywhere; the spot is remembered, kept clear of the taskbar.
- Walk away for five minutes and it falls asleep. Come back and it wakes up; after
  three hours or more it says good morning (or welcome back) with how long you were
  gone.
- **Scenes.** It joins in with what you are doing, looking at every visible window on
  every monitor rather than only the focused one: popcorn for a video (players,
  YouTube, Netflix, Twitch, Jellyfin…), a controller for a game, headphones and a bob
  for music, a headset for a call, glasses and a coffee for code, a book for reading, a
  phone for chat apps, a beret and brush for creative apps, a calculator for
  spreadsheets, a shovel for Explorer, an envelope for mail, a wrench for settings. By
  the clock: a nightcap and candle after midnight, coffee in the morning, a sandwich at
  lunch, tea and slippers in the evening. While you watch, play or are in a call it
  keeps still and quiet, and looks toward the monitor the video is on.
- A fullscreen game or video on its screen: it blinks over to your other monitor and
  comes home afterwards. With one monitor it hides instead.
- **Service watch.** Add your own sites to `services` (a URL the server must answer,
  or a host + port) and it pings them every 90 s. Two failed rounds in a row and it
  worries: "blog is down: timed out", with an Ask Claude button that opens a diagnosis
  prompt. It cheers when the site is back. Right-click → *How are my services?* lists
  each with its response time.
- **While you were gone.** A task that finishes while you are away from the keyboard,
  asleep, or hidden under a fullscreen game is kept instead of shown to nobody. When
  you come back: "While you were gone: 2 tasks finished, 1 failed", with a Show button.
- **Holidays.** A Santa hat from 15 December through Boxing Day, a party hat on New
  Year's Eve and Day (and on your birthday, `birthday: "MM-DD"`), a witch hat on
  Halloween, a crown on King's Day, a mitre on Sinterklaas, bunny ears at Easter, a
  heart on Valentine's.
- A game starting (Roblox, GTA, Helldivers 2, ESO, WoW, FFXIV, Minecraft, CS2,
  Valorant, Fortnite, League, Rocket League, Elden Ring…): a cheer and a line.
- Battery at 20 % or less and unplugged: it sweats and tells you.
- Copied text that looks like an error message: "Want me to look?" with an Ask Claude
  button that opens the prompt with the error attached.
- It moves. Every few minutes, when you are around but have paused for a moment, it
  winds up and speed-blitzes somewhere else along the taskbar, has a look around, sits
  or stretches, and drifts home again. Right-click: Go for a stroll, Go home, Come here.
- Type fast and it types along. An hour without a break: a stretch and a nudge.
- Now and then a tip or a remark. `chatter: false` for a quiet buddy.

## Privacy

Everything stays on your machine except the task itself. On Windows the keyboard hook
only recognises the hotkey and counts key-downs for the typing animation; it never
records what you type. On a Mac there is no hook at all: the hotkey is registered with
the system and the typing animation reads a counter. Window titles and program names are read locally to pick a scene; the
clipboard is read locally to offer copied text; nothing of that is sent anywhere. The
prompt you type, files you attach and copied text you choose to attach go to Claude Code,
which sends them to Anthropic like any Claude Code session. The service watch requests
only the URLs you list. Once linked with the app, Claude Code's hook events (your
prompt, each tool call's input, the transcript's path) travel over a local named pipe
(a socket file on a Mac) to the mascot and nowhere else. Logs live in
`%LOCALAPPDATA%\ClaudeMascot\logs`, on a Mac in
`~/Library/Application Support/ClaudeMascot/logs`.

## Settings

`%LOCALAPPDATA%\ClaudeMascot\config.json` (on a Mac
`~/Library/Application Support/ClaudeMascot/config.json`), created on first start.
Right-click → Edit settings file; restart the mascot after changes.

| key | meaning |
| --- | --- |
| `claude_path` | the CLI; found automatically on first start |
| `cwd` | folder tasks start in, default your home folder |
| `model` | `""` for the CLI default, or an alias such as `sonnet` or `opus` |
| `permissions` | `ask` (mascot waves) or `auto` (never asks) |
| `hotkey` | Windows: `copilot`, or e.g. `ctrl+alt+space`, `win+c`; several comma-separated: `copilot, apps`. macOS: `ctrl+alt+c`, `cmd+shift+space`, `f13`… |
| `scale` | pixel size of the mascot, default 5 |
| `position` | `[right, bottom]` on screen, saved when you drag it |
| `done_timeout_s` | how long the answer stays open |
| `max_budget_usd` | per-task spending cap, 0 = none |
| `show_cost` | show the CLI's cost estimate under answers |
| `bare` | `true` skips hooks and plugins for faster starts |
| `system_prompt` | appended to every task |
| `sleep_after_s` | seconds without input before it falls asleep (300; 0 never) |
| `hide_when_fullscreen` | dodge a fullscreen window: other monitor, or hide |
| `watch_clipboard`, `watch_battery` | copied-text offers, battery warnings |
| `chatter` | tips, remarks, greetings and game lines |
| `stroll` | dashes along the taskbar (the Dock on a Mac) now and then |
| `scenes` | popcorn, headphones, nightcap… for what you are doing |
| `types_along` | types when you type fast |
| `break_after_min` | stretch nudge after this long without a pause (60; 0 never) |
| `holidays`, `birthday` | hats on holidays; `"MM-DD"` for a party hat on your birthday |
| `services`, `services_interval_s` | sites to ping: `{"name": ..., "url": ...}` or `{"name": ..., "host": ..., "port": ...}` |
| `mirror_app` | follow Claude Code sessions in the desktop app (once linked) |
| `open_in_app` | `done` hands a finished mascot task to the app; `never` keeps it in the bubble |

## Command line

`ClaudeMascot.exe` (or `run.pyw` from source; on a Mac
`ClaudeMascot.app/Contents/MacOS/ClaudeMascot` or `.venv/bin/python run.pyw`) with
`--show` opens the input bubble of the running instance, `--ask "text"` sends a task straight in, `--quit` stops it,
`--install-hooks` / `--remove-hooks` link or unlink it with the Claude app. A second
start just forwards to the first instance. Set `CLAUDE_MASCOT_DATA` to a folder to run
a second, separate mascot with its own settings (the tests do).

Debug actions poke the running instance: `--ui '<json>'` with `{"action": ...}` one of
`press`, `hold`, `clip` (`name`), `say` (`text`), `stroll`, `home`, `here`, `screen`
(`name`), `typing`, `activity` (`kind`), `scene` (`name`), `sleep` (`on`),
`fullscreen` (`on`), `clipboard` (`text`), `service` (`name`, `up`, `detail`),
`services`, `holiday` (`name`, `hat`), `away` (`on`), `stash` (`prompt`, `ok`,
`text`, `meta`), `click`, `app` (`event`: a Claude Code hook payload), `state`
(`state`), `status`, `result`, `error`, `permission`, `answer` (`allow`), `hide`,
`open_app`, `clone` (`id`), `shot` (`path`: saves a PNG of the mascot and its bubble), `dump`.

## Build

`.\build.ps1` makes `dist\ClaudeMascot\ClaudeMascot.exe` with PyInstaller and zips it
as `dist\ClaudeMascot-win64.zip`. On a Mac `./build.sh` makes `dist/ClaudeMascot.app`
and `dist/ClaudeMascot-macos-<arch>.zip`. `tools\demo.py` renders `assets/demo.gif`
offscreen from the real engine.

`python tools/selftest.py` checks the platform-specific parts without a screen;
`python tools/smoke.py` starts the real app next to a running one, drives it and saves
pictures. `.github/workflows/build.yml` runs both and builds the app on Windows and
macOS for every push; a `v*` tag attaches the zips to that release.

## Layout

```
run.pyw / run.bat         start from source
install.ps1 / install.sh  start now and at login (Windows / macOS), or remove that
build.ps1 / build.sh      PyInstaller build from mascot.spec (Windows exe / macOS app)
mascot/app.py             wiring: tray, hotkey, runner, bridge, watcher, buddy, control pipe
mascot/window.py          the sprite window: animation engine, bubble modes, reactions
mascot/sprites.py         pixel frames, loops, clips and the activity props
mascot/minis.py           the mini clones for the other sessions working at the same time
mascot/scenes*.py         situational scenes: media, apps, time of day
mascot/holidays.py        which hat on which day
mascot/buddy.py           personality: scenes, greetings, game lines, battery, wandering, error radar, service alerts
mascot/watchers.py        visible windows on every monitor / fullscreen / foreground / idle / battery / clipboard / Spotify
mascot/system.py          what it needs from the OS, one interface: system_win.py (Win32), system_mac.py (AppKit, Quartz)
mascot/services.py        pings the services in the settings on a background thread
mascot/runner.py          claude -p subprocess and stream parsing
mascot/hook.py            what Claude Code runs on its hook events once linked; installs the hooks
mascot/appsync.py         turns those events into the bubble, props and answers
mascot/permission_tool.py MCP server Claude Code calls for permissions
mascot/bridge.py          local permission socket + single-instance pipe (a socket file on a Mac)
mascot/hotkey.py          tap vs hold, several keys: hotkey_win.py (keyboard hook), hotkey_mac.py (Carbon hotkey)
mascot/config.py          settings file, data folder per platform
tools/demo.py             renders assets/demo.gif
tools/keyid.py            prints what a key sends, to find a key for `hotkey` (Windows)
tools/sheet.py            contact sheet of the animations
tools/make_icon.py        writes assets/mascot.ico and assets/mascot.png
tools/selftest.py         checks without a screen: paths, hook client, backend, hats inside the mask
tools/smoke.py            runs the real app in a sandbox of its own and takes pictures
```

## License

MIT.
