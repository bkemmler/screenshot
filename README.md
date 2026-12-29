# screenshot

Screen capture tool for Linux (X11), macOS and Windows: press a hotkey, capture, annotate,
paste. It runs in the tray and needs no installation. **Version 1.20.0**

![The editor with a frame, an arrow, a number, a text and a blurred column; the strip of recent captures below](docs/images/editor.png)

The pictures in this README show a made-up application, not real data
(see [README pictures](#readme-pictures)).

## Features

**Capture:** every mode has a global hotkey and a tray entry ([details](#hotkeys)).

| Feature | Default hotkey | What it does |
|---|---|---|
| Region | `Ctrl+Alt+R` | Drag a rectangle on the frozen screen |
| Delayed region | `Ctrl+Alt+D` | Select an area, open a menu or tooltip during the countdown, and it is captured too |
| Repeat last region | `Ctrl+Alt+G` | Capture the same area again at once |
| Region as text | `Ctrl+Alt+O` | Copy the text of an area (German and English) to the clipboard, no image saved |
| Window | `Ctrl+Alt+W` | Click a window to capture it with its title bar |
| Fullscreen | `Ctrl+Alt+F` | Capture a whole screen; with several screens, click the one you want |
| [Steps](#steps) | `Ctrl+Alt+S` | Record a click-by-click guide: one image per click, with the click marked and numbered |
| [Video](#video) | `Ctrl+Alt+V` | Record an area as MP4 video with the mouse pointer, with pause, and with microphone and system sound if you switch them on |
| [Scrolling](#scrolling) | `Ctrl+Alt+L` | Scroll a long page or document and join it into one tall image |

**Edit:** each capture except Region as text opens in the [editor](#editor); a Steps recording or a video opens
when it stops (a video can be played from there, not edited). `Ctrl+Alt+E` opens the editor at any time.

| Feature | What it does |
|---|---|
| Annotate | Frames, arrows, texts and numbered circles in six colours and three sizes, with undo and redo |
| Redact | Cover passwords and names with opaque black |
| Suggest redactions | Find e-mail addresses, IBANs and phone numbers in the image and cover them; check the result |
| Blur | Pixelate an area, for looks only |
| Edit again later | Open an edited capture again and move, change or delete each annotation, or undo the crop |
| Crop | Keep only the part you need |
| Copy text | Copy the text of the image; the recognition is built in and runs on your computer |
| Paste | Open an image from the clipboard, or an image file copied in the file manager |
| Zoom | Up to 800 %, with keys or `Ctrl` + wheel |
| Strip | Browse all earlier captures and videos below the image, open them, double-click a video to play it, drag them into another program or move them to the trash |

**Everyday use**

| Feature | What it does |
|---|---|
| [Automatic saving](#output) | Every image is saved as PNG with date and time; the editor never changes the original |
| Clipboard | A new capture can be pasted at once (except Steps images) |
| Several screens | The selection follows the pointer from screen to screen, also after docking and undocking ([Linux: by a self-restart](#known-limits)) |
| Keyboard | The editor's main functions have keys; `F1` shows them all |
| [Settings](#settings-dialog) | Capture folder, hotkeys, countdown and click mark, applied without a restart |
| [Autostart](#autostart) | Optional start at login, without admin rights |
| [Log file](#settings-and-log) | Records captures and errors for troubleshooting |

## Download and start

Each release has one file per platform: `screenshot_vX.Y.Z_linux_amd64.AppImage`,
`screenshot_vX.Y.Z_macos.dmg` (a zip up to 1.15.0), `screenshot_vX.Y.Z_windows.zip`. On Linux and Windows put it
anywhere (no installation, no admin rights; unpack the zip) and start the program; on a Mac
[one command](#macos) installs it. It runs as a tray icon (Windows: notification area, macOS: menu bar, no Dock icon).
The builds are **not signed**, so Windows, and macOS after a download in the browser, ask for confirmation.

### Windows

1. Unpack the zip, open the folder `screenshot`, double-click `screenshot.exe`.
2. SmartScreen shows "Windows protected your PC": click **More info**, then **Run anyway**.
   If the zip itself is blocked: right-click the zip > Properties > tick **Unblock** > OK,
   then unpack again.
3. A company-managed PC may block unsigned programs completely (AppLocker, Defender
   policies). Then nothing starts, or an error names the policy; report the message.

### macOS

Apple Silicon, macOS 15 Sequoia or newer (the bundled Tesseract needs macOS 15).

**Install or update with one command** (recommended), in the Terminal of the Mac:

```text
curl -fsSL https://raw.githubusercontent.com/bkemmler/screenshot/main/install-mac.sh | bash
```

[`install-mac.sh`](install-mac.sh) downloads the latest release, checks it (signature intact, bundle
identifier, version), puts `screenshot.app` into `/Applications` and starts it. macOS does not block
the first start, because only browsers mark a download as quarantined; Gatekeeper stays on. Then
allow the [permissions](#macos-permissions).

- Run the same command to **update**. If the latest version is already installed, it says so and changes nothing.
- A running screenshot is quit like with **Quit**, so the editor saves open annotations. Stop a
  Steps recording first, it would lose its final image. If screenshot does not quit, the script stops and asks you to do it.
- **After an update macOS asks for all permissions again** (Screen Recording, Accessibility, Input
  Monitoring): the build is signed ad hoc, so macOS ties them to one build. The script removes the
  outdated entries, so that the switches in System Settings show the truth.
- If a step fails, the installed version stays. If macOS refuses to replace the app, allow your
  terminal program in System Settings > Privacy & Security > **App Management** and run the command again.
- No admin rights and no `sudo`: if your account may not write to `/Applications`, the app goes into your own
  `~/Applications` (Finder: your home folder > Applications) and is updated there from then on. If a copy
  you may not change is already in `/Applications`, the script stops; an administrator has to delete that one first.
- Captures, settings and autostart are not touched.
- It only looks at these two folders. Delete a copy of `screenshot.app` elsewhere, and if you used one
  before, remove its permissions first (see the box below).
- The output is also in `~/Library/Logs/screenshot-install.log`.

> [!IMPORTANT]
> **Remove the macOS permissions** (after an update by hand, when macOS asks again although the switch is
> on, or before you delete the app): quit screenshot, then run this in the Terminal of the Mac:
>
> ```text
> tccutil reset All one.mqc.screenshot
> ```
>
> It removes every permission of screenshot and of no other app, without admin rights. Run it while
> `screenshot.app` is still on the Mac; after the app is deleted, it can fail. By hand: System
> Settings > Privacy & Security > **Screen & System Audio Recording**, **Accessibility** and **Input
> Monitoring**, select `screenshot` in each list and click **−**. To use screenshot again, start
> it and allow the [permissions](#macos-permissions) anew.

**Install or update by hand** (the second way):

1. Open the `.dmg` (double-click) and drag `screenshot.app` onto `Applications` (without admin
   rights: into a folder of your own). For an update quit screenshot first.
2. First start: right-click `screenshot.app` > **Open** > **Open**. On macOS 15 and later
   this may only show a warning; then open System Settings > Privacy & Security, scroll
   down and click **Open Anyway** next to the message about `screenshot`.
3. If macOS says the app "is damaged", remove the download quarantine in Terminal:
   `xattr -dr com.apple.quarantine /path/to/screenshot.app`
4. **After an update** the permissions may be missing again, because the build is not signed. The
   window at the start then shows it; see the next point if the switches are already on.
5. **After an update macOS asks again although the switch is on:** the build is signed ad
   hoc, so macOS ties each permission to one build; the switch shown belongs to the old one.
   Remove the stale entries as in the box above and allow again. Or let a script do all steps:
   [`tools/macos-reset-permissions.sh`](tools/macos-reset-permissions.sh) in the Terminal of
   the Mac: `bash macos-reset-permissions.sh` (optionally with the path of the app). It quits
   screenshot, resets Screen Recording, Accessibility and Input Monitoring for
   `one.mqc.screenshot` with `tccutil`, warns if several copies of the app exist, and starts
   it again; then allow when asked, quit screenshot and start it once more.

#### macOS permissions

If one is missing, a window at the start lists all three. Click **Allow...**
next to each missing one and switch screenshot on in System Settings > Privacy & Security;
when all are on, click **Quit screenshot** and start it again.

| Permission | Needed for | Without it |
|---|---|---|
| Screen Recording (macOS 15+: "Screen & System Audio Recording") | all captures | captures show only the desktop background |
| Accessibility | Scrolling (sends mouse wheel steps) | a message, only the visible region is saved |
| Input Monitoring | Steps (sees your clicks), and stopping Scrolling with `Esc` or a click | Steps makes no images and warns after about 1.5 seconds |
| Microphone, and system sound under "Screen & System Audio Recording" | sound in [videos](#video); macOS asks when you switch it on for the first time | the video has no sound from that source |

The window lists only the first three. macOS may offer to restart screenshot after you allowed Screen Recording; accept, the window
comes back for the others. If you do not use Steps and Scrolling, click **Later**: without
Screen Recording the window still comes at every start, for the other two only again with the
next version. macOS lets only you switch a permission on, no program can do it itself.

### Linux

X11 only; under Wayland the program shows a message and exits.

One file, x86-64 only. Put it anywhere, e.g. `~/apps/screenshot.AppImage`, then:

```bash
chmod +x screenshot_vX.Y.Z_linux_amd64.AppImage
./screenshot_vX.Y.Z_linux_amd64.AppImage
```

An AppImage mounts itself with FUSE. If it does not start and mentions FUSE or
`fusermount`, install FUSE (Debian 13: `sudo apt install libfuse2t64`, if that is not enough
also `fuse3`), or start it without FUSE (it unpacks to `/tmp` on every start, slower):
`./screenshot_vX.Y.Z_linux_amd64.AppImage --appimage-extract-and-run`.

The AppImage brings no start-menu entry of its own; an installer (or AppImageLauncher) can
create one, and `--appimage-extract .DirIcon` extracts the icon. Updating means replacing the
file; keep the path and the autostart entry keeps working. The Linux build is made on
Ubuntu 22.04 and needs glibc 2.35 or newer.

## Run from source

Requires [uv](https://docs.astral.sh/uv/) (installs Python 3.13 and the dependencies into
`.venv/`). From the project folder:

```bash
uv run python -m screenshot
```

A tray icon appears (a blue square with white corners and a red dot); its menu offers
Region, Delayed region, Repeat last region, Region as text, Window, Fullscreen, Steps (Stop steps while recording), Video (Stop video while recording), Scrolling and Open editor, each with
its current hotkey, then Settings..., the version number and Quit. The program keeps running in the
background until you choose Quit (or press `Ctrl+C` in the terminal). A left click on the
tray icon starts Region, as the menu entry does (about 0.4 s later; a double click starts
it only once, a middle click does nothing); a right click opens the menu, on macOS also `Ctrl`+click. Autostart is not
offered when running from source, see [Autostart](#autostart).

## Hotkeys

| Default | Action |
|---|---|
| `Ctrl+Alt+R` | Region: drag a rectangle on the frozen screen image. With several screens the frozen image follows the pointer: the screen it enters freezes at that moment, the one it leaves runs live again (and freezes anew when the pointer returns). While the mouse button is held the screen does not change, so a selection lies within one screen. `Esc` or right click cancels. |
| `Ctrl+Alt+D` | Delayed region: for menus, tooltips and other things that disappear on a key press. First drag the rectangle as for Region. Then a countdown (5 seconds, 1 to 30 in the [settings](#settings-dialog)) runs at the bottom right of the screen with the pointer, and a red frame shows the area; both take no focus, let clicks through and are not in the image. Meanwhile open what you want to capture. At 0 the area is captured as it looks then, and saved and opened as for Region. `Ctrl+Alt+D` again during the countdown cancels it (`Esc` does not, it belongs to the open menu). |
| `Ctrl+Alt+G` | Repeat last region: captures the area of the last Region or Delayed region capture again at once, then like Region (saved as `_region.png`, clipboard, editor). The area survives a restart; Region as text, Steps and Scrolling do not change it. If there is none yet, or it no longer fits its screen (lower resolution, screen unplugged), a message says so and the normal selection starts. |
| `Ctrl+Alt+O` | Region as text: select as for Region; the text in it (German and English) goes to the clipboard. No image is saved and no editor opens; an editor that was open comes back. A tray message gives the number of characters; if there is no text, or the recognition fails or takes longer than 30 seconds, only a message appears and the clipboard stays as it was. The recognition is the one of [Copy text](#editor); its temporary image is deleted right after, and the text is never logged. |
| `Ctrl+Alt+W` | Window: all screens freeze and dim; the window under the pointer is undimmed with a red border, click it to capture it including its title bar. `Esc` or right click cancels. |
| `Ctrl+Alt+F` | Fullscreen: with one screen, captured at once. With several, all screens freeze and dim; the one under the pointer shows a red border, click it to capture it. `Esc` or right click cancels. |
| `Ctrl+Alt+S` | Steps: drag the region to record (as for Region, the frozen image follows the pointer between screens); recording starts at once on the screen where the region was drawn. Press `Ctrl+Alt+S` again (or tray > Stop steps, or Stop in the control window) to stop, also while paused. See [Steps](#steps). |
| `Ctrl+Alt+V` | Video: drag the region to record. Press `Ctrl+Alt+V` again (or tray > Start video, or Start in the control window) to start, and once more (or Stop) to stop, also while paused. See [Video](#video). |
| `Ctrl+Alt+L` | Scrolling: drag a rectangle over the scrolling content only; screenshot scrolls it down and joins the images into one tall image. `Esc`, a mouse click or `Ctrl+Alt+L` again stops. See [Scrolling](#scrolling). |
| `Ctrl+Alt+E` | Open editor: opens the editor on the newest capture of the capture folder (a Steps recording at its first image), or without an image if the folder is empty. An editor that is already open only comes to the front and keeps its image and annotations. See [Editor](#editor). |

On macOS `Ctrl` is the Control key and `Alt` the Option key, so the defaults are
`Control+Option+R` for Region, `Control+Option+O` for Region as text, and so on.

While a selection is open, a countdown, a Steps or video recording or a scrolling capture runs, other capture
hotkeys and menu entries are ignored (logged as `... ignored: ...`; during a Steps or video recording
a tray message says so). The Steps and Video hotkeys still stop their own recording, the Scrolling hotkey
the scrolling capture. Open editor is ignored then as well (logged as
`open editor ignored: ...`, no tray message).

The hotkeys are reserved with the system: X11 `XGrabKey`, Windows `RegisterHotKey`,
macOS `RegisterEventHotKey` (needs no Accessibility permission). If another program already
holds a combination, a warning dialog names it, the log records it, and the program keeps
running with the remaining hotkeys and the tray menu. Change the combination in
tray > Settings (see [Settings dialog](#settings-dialog)); no restart is needed.

On Linux the capture starts when the hotkey's main key is released; on Windows and macOS
when it is pressed.

Limits of the conflict check: on macOS only programs that reserve a combination
exclusively are detected; a combination used by another program in shared mode, or by a
macOS system shortcut, is not reported and then triggers both. Since macOS 15 a shortcut
must contain `Ctrl` or `Cmd`; `Alt`/`Option` (with or without `Shift`) alone is refused.

Two keys to choose with care:

- **Print key:** many Linux desktops and Windows 11 (Snipping Tool) use it themselves. Then it
  either does not arrive in the settings field, or it triggers both programs. Switch it off
  there first, or take another key. Macs have no Print key.
- **`Ctrl+Alt` on Windows:** `AltGr` counts as `Ctrl+Alt`. On a German keyboard `Ctrl+Alt+Q`
  therefore also fires when you type `@` (likewise `E` for `€`, the default of Open editor, and
  `7`, `8`, `9`, `0`, `+`, `<`, `M`). Take a combination with another key or with `Shift`.

## Output

Every capture (except Region as text, which only copies text, and [Video](#video), an MP4 file) is saved immediately and unchanged as PNG in the capture folder
(default: `screenshot` inside your Pictures folder, e.g. `C:\Users\you\Pictures\screenshot`
or `~/Pictures/screenshot`):

```
YYYY-MM-DD_HH-MM-SS_region.png
YYYY-MM-DD_HH-MM-SS_window.png
YYYY-MM-DD_HH-MM-SS_fullscreen.png
YYYY-MM-DD_HH-MM-SS_scroll.png
YYYY-MM-DD_HH-MM-SS_paste.png
YYYY-MM-DD_HH-MM-SS_steps/001.png, 002.png, ...
YYYY-MM-DD_HH-MM-SS_video.mp4
```

A second capture within the same second gets `_2`, `_3`, ...; no file is ever overwritten
or deleted. Exceptions: the editor's own `_edited.png` and `_edited.json` (see [Editor](#editor)), and
**Cancel** in the control window of Steps or Video, which deletes that recording (see
[Steps](#steps) and [Video](#video)), and `Delete` in the editor, which moves a capture to the trash
(see [Editor](#editor)).
The unchanged image is also put on the clipboard and opened in the editor. The mouse
pointer is not part of the image.

Window capture details: the window is cut from the frozen screen image, so overlapping
windows in front of it appear in the capture, as on screen. A window reaching over two
screens is cut to the screen you click on. Windows of screenshot itself are not offered.
Every visible top-level window counts, including the desktop background window and panels.

## Steps

Steps records a click-by-click sequence of one region:

![Image 2 of 3 of a Steps recording in the editor: a red ring marks the click, the green frame marks a recording](docs/images/steps.png)

1. Press `Ctrl+Alt+S` (or tray > Steps) and drag the region. A red frame appears just
   outside it; the frame is never part of the images, and the applications inside the
   region work normally.
2. Every left or right click inside the region saves an image of the region as it was at
   the moment of the press, before the application reacts. The click position is marked
   with a hollow red ring (the clicked element stays readable) and the step number in a
   badge beside it. Clicks outside the region, keys and scrolling make no image.
3. Press `Ctrl+Alt+S` again, choose tray > Stop steps or click **Stop** in the control
   window. A final image without a mark is saved, a tray message names the folder, and the
   editor opens on the first image; page through all steps with `< Prev` / `Next >` (see
   [Editor](#editor)).

**Control window:** during the whole recording a small window stays on top. It never
appears in an image: it always lies outside the region and its frame, below right of the
frame, otherwise above, right or left of it on the same screen. If the region leaves no
room on its screen, it goes to the bottom-right corner of the nearest other screen. With a
single screen filled by the region there is no control window: a tray message says to stop
with the Steps hotkey (the current one is shown) or the tray menu, and there is no Pause or
Cancel for that recording. Drag its background to move it, also to another screen; a move
onto the region or its frame is not carried out. It shows the number of click images (the
final image is not counted), two switches and three buttons; clicking it never makes an image, and it
does not take the keyboard focus from the application you are recording.

- **Ring** and **number** (the two icons; blue means on, a tooltip gives the name and state):
  switch the ring around the click and the step number on or off, also while paused. It counts from
  the next image on; images already taken stay as they are. The choice is saved like in the
  [settings](#settings-dialog) and also applies to later recordings. The number is always the
  number of the image: after switching it off for images 3 and 4, `005.png` shows 5.
- **Pause** / **Resume**: while paused, clicks make no image, the frame turns orange and
  the button reads Resume. Numbering continues after Resume. Other captures stay blocked;
  the Steps hotkey and tray > Stop steps still stop the recording.
- **Stop**: the same as the Steps hotkey.
- **Cancel**: ends the recording without a final image and without the editor (an editor
  hidden for the recording comes back) and deletes the recording's folder. If images were
  already taken, a question asks first; without images it is deleted at once. Only the
  step images `001.png`, `002.png`, ... and the folder itself are deleted: a file you put
  there yourself makes the deletion fail, which is shown and logged, and nothing else is
  lost. The log names the deleted folder and files.

Each recording gets its own folder `YYYY-MM-DD_HH-MM-SS_steps/` in the capture folder with
`001.png`, `002.png`, ... in click order; the last file is the final image. The images are
not put on the clipboard.

The frame lies outside the region: if the region touches a screen edge, that side of the
frame is not visible. Click detection uses `pynput` (X11: the RECORD extension; Windows: a
low-level mouse hook; macOS: an event tap, which needs the permissions listed under
[Download and start](#download-and-start)).

## Video

Video records one region as a film, with sound if you want:

1. Press `Ctrl+Alt+V` (or tray > Video) and drag the region. A frame appears just outside the region
   and is never in the video. It is orange: the recording waits, so you can prepare what you want to show.
2. Click **Start**, press `Ctrl+Alt+V` again or choose tray > Start video. The frame turns red. A control window like that of [Steps](#steps) stays on top outside the region, does not take the
   keyboard focus and can be moved. It shows the running time, two switches and three buttons:
   - **Microphone** and **system sound** (the two icons; blue means on, a tooltip gives the name and state):
     both are off at each start. Switch them at any time, also before the start and while paused; see **Sound** below.
   - **Pause** / **Resume**: the pause is missing in the video, and the frame is orange meanwhile.
   - **Stop**: ends the recording, also while paused, like `Ctrl+Alt+V` or tray > Stop video.
   - **Cancel**: asks, then deletes the video. The recording pauses while the question is open.

   Before the start, Stop and Cancel end without a question and without a file.
3. After the stop a tray message names the file `YYYY-MM-DD_HH-MM-SS_video.mp4`, and the [editor](#editor)
   shows its first image with a play sign. **Double-click** the image, or the video in the strip, to play
   it in the video player of your system (also the **Play** button or `P`).

- **Sound:** what is switched on is mixed into one track, in step with the images; what is off is silent
  there. screenshot uses the standard microphone and the standard output of the system, also when you
  change them meanwhile. In the [settings](#settings-dialog) you can choose another microphone and
  **test** it; a chosen one is never replaced by another. A device is open only while its switch is on. If one cannot be opened, is not
  allowed or is unplugged without a replacement, its switch goes off, a tray message says so and the
  video goes on. Linux needs PulseAudio 15 or newer, or PipeWire with its PulseAudio service
  (`pipewire-pulse`), and `libpulse`, which desktops have. On macOS a refused
  permission for the system sound can also show itself as silence, without a message.
- **Format:** MP4 with H.264 and AAC, in full resolution (one pixel less in width or height if it is odd), up to 30
  images per second. Every image carries its real time: a slow computer or a very large region gives
  fewer images, but the running time stays right. The log names the images per second reached.
- **Mouse pointer:** it is in the video, always as an arrow, also where the screen shows another form.
- **No room for the window** (the region fills the only screen): a tray message says to start and stop with
  the hotkey or the tray menu; Pause, Cancel and sound are not available then.
- **Quit** completes the video. After a crash or a power cut the file is still playable up to about the
  last two seconds. If the disk is full or the screen is unplugged, the recording stops, a message
  says so, and what was recorded so far is kept.
- There is no limit for the length. A video cannot be edited or cut: with a video shown, the drawing tools are
  off, and Copy, Copy text and Save as only say so. Dragging it out of the strip and `Delete` work as for images.

## Scrolling

Scrolling captures content that is taller than its window, e.g. a long web page or document:

1. Press `Ctrl+Alt+L` (or tray > Scrolling) and drag a rectangle over the scrolling content
   only (not over the window's title, toolbar or scroll bar). A rectangle lower than 50
   pixels is refused with a message.
2. screenshot puts the mouse pointer in the middle of the rectangle and scrolls down with
   the mouse wheel, starting from what is visible. A thin red frame lies outside the
   rectangle with the hint "Scrolling… Esc or click stops"; nothing covers the content.
3. It stops by itself when the content no longer moves (the end) or at 20,000 pixels height.
   Press `Esc`, `Ctrl+Alt+L` or any mouse button to stop earlier; what was captured so far is
   kept. Prefer `Esc`: a click also reaches the application under the pointer (e.g. follows a
   link); the capture stops before its next image, so the click's effect is not in it. Moving
   the mouse does not stop the capture: before each wheel step the pointer is put back into
   the middle of the rectangle.
4. The pointer returns where it was. One image `YYYY-MM-DD_HH-MM-SS_scroll.png` is saved,
   put on the clipboard and opened in the editor; no single images are kept.

The first wheel step measures how far one step scrolls; the following steps are sized so
two images overlap by about a third of the rectangle. screenshot waits 300 ms after each
step for the application to redraw. Images are joined where their rows match exactly; up to
32 pixels at the left and right edge are left out of that comparison, so a moving scrollbar
thumb or line marks in a terminal's margin do not matter (the joined image shows the edges of
the newer image). If no offset matches exactly, because a browser shades the top once the
page is scrolled or a row under the pointer is highlighted, every row that occurs only once
votes for the offset at which it reappears; the offset is taken if at least half of those
rows agree, and the log says so ("no exact overlap"). If that fails too (a video, an
animation), the capture stops there, keeps what fitted and says so. The log names the offset that came closest and
how many rows matched there; the two images that did not fit are kept next to the log as
`scroll-no-overlap-1.png` and `-2.png` (overwritten the next time). Bars that stay in place
across the full width at the top or bottom of the rectangle appear once.

## Editor

The editor opens after every capture and after a Steps stop, and with tray > **Open editor**
or its hotkey (`Ctrl+Alt+E`, see [Hotkeys](#hotkeys)) at any time. There is only ever one
editor window: a new capture replaces its content and brings it to the front. It keeps its
size and position until the program ends. Opened on an empty capture folder it shows no
image; Copy, Copy text, Save and Save as then only say "No image is open" in the status bar.

**Toolbar:** every button shows an icon only (drawn by the program in the theme's text
colour, the same on all platforms); its tooltip gives the name and the key, e.g. "Frame (R)".
From left to right: Play (only for a [video](#video)), the eight tools (with Suggest redactions after Redact), Reset crop, colour and size, Undo, Redo, Delete, Copy, Paste, Copy text, Save, Save as,
Previous image, the page (e.g. `3 / 6`) and Next image (these three only for a Steps
recording), Always on top and the key help (`?`).

**Tools** (toolbar, or the key in brackets):

| Tool | Use |
|---|---|
| Select (`V`, `Esc`) | Click or rubber-band to select annotations; drag to move; drag the small square handles of a frame, arrow, blur or redacted area to resize; double-click a text to edit it. |
| Frame (`R`) | Drag a rectangle outline. |
| Arrow (`A`) | Drag from the tail to the tip. |
| Text (`T`) | Click and type; click elsewhere to finish. An empty text is dropped. |
| Number (`N`) | Click to place a numbered circle; the number is one higher than the highest present. |
| Blur (`B`) | Drag over an area to pixelate it in 16 px blocks. For looks only: text can sometimes be reconstructed from such blocks. Use Redact for anything confidential. |
| Redact (`X`) | Drag over an area to cover it with opaque black, for passwords, names and other confidential content. See **Redacting** below. |
| Crop (`C`) | Drag the part to keep; the rest is greyed out on screen and left out when saving. The button **Reset crop** next to it shows the whole image again, also after reopening. |

Colour (six fixed colours) and size (three line widths for Frame and Arrow, three font sizes
for Text and Number) are chosen in the toolbar per tool and remembered. With annotations
selected, the choice changes them instead. Blur, Redact and Crop have no style.

**Redacting:** a black area can be moved, resized and deleted in the editor, also after opening
the capture again; in the saved and the copied image it is plain black, nothing below it is left. The **original
capture stays unredacted**: the file without `_edited` in the capture folder, and the clipboard
right after the capture. So pass on only the `…_edited.png`, or press Copy first. The
`…_edited.json` next to it holds no image content, but the texts you typed. Frames,
arrows, texts and numbers are drawn above a redacted area; delete them if they are confidential.

**Suggest redactions** (`Shift+X`, the button next to Redact): reads the text of the image shown
(only the crop, if there is one) and covers every e-mail address, IBAN and phone number it finds
with a black area. The areas are ordinary Redact areas: move, resize or delete each one, or press
`Ctrl+Z` once to remove them all. The status bar says "3 areas redacted, please check the image".
**Always check the image before passing it on:** the detection misses things.

- It does not look for names, addresses, passwords or customer numbers.
- It depends on the text recognition. In a test with 252 made-up values (three fonts, three sizes,
  light and dark) 2 were missed: e-mail addresses whose @ was read as a letter. A value wrapped
  onto the next line is found only in part or not at all.
- It rather covers too much: an IBAN with a wrong checksum counts, and a long number starting
  with 0 can be taken for a phone number.
- Text under a blur is searched as well. Your own texts (annotations) are not.
- For a Steps recording it works on the image shown only; repeat it for each image.

It runs on your computer, like **Copy text**, with the same 30-second limit, and is disabled if
Tesseract cannot be loaded. The values found are not written to the log.

**Keys:** `F1` or the `?` button at the end of the toolbar shows all keys in a small window,
with the global shortcuts as currently set in the settings; `F1`, `Esc` or a click closes it.
The help window lists the same lines as this table (it is built from one list in the code).

| Key | Action |
|---|---|
| `Ctrl+Z` / `Ctrl+Y` or `Ctrl+Shift+Z` | Undo / redo (everything: add, move, resize, style, delete, text, crop) |
| `Delete`, `Backspace` | Delete the selected annotations |
| `Delete` | In the image, with nothing selected: move the image shown to the trash (see **Deleting** below) |
| `Ctrl+C` | Copy the edited image to the clipboard |
| `Ctrl+V` | Open the image of the clipboard as a new capture, see **Paste** below; while a text is edited, paste text into it |
| `Ctrl+T` | Copy the text of the image to the clipboard (German and English), see **Copy text** below |
| `Shift+X` | Redact e-mail addresses, IBANs and phone numbers found in the image, see **Suggest redactions** above |
| `Ctrl+S` | Save the edited image as `…_edited.png` (enabled after a change) |
| `Ctrl+Shift+S` | Save as PNG or JPG (quality 90) anywhere |
| `Ctrl++` / `Ctrl+-` | Zoom in / out in steps of 25 % (also `Ctrl+=` and the keypad keys) |
| `Ctrl+0` / `Ctrl+1` | Fit the image into the window / show it at 100 % |
| `Ctrl+Left` / `Ctrl+Right`, `PageUp` / `PageDown` | Previous / next image of a Steps recording (`Ctrl`+arrows with the focus in the image or in the strip) |
| `Home` / `End` | In the image: first / last image of a Steps recording |
| `Left` / `Right` | In the image: open the previous / next capture of the strip (see **Strip** below) |
| `Down`, `F6` | In the image: focus to the strip |
| `Left` / `Right`, `Home` / `End` | In the strip: move the mark |
| `P` | Play the video shown, like a double-click on it |
| `Enter`, `Space` | In the strip: open the marked capture (a Steps recording at its first image); the focus stays in the strip |
| `Delete`, `Backspace` | In the strip: move the marked capture to the trash (see **Deleting** below) |
| `Enter`, `Space` | In the strip, on a triangle: show the newer / older captures (a click does the same; see **Strip** below) |
| `Left` / `Right` | In the strip, on the left / right triangle: show the newer / older captures (see **Strip** below) |
| `Up`, `F6` | In the strip: focus to the image |
| `Ctrl++` / `Ctrl+-` | In the strip: change the thumbnail size |
| `Esc` | Close the key help, end editing a text, back to Select, otherwise close the editor: each press does only the first of these that applies, in the image and in the strip. Closing works like the window's close button (annotations are saved silently); the program keeps running in the tray. |
| `F1` | Show or close this key help |
| `Ctrl` + wheel | Zoom in or out at the mouse pointer (over the strip: change the strip size) |
| Wheel, `Shift` + wheel | Scroll a zoomed image up/down, left/right; the scroll bars and dragging with the middle mouse button move it too. The arrow keys do not scroll. |

While a text is being edited, the arrow keys (also with `Ctrl`), `Home` and `End` only move
its text cursor. A mouse click into the image or the strip moves the focus there as well;
the area with the focus has a blue frame. An image of a Steps recording has a green frame
instead: light green for the first and the last image (also for a recording with one image),
dark green for those in between. Whenever the editor comes to the front (after a capture,
after a Steps stop, with Open editor, also when it was already open), the focus is in the
image.

On macOS the platform keys apply (`Cmd` instead of `Ctrl`, `Cmd+Shift+Z` for redo); the
help window shows them that way. The global shortcuts appear there as entered in the
settings, where `Ctrl` is the Control key (see [Hotkeys](#hotkeys)).

**Zoom:** from "fitted" up to 800 %. Fitted means the whole image fits into the window;
an image smaller than the window is shown at 100 % then, never enlarged, so for such an
image fitted and 100 % are the same and it can only be zoomed in. The window title shows
the zoom behind the file name (e.g. `– 200 %`), nothing when fitted. A zoom stays when you
resize the window; a fitted image is refitted. Opening another image (or cropping) fits
again; paging within a Steps recording keeps zoom and scroll position. The left mouse
button always works with the tools, at any zoom. There are no zoom buttons.

**Saving:** the capture file itself is never changed. As soon as an image has annotations,
the editor writes `<capture>_edited.png` next to it (for Steps `001_edited.png` in the steps
folder): when you click Save, and silently when you switch to another image (new capture,
strip, paging) or close the editor or quit. An image without annotations gets no `_edited.png`. The
file is written via a temporary file, so a failed save leaves the previous file intact. If a
silent save fails, the editor stays on the image and shows the error; trying again leaves
the image without saving.

**Editing again:** with the image the editor saves `<capture>_edited.json`: the annotations
(position, colour, size, text), the crop and a checksum of the `_edited.png`. Opening the
capture again shows the original with these annotations on top; each can be moved, changed and
deleted, and saving overwrites both files. The undo history starts empty. "Save as" and Copy
write no `.json`. The `_edited.png` opens as before, with the annotations merged into the image, if

- there is no `.json` (edited with a version before 1.10.0, or not moved along with the capture),
- the `.json` is damaged or from a newer format, or another program changed the `_edited.png`.
  The status bar then says "The earlier annotations are part of the image now" and the log has
  the reason.

Further changes to such a merged image are merged too; the original stays in the folder. If
only the `.json` cannot be written, a message says so and the image counts as saved.

**Clipboard:** after a capture the clipboard holds the unchanged image until you press Copy.
Steps images are never put on the clipboard.

**Paste** (`Ctrl+V`, the clipboard button next to Copy): opens an image from the clipboard, or an
image file copied in the file manager (of several files the first one), as a new capture. It is
saved as `YYYY-MM-DD_HH-MM-SS_paste.png` in the capture folder and listed in the strip; the
copied file itself is not touched and the clipboard stays as it is. Transparent areas turn white.
Annotations of the image shown before are saved first, as for any other capture. Without an
image in the clipboard only the status bar says so.

**Copy text** (`Ctrl+T`, the button with a T in a frame next to Paste): recognises the text of
the image shown and puts it on the clipboard as plain text, with the line breaks of the
image; empty lines at the start and the end are left out. It reads the capture without
your annotations and leaves out what lies under Blur and Redact, the whole image or only the crop; for a Steps
recording the image shown. Nothing needs to be installed: Tesseract 5.5.4 comes with
screenshot (Python package `tesserocr`, also when run from source), the German and English
language data (`tessdata_fast` 4.1.0) lie in `screenshot/tessdata/`. Both languages are
always used together, on the image enlarged to twice its size (this reads small screen text
better). The recognition runs in a second process of screenshot itself
(`screenshot --ocr IMAGE RESULT`, for Suggest redactions with `words` at the end), so it can be aborted: the status bar shows
"Recognising text…", then "Copied 312 characters" (or "No text found in the image", the
clipboard then stays as it was). Meanwhile the button is disabled and the editor stays
usable; opening another image still copies the text of the first one. After 30 seconds the
recognition is aborted with a message. At start the log names the Tesseract version and
the folder of the language data; if Tesseract cannot be loaded or a language file is
missing (a broken package), the button is disabled, its tooltip says "Text recognition is
not available, details in the log" and the log has the error. Errors of a recognition are
shown in the status bar and logged in full.

The licences of Tesseract, its libraries and the language data are in
`THIRD-PARTY-NOTICES.txt` (in the packages under `_internal/`, macOS inside the `.app`), see
also [License](#license).

**Strip:** below the image the captures of the capture folder in pages of 20 (newest first;
a Steps recording counts as one entry; the last page holds the rest). Click one to open it.
With the strip focused (click it, `Down`, `Tab` or `F6` to it), the arrow keys, `Home` and
`End` move the mark and `Enter` or `Space` opens the marked entry (a Steps recording at its
first image); the focus stays in the strip. `Up` or `F6` returns to the image.

**Dragging:** drag an entry from the strip into another program (mail, chat, file manager) to pass
on its file. It is always a copy, the capture stays in the folder. The edited version
(`…_edited.png`) is used if there is one, otherwise the original; unsaved annotations of the image
shown are saved first, so its redactions are included. If that save fails, nothing is dragged and a
message says so. A Steps recording hands over all its images as single files, each in its edited
version if there is one.

**Deleting:** with the strip focused, `Delete` or `Backspace` moves the marked capture to the
system trash at once, without asking; its `_edited.png` and `_edited.json` go with it, a Steps recording goes
as its whole folder. Restore it from the trash if that was a mistake. The status bar says
"Moved to the trash: <name>". The mark moves to the next older capture (at the end of the
list to the newer one) and the focus stays in the strip. If the deleted capture was the one
shown, the editor opens the newly marked one; its unsaved annotations are dropped.

With the focus in the image, `Delete` removes the selected annotations; with nothing selected it
moves the image shown to the trash. The toolbar button **Delete** does the same, wherever the
focus is. Of a Steps recording only the image shown goes, and the others keep their numbers
(`001.png`, `003.png`); with its last image the whole folder goes. `Backspace` in the image only
ever deletes annotations; on a Mac notebook use `Fn`+`Backspace` or the button for the image.

Where the drive has no trash (some network drives and USB sticks), nothing is deleted and a
message says so.

If there are older captures, the last entry of the strip is a triangle pointing right
("Older captures"); from the second page on, the first entry is a triangle pointing left
("Newer captures"). The triangles are as large as a thumbnail. A click on a triangle, or
`Enter` or `Space` on it, shows that page; the image shown stays. The mark then stays on the
triangle of the same direction on the new page, so pressing again pages on; on the last page
(no "Older captures") it is on the last capture, on the first page (no "Newer captures") on
the first capture. `Right` with the mark on the right triangle, or `Left` on the left one,
also pages, but puts the mark on the first capture of the older page (going newer: on the
last capture of the newer page), so holding the arrow key runs through all captures and
pages. The other arrow key just moves the mark off the triangle. A new capture and Open editor
always return the strip to the first page; opening a capture shows the page it is on.

With the focus in the image, `Left` / `Right` open the capture before / after the one shown,
at once, and the mark follows. They continue across pages: `Right` on the last capture of a
page shows the next page and opens its first capture, `Left` on the first capture the
previous page and its last capture; the triangles are skipped. Only at the very newest and
the very oldest capture nothing happens. They start from the image shown, even when the
strip shows another page. Leaving the image saves its annotations as for a click in the
strip. An image that is not in the capture folder (a capture that could not be saved, an
editor without an image, an image from a previous capture folder) counts as standing before
the newest capture: `Right` opens the newest, `Left` does nothing.

The strip has four thumbnail sizes, 120×72, 180×108, 240×144 and 300×180, in one row; the
strip is as high as the size needs and the window keeps its size. Change it with `Ctrl` +
wheel over the strip, or `Ctrl++` / `Ctrl+-` while the strip has the focus. A size is only
offered while the strip takes at most half the window height. When the window gets smaller,
the strip falls back to the largest size that still fits (the smallest if none does); the
chosen size stays remembered in the settings file and comes back when the window is large
enough again.

**Always on top:** toolbar toggle, off by default, remembered in the settings file.

While a capture runs (selection overlay, countdown or the capture itself) and during a whole Steps
recording, the editor is hidden so it is not part of the image; it comes back afterwards,
also when you cancel the capture.

## Settings dialog

Tray > **Settings...** opens it. **Save** applies everything at once, without a restart:

![The settings dialog: capture folder, shortcuts, Steps click mark, microphone and autostart](docs/images/settings.png)

| Field | Meaning |
|---|---|
| Capture folder | Where captures and Steps folders go; **Browse...** picks a folder. Must be an absolute path (`~` is allowed); it is created if missing. The editor strip switches to the new folder. |
| Region / Delayed region / Repeat last region / Region as text / Window / Fullscreen / Steps / Video / Scrolling / Open editor shortcut | Click the field (or `Tab` into it) and press the keys; the first usable combination counts, `Esc` cancels. **Reset to default** brings the original one back. |
| Countdown of Delayed region | Whole seconds, 1 to 30. |
| Steps click mark | Ring around the click and step number, independently. A running recording uses them from its next image on; they can also be switched in its [control window](#steps). |
| Microphone for videos | The one used from the next video on: the system's default or one of the connected ones, read when the dialog opens. One that is not connected stays in the list and is marked; a video then goes on without the microphone and says so. **Test** records 5 seconds of the microphone shown (also before Save) with a level bar, says whether it is too loud or almost nothing arrives, plays the recording and deletes it. **Stop** or closing the dialog ends the test; during a video it is off. screenshot does not change the level: do that in the sound settings of your system. |
| Autostart | Start screenshot when you log in, see [Autostart](#autostart). |

Which keys work as a shortcut:

- Letters, digits and signs together with `Ctrl`, `Alt` or `Win`/`Super`/`Cmd`; `Shift` alone is
  not enough. `F1` to `F12` and `Print` (not on macOS) also alone or with `Shift`.
- Refused with a hint below the field: `Ctrl+C`, `Ctrl+X`, `Ctrl+V` (macOS: with `Cmd`), on
  Linux also `Ctrl+Shift+C` and `Ctrl+Shift+V`, the number pad, and a combination another field
  already has. To swap two shortcuts, give one of them a third combination first.
- On macOS `Ctrl` is the Control key and `Alt` the Option key.

**All shortcuts pause while the dialog is open**, also the one that stops a Steps or video recording
(use tray > Stop steps or Stop video). Save applies the new ones, Cancel brings the old ones back. If a new
combination is taken by another program, a message says which, **all previous shortcuts stay
valid**, and the dialog stays open for a correction; the shortcuts work again once it is
closed. The other values (folder, countdown, click mark, microphone, autostart) are saved even then, and
Cancel does not take them back. A shortcut you did not change does not stop Save when another
program holds it; a message names it once. The tray menu always shows the shortcuts of the
settings. If the autostart entry or writing `settings.json` fails, the message says so and the
new values, shortcuts included, already apply: Cancel then does not bring the old ones back.

On Linux with two keyboard layouts, a shortcut lies on the key of the layout that is active when
the program starts or the settings dialog closes. Switching the layout later does not move it.

Invalid values (relative folder, unknown key, the same shortcut twice) change nothing. The
dialog writes only `capture_dir`, `hotkeys`, `hotkey_codes`, `delay`, `microphone` and `steps` into `settings.json` and keeps every
other entry (the editor's, the last region, and keys of newer versions). If `settings.json` cannot be read
(broken by hand), it is **not** overwritten: the changes apply until Quit and a message
says the file has to be fixed or deleted. Errors are logged with the full message.

## Autostart

Off by default. Ticking **Start screenshot when I log in** in the settings dialog creates a
per-user entry, without admin rights, that starts the program you are running right now:

| Platform | Entry |
|---|---|
| Linux | `~/.config/autostart/screenshot.desktop` (`$XDG_CONFIG_HOME/autostart/` if set) |
| Windows | registry value `screenshot` under `HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Run` |
| macOS | LaunchAgent `~/Library/LaunchAgents/one.mqc.screenshot.plist` |

Unticking and Save removes the entry. The dialog shows the real state of the entry, not a
remembered setting: off, on (it starts this program), or "an entry exists, but it starts
... not this program".

**Moving the portable folder** (or unpacking a new version somewhere else) breaks the entry:
it still points at the old path, so nothing starts at login (or an old copy does). Open
Settings from the program at its new place: the dialog reports the mismatch, and Save points
the entry here. Deleting the folder leaves the entry behind; remove it in the dialog first,
or delete the file / registry value listed above.

Platform notes:

- **macOS:** move `screenshot.app` with the Finder (e.g. to Applications) before ticking
  autostart. An app started straight from the unpacked download runs from a temporary copy
  (App Translocation); the dialog then refuses autostart with a message. macOS 13 and later
  shows a "Background Items Added" notice; the item can be switched off in System Settings >
  General > Login Items, which the dialog does not see.
- **Windows:** Task Manager > Startup apps can disable the entry; the dialog does not see
  that either and still shows "on".
- **Linux:** the entry starts the AppImage file itself (not its temporary mount under
  `/tmp`), so moving or renaming the file breaks it as above. The desktop's own startup settings (e.g. Cinnamon "Startup Applications") show
  the entry as "screenshot" and can disable it there.
- **From source** (`uv run python -m screenshot`) the checkbox is disabled: an entry would
  depend on the project folder and its `.venv`. Use the built program, or create an entry by
  hand that runs `uv run --directory /path/to/screenshot python -m screenshot`.

## Settings and log

Both live in one folder in the user profile, outside the program folder, so they survive
an update:

| Platform | Folder |
|---|---|
| Linux | `~/.config/screenshot/` |
| Windows | `%LOCALAPPDATA%\screenshot\` (e.g. `C:\Users\you\AppData\Local\screenshot\`) |
| macOS | `~/Library/Preferences/screenshot/` |

`settings.json` (UTF-8) is created with the defaults on the first run:

```json
{
  "capture_dir": "/home/you/Pictures/screenshot",
  "delay": 5,
  "last_region": null,
  "permissions_asked": null,
  "hotkeys": {
    "region": "Ctrl+Alt+R",
    "delay": "Ctrl+Alt+D",
    "last": "Ctrl+Alt+G",
    "text": "Ctrl+Alt+O",
    "window": "Ctrl+Alt+W",
    "fullscreen": "Ctrl+Alt+F",
    "steps": "Ctrl+Alt+S",
    "video": "Ctrl+Alt+V",
    "scroll": "Ctrl+Alt+L",
    "editor": "Ctrl+Alt+E"
  },
  "hotkey_codes": {},
  "microphone": null,
  "steps": {
    "ring": true,
    "number": true
  },
  "editor": {
    "always_on_top": false,
    "strip": 120,
    "frame": {"colour": "#e61e1e", "size": 4},
    "arrow": {"colour": "#e61e1e", "size": 4},
    "text": {"colour": "#e61e1e", "size": 24},
    "number": {"colour": "#e61e1e", "size": 24}
  }
}
```

- `capture_dir`: absolute path, `~` is allowed.
- `delay`: countdown of Delayed region in whole seconds, `1` to `30`.
- `last_region`: written by Region and Delayed region for Repeat last region, e.g.
  `{"screen": "DP-1", "rect": [100, 200, 640, 360]}`: the screen's name and the area on it
  (x, y, width, height from the screen's top left corner, before scaling).
- `permissions_asked`: macOS only, the version in which you clicked **Later** in the permissions
  window. Set it to `null` to see the window again while a permission is missing.
- `microphone`: written by the settings dialog, `null` for the system's default, else the system's id
  and the name of the chosen one, e.g. `{"id": "alsa_input.usb-...", "name": "Headset"}`.
- `steps.ring` / `steps.number`: `true` or `false`; switch the click ring and the step
  number in Steps images on or off independently.
- `editor`: written by the editor itself whenever you change a tool style, Always on
  top or the strip size (only this key is replaced, the rest of the file stays as it is).
  `strip` is the thumbnail width of the chosen strip size: `120`, `180`, `240` or `300`. `colour` is one of
  `#e61e1e`, `#ffd400`, `#2fb344`, `#1e6fe6`, `#000000`, `#ffffff`; `size` is a line width in
  image pixels (`2`, `4`, `8`) for frame and arrow, a font size in image pixels (`16`, `24`,
  `36`) for text and number.
- Entries missing from an older file (e.g. `window`, `steps` from version 0.2, `editor`
  from 0.3, the `editor` hotkey and `strip` from 1.1, the `scroll` hotkey from 1.7, the `delay`, `last` and `text` hotkeys and `delay` from 1.8, `hotkey_codes` from 1.12, the `video` hotkey from 1.18) use their defaults; the file itself
  is not rewritten at start.
- `hotkey_codes`: written by the settings dialog, the system's key code of each recorded hotkey,
  e.g. `{"Ctrl+Alt+Y": 6}`. It belongs to this computer and keyboard; an entry counts only for
  exactly that text, so a hotkey edited by hand works without it.
- Hotkeys typed by hand (all of them stay valid in the dialog): modifiers joined with `+`, then one key. Modifiers: `Ctrl`, `Alt`, `Shift`,
  `Super` (also `Win`, `Meta`; on macOS also `Cmd`, `Option`). Keys: a letter or digit
  (needs a modifier), `F1` to `F12`, `Space`; Windows also `F13` to `F24` and `Print`;
  Linux any X keysym name. On macOS letters typed by hand mean key positions of the US layout
  (on a German keyboard `Y` is the key labelled Z); recorded ones mean the key you pressed.

A missing or unreadable file, or an invalid value, falls back to the defaults and is
logged; a broken file is left untouched so you can fix it. Changes made in the
[settings dialog](#settings-dialog) take effect at once; changes made by editing the file
take effect after a restart. The file is written via a temporary file, so an interrupted
write does not leave a half-written file.

`screenshot.log` (UTF-8; from source also printed to the terminal): start with version,
Qt and platform details, every screen with geometry and scale factor, every screen plugged
in, unplugged or changed while screenshot runs, on Linux every self-restart for missed
monitors with the reason (the monitors of the X server and those Qt knows), every grab with the
pixmap size, scale factor and a hint whether the image is blank, every capture with file
name, the number of windows found for window capture, Steps start (region, folder) and
stop (image count), ring or number switched during a recording, every step with click position and how many milliseconds after the
press the image was taken, every video with region, size, pauses, sound switched or lost, length and images per second, every editor save with file name, every drag from the strip with
the file names, the number of suggested redactions, every Open editor command
(also when it is ignored) and strip size change, every change of hotkeys,
settings and the autostart entry, all errors with the full traceback, including unhandled
errors and Qt warnings. The log is never rotated or trimmed; delete it while screenshot is
not running if it gets large.
When reporting a problem, send this file.

## Build and release

GitHub Actions (`.github/workflows/release.yml`) builds on Ubuntu, macOS and Windows: tests,
PyInstaller build (`screenshot.spec`, one folder; macOS a `.app`), a start test of the
built program, then the zip (Windows), the disk image (macOS, tested with the real `install-mac.sh`
on the build machine: first installation, already current, update) or, on Linux, an AppImage: the build folder
plus `AppRun`, `screenshot.desktop` and the icon (rendered from `app_icon()` during the
build), packed by appimagetool 1.9.1 (download pinned and checked by SHA-256), followed by a
start test of the AppImage itself.

- **Release:** set `VERSION`, commit, then tag and push. The tag must equal `v` + `VERSION`,
  otherwise the build fails.

  ```bash
  git tag v1.3.0
  git push origin v1.3.0
  ```

  The zip, the disk image and the AppImage appear under Releases. `install-mac.sh` finds the
  disk image by its name, so do not rename it; the script itself is read from `main`.
- **Test build without a release:** GitHub > Actions > release > Run workflow. The files are
  attached to the workflow run as artifacts (kept 90 days at most).

Local build (for the current platform only):

```bash
uv run pyinstaller --noconfirm screenshot.spec
uv run pytest -q tests/frozen_check.py   # starts the built program offscreen, checks pynput is bundled, its OCR reads German and English and it writes a video
```

The Linux build pulls in `evdev` (a dependency of `pynput`, unused by screenshot), which
`uv sync` compiles from source; it needs a C compiler and the kernel headers.

## Known limits

- Unsigned builds (see above). The macOS build is for Apple Silicon with macOS 15 or newer.
- Linux: holding a hotkey down triggers it repeatedly (X key autorepeat).
- macOS: the live menu bar may stay above the region overlay, so a drag cannot start there.
- A region lies within one screen. Mixed scale factors on several monitors are untested.
- Linux: Qt can miss a monitor that is plugged in while screenshot runs. screenshot therefore
  compares its screens with the X server's monitors every 5 seconds and restarts itself if they
  differ at two checks in a row; the tray icon disappears for a moment. It never restarts during
  a capture or recording, or while the editor or the settings are open; close the editor if a
  message asks for it. There is one restart per monitor arrangement: if that does not help, a
  message asks you to quit and start screenshot. As after Quit, it depends on the desktop whether
  an image copied before stays in the clipboard. An AppImage started with
  `--appimage-extract-and-run` cannot restart itself and only shows the message. On Windows and
  macOS changes of the screens are only logged.
- Delayed region on Linux: an open menu usually holds the keyboard, so the shortcut that cancels
  the countdown may not arrive while the menu is open.
- Window capture on Linux needs a window manager that publishes `_NET_CLIENT_LIST_STACKING`
  (Cinnamon/Muffin, GNOME, KDE, Xfce do).
- Steps: the image is taken when the click reaches screenshot, a few milliseconds after the
  press (logged per step). An application that changes its display already on the press
  may show that change. If the tray menu is drawn by the panel rather than by screenshot
  and lies inside the region, choosing Stop steps there adds one image.
- Quitting during a Steps recording keeps the images so far but writes no final image.
- Video: on macOS every image is cut from a grab of the whole screen, so the images per second can be
  well below 30 there. Measured so far only on Linux: 29.8 at 2312×1264. If the tray menu, a
  message or another window lies over the region, it is in the video.
- Video sound: recorded with the young package `capture-system-or-process-audio` (first released in November
  2026, pinned to the version whose source was read) and so far not tested with real devices on any system. If the clocks of sound
  device and computer drift apart, the sound is corrected by 50 ms at a time, which may click softly.
- Scrolling: elements that stay in place inside the rectangle but do not span its full width
  at the top or bottom and lie more than 32 pixels from its side edges (a sticky side bar, a
  chat button, a cookie banner) either stop the
  capture early (no overlap) or appear several times; choose a rectangle without them.
  Pages that load more content endlessly stop at the 20,000 pixel limit. Rectangles lower
  than 50 pixels are refused. Only downward scrolling, no sideways. Smooth-scrolling
  animations longer than 300 ms or fractional scale factors that render text differently
  after each step can end the capture early with the no-overlap message.
- Steps control window: only screenshot's own drag is kept off the region. A window manager
  move (e.g. `Alt`+drag on Linux) can still put it there; clicks on it then still make no
  image, but it is visible in the images. It is kept out of the focus with Qt's "does not
  accept focus" flags (X11: input hint off, Windows: no-activate tool window, macOS:
  non-activating panel); this is untested on Windows and macOS.
- Editor: line widths and font sizes are in image pixels, so on a HiDPI capture they look
  thinner on screen than on a 100 % capture. Small images are shown at 100 % when fitted,
  never enlarged; zoom in to see them larger. The selection handles are sized in image
  pixels too, so they grow with the zoom. Text and Number are resized with the size list, not with handles; frames, blur and redacted areas
  have handles on two opposite corners only.
- Editor: blur uses fixed 16 px blocks; very large text (above about 40 px) stays
  guessable, smaller text can sometimes be reconstructed (use Redact). Blur pixelates the captured image only; an annotation under a blur area is
  hidden by it, not pixelated.
- Settings: changing the shortcuts releases the old ones for a moment before the new ones
  are reserved; if one new combination fails, all shortcuts go back to the previous ones
  (not just the failing one). Recording `Print` in the settings on Windows is untested on a
  real keyboard. Autostart: see the platform notes under [Autostart](#autostart).
- The log file grows without limit (no rotation).

## Tests

```bash
uv run pytest
```

The tests need no display (Qt `offscreen` platform, set inside the tests). They cover file
names and collisions, HiDPI cropping, settings load/save/broken file, hotkey parsing for all
three platforms, the X11 grab logic against a fake X display, the Windows and macOS
registration and event handling with faked system calls, the capture flow with
simulated mouse and keyboard input, window hit-testing and the X11 window list against a
fake display, native-to-logical coordinate mapping, the Steps folder, numbering, click
mark and recording flow with a faked click listener (including the control window: its
placement on all four sides, on another screen or not at all, refused drags onto the
region, clicks on it, switching ring and number, Pause/Resume, Stop, and Cancel deleting only the recording's own
folder), the scrolling capture (joining synthetic images with and without overlap, fixed
bars, the height limit and HiDPI; the flow with a faked wheel, pointer and `Esc` listener:
step size, the end, stopping by `Esc`, hotkey and click, mouse moves that only put the pointer
back, the refused low rectangle), Video (really encoded and read back: times, colours, sizes, pauses, the
pointer, a slow or lost screen, a full disk, Cancel, Quit, a file left by a crash; the place of the
sound in the video, late sound, a wrong clock, switching, a refused and an unplugged device; showing and playing it in the editor; only the
screen, the sound devices and the player are faked), Region as text (only the text of the selection, no file, no
editor, the clipboard kept without a result), Repeat last region (after a restart, and when the
area no longer fits), Delayed region (selection, countdown, cancel, ignored shortcuts, a screen
unplugged meanwhile), monitors Qt missed (the comparison, when screenshot restarts itself and
when not, with a faked X server and without really starting a process), the macOS permissions window, the tray icon click, and the editor (all tools driven with
simulated mouse and keys, undo/redo, blur, redact, crop, saving rules, editing saved annotations again and damaged annotation files, Steps paging, strip with
click, `Enter` and `Space`, strip pages with their triangles and arrow keys, settings memory, Open editor with and without captures and while
capturing, zoom keys and wheel, middle-button panning, drawing while zoomed, strip sizes
and their fallback, `F6` / `Esc` / `Home` / `End`, the focus frame colour as actually
painted, the toolbar icons and tooltips, Copy text: the image handed to Tesseract, the
bundled version in the log, the disabled button without language data, errors of the
recognition process, and with the bundled Tesseract the recognised text, timeout and Quit;
Suggest redactions: the patterns, the covered areas, undo, crop and blur; dragging from the strip
up to the start of the drag, not the drop into a real program), the settings dialog (validation, recording shortcuts with the
rules of all three platforms, pause while it is open, Save, Cancel, fallback when one is taken,
keeping unknown settings keys, broken files), releasing hotkeys on all three platforms, and
the autostart entries of all three platforms (written into a temporary folder or a fake
registry), and `install-mac.sh` with stand-ins for the macOS commands (installation, update, every
failing step, interruption, a broken download). Real captures, the tray icon, real hotkeys, the real window lists, real click
listening and a real login with autostart are checked by hand.

## README pictures

The pictures in `docs/images/` come from the real editor and settings dialog, filled with a
made-up dashboard instead of real captures. After a change to these windows, render them again:

```bash
uv run python tools/readme-screenshots.py
```

It runs Qt offscreen (no window, no display needed) and overwrites `docs/images/editor.png`,
`steps.png` and `settings.png`. The autostart line of the settings dialog is replaced by a
neutral text, so no path of the machine ends up in a picture.

## Prototype

`prototype.py` is the throwaway feasibility prototype (see `Machbarkeit.md`). It is kept for
reference only and is not part of the app.

## License

screenshot is free software under the GNU General Public License, version 3 or later
(`LICENSE`). It is GPL because the packages bundle the video encoders x264 and x265 and, on Linux,
jbigkit with Tesseract (all GPL-2.0-or-later, text in `LICENSE-GPL-2.0.txt`). FFmpeg, which writes
the videos, is under the LGPL (`LICENSE-LGPL-3.0.txt`). The packages contain these licence texts and
`THIRD-PARTY-NOTICES.txt` next to the program files, including the written offer for the
source code of these libraries. H.264 is covered by patents in some countries; whether that matters
for your use is for you to check. Whoever passes a package on must pass these files on with it.
