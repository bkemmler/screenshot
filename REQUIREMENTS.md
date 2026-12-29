# Requirements specification `screenshot`

As of 2026-12-29, document version 21 (F-91 added and implemented, it extends F-51 and F-89; version 20: F-89 implemented, F-90 added and implemented, it changes F-26, F-60 and F-88; version 19: F-88 added and implemented, F-89 added; version 18: F-45 changed for macOS; version 17: F-87 added and implemented, it changes the delivery on macOS to a disk image; version 16: F-86 added and implemented, it extends F-14 and F-18; version 15: F-85 added and implemented; version 14: F-83 and F-84 added and implemented; version 13: F-82 added and implemented, it extends F-41; version 12: F-81 added and implemented, it changes F-72; version 11: F-80 added and implemented, it replaces F-34; version 10: F-79 added and implemented; version 9: F-74 to F-78 added, implemented and accepted on Linux; version 8: F-18, F-29, F-45 added to M5 after a third alignment; version 7: M5 implemented; M3 and M4 accepted on Linux; version 4: F-05 refined after a second alignment: F-05, F-06, F-17,
F-25, F-27, F-28, F-32, F-36).
Basis: the alignment of 2026-12-18 (questions Q1 to Q40), the alignment on F-05 of the same
day (questions Q1 to Q17) and the [feasibility report](Machbarkeit.md) (German).

**Status values** used for requirements and milestones:

| Status | Meaning |
|---|---|
| ⬜ open | not built yet, or built only in part |
| 🔧 implemented | built and checked by the development session; the client has not accepted it yet |
| ✅ approved | tested and accepted by the client in an acceptance test |

A requirement becomes *approved* only when all of it is accepted. Where a part is already
approved, the note says which. Acceptance on Windows and macOS is tracked per milestone in
section 7, not per requirement: until M2 is approved, *approved* means "accepted on Linux".

## 1. Goal

`screenshot` is a screen capture tool with an editor and a step recorder, for the client and
the client's colleagues. Building it ourselves is necessary because no existing tool offers a
step recorder, and none combines scrolling capture, video and an editor on Linux and macOS.

## 2. Constraints

| Item | Decision |
|---|---|
| Platforms | Linux (X11 only), macOS, Windows |
| Linux under Wayland | not supported; a clear message appears at start |
| Delivery | portable, no installation, no admin rights: Linux one AppImage file (`screenshot_vX.Y.Z_linux_amd64.AppImage`, changed 2026-12-19, before: zip), Windows a portable folder as a zip, macOS a disk image (`screenshot_vX.Y.Z_macos.dmg`, changed 2026-12-28, before: zip), installed by one command (F-87) or by hand |
| Signing | none; users confirm the SmartScreen warning (Windows) or release the app by hand (macOS) |
| UI language | English, no translations |
| Documentation | `README.md` in English |

## 3. Functional requirements, version 1

### 3.1 Capture

| No. | Requirement | Status | Note |
|---|---|---|---|
| F-01 | **Region:** the user drags a rectangle. The selection lies within one screen. `Esc` or a right click cancels. With several screens the frozen image follows the pointer: the screen the pointer enters is frozen at that moment, the screen it leaves runs live again and is frozen anew with its then current content when the pointer returns. While the mouse button is held, the screen does not change. The same holds for the region selection of Steps (F-10); the recording then runs on the screen of the selection. Window and fullscreen are unchanged. (Extended on 2026-12-19 at the client's request; before: only the screen under the pointer at the moment of triggering.) | ✅ approved | Approved by the client on 2026-12-19 for Linux, including the extension for several screens (three screens, X11/Cinnamon); Windows and macOS untested. History: M1 approved for one screen; extension for several screens built by Claude Opus 5.5 in `5830ae7` (version 1.1.0, 171 automatic tests green). Client test on 2026-12-19 with three screens (Linux, X11/Cinnamon) failed: the overlay stayed on the start screen, no region could be drawn on the others. Corrected by Claude Opus 5.5 in `19dd8bc` (overlay is hidden, placed and shown again instead of moved; cause assumed, not proven; 171 tests green, extra log lines show the real overlay position); client retest on 2026-12-19: the dimmed overlay now follows the pointer and selection and saved content on the other screens, `Esc`/right click after a change, drag to the edge and Steps after a change all pass (reported by the client, log not seen). The build for tag `v1.1.0` failed on Windows in one test (probed pixel beside the number badge, whose width depends on the font; macOS and Linux green); test corrected by Claude Opus 5.5 in `52ed4cd`, Windows run not yet repeated. Known limits: the pointer is polled every 50 ms, so the screen left can be seen live for a moment; the overlay may flicker briefly on a change; whether `Esc` arrives after a move on Windows and macOS is unverified. |
| F-02 | **Window:** on hover the window under the pointer is highlighted; a click captures it including its title bar. | ✅ approved | M3 |
| F-03 | **Fullscreen:** with several screens the user picks the screen with a click; the screen under the pointer is highlighted, `Esc` or a right click cancels. The capture shows the state at the moment of triggering. With a single screen the capture happens at once. (Changed on 2026-12-18 at the client's request; before: the screen under the pointer, without a click.) | ✅ approved | M1 |
| F-04 | The mouse pointer is not visible in the images. | ✅ approved | M1 |
| F-05 | After every capture (region, window, fullscreen) the editor opens with the image; there is no switch to turn this off. There is exactly one editor window: it is reused and comes to the front with the focus. The unedited original is in the clipboard at once. Fixed order: save, clipboard, editor; an error in one step is logged and shown as a tray message and does not stop the following steps. | ✅ approved | clipboard approved in M1; editor built in M4 |
| F-06 | When a capture is triggered, a visible editor is hidden first, so that it never appears in the image; the resulting delay of about 0.1 to 0.2 s is accepted. During a Steps recording the editor stays hidden from start to stop. | ✅ approved | M4 |

### 3.2 Steps (step recorder)

| No. | Requirement | Status | Note |
|---|---|---|---|
| F-10 | The Steps shortcut starts the region selection and then the recording at once. The same shortcut or the tray menu stops it. | ✅ approved | M3 |
| F-11 | While recording, the region has a visible frame. The frame does not appear in the images, and the application inside the region stays usable. | ✅ approved | M3 |
| F-12 | Every left or right click inside the region produces an image of the region. Clicks outside, keyboard input and scrolling produce none. | ✅ approved | M3 |
| F-13 | The image shows the state before the application reacts to the click. | ✅ approved | M3 |
| F-14 | The click position is marked with a ring and the running step number. Ring and number can be switched off separately in the settings. The mark must not make the clicked element unreadable. | ✅ approved | M3, via `steps.ring` and `steps.number` in the settings file; dialog see F-51 |
| F-15 | Stopping produces a final image without a mark. | ✅ approved | M3 |
| F-16 | Every recording lies in its own subfolder `YYYY-MM-DD_HH-MM-SS_steps/` with `001.png`, `002.png` … | ✅ approved | M3 |
| F-17 | After stopping, the editor opens. The recording appears as one entry in which the user pages through the images and edits each one. A Steps recording puts nothing into the clipboard. | ✅ approved | M4 |
| F-18 | **Steps control window:** during every recording a small window stays on top, showing the number of click images (without the final image) and the buttons "Pause", "Stop" and "Cancel". It never appears in an image: it always lies outside the region (below the frame, otherwise above, otherwise right or left of it) and cannot be dragged into the region. If the region leaves no room on its screen, the window appears on another screen; with a single screen there is no control window, and a tray message says that the Steps shortcut or the tray menu stops the recording (no Pause or Cancel then). Clicks on it never produce an image, and it does not take the keyboard focus. (Changed on 2026-12-18 at the client's request; before: inside a corner and visible in the images when the region fills the screen.) **Pause:** no images, the button reads "Resume", the frame changes colour, numbering continues afterwards, the other capture modes stay blocked. **Stop:** same as the Steps shortcut and the tray entry (F-10, F-15). **Cancel:** discards the recording: its folder is deleted, no final image, no editor; if images exist, the program asks once before. No shortcuts or tray entries for Pause and Cancel, no switch to hide the window. | ✅ approved for Linux and macOS on 2026-12-20 | M5, added 2026-12-18 |

### 3.3 Editor

| No. | Requirement | Status | Note |
|---|---|---|---|
| F-20 | Tools: frame (rectangle), arrow, caption (text), number (numbered marker, counts up by itself), blur, crop. | ✅ approved | M4 |
| F-21 | Blur pixelates the area coarsely instead of softening it. It is for looks: pixelated text can sometimes be reconstructed, for confidential content there is Redact (F-76; corrected on 2026-12-22, before: "so that text cannot be recovered"). | ✅ approved | M4 |
| F-22 | Annotations stay movable, resizable and deletable while editing. | ✅ approved | M4 |
| F-23 | Undo and redo for all editing steps. | ✅ approved | M4 |
| F-24 | Per tool: colour from a fixed palette and line width or font size. The last choice is remembered. | ✅ approved | M4 |
| F-25 | "Copy" puts the edited image into the clipboard. Without "Copy" the clipboard keeps the unedited original (F-05). | ✅ approved | M4 |
| F-26 | A strip shows the latest captures from the capture folder; a click opens the capture. | ✅ approved | M4 |
| F-27 | "Always on top": a toggle in the editor toolbar keeps the editor window above all other windows. Off by default; the choice is remembered in the settings file. | ✅ approved | M4 |
| F-28 | The editor window keeps its size and position when a new image arrives; the image is fitted into the window. Size and position are remembered until the program ends. | ✅ approved | M4 |
| F-29 | In the strip (F-26) the arrow keys only move the mark while the strip has the focus; Enter or Return opens the marked capture (a Steps recording at its first image). The focus stays in the strip. A mouse click still opens at once. F-36 applies as for every change of image. | ✅ approved for Linux and macOS on 2026-12-20 | M5, added 2026-12-18 |

### 3.4 Saving

| No. | Requirement | Status | Note |
|---|---|---|---|
| F-30 | Every capture is stored at once and unchanged as PNG in the capture folder: `YYYY-MM-DD_HH-MM-SS_<mode>.png`. | ✅ approved | M1 |
| F-31 | The capture folder is configurable. Default: subfolder `screenshot` in the user's pictures folder. | ✅ approved | M1, via `capture_dir` in the settings file; dialog see F-51 |
| F-32 | "Save" writes the edited version next to the original: `…_edited.png`. The original stays unchanged. There is one edited version per capture: editing the same capture again overwrites it; "Save as" keeps variants. | ✅ approved | M4 |
| F-33 | "Save as" asks for location and format (PNG or JPG). | ✅ approved | M4 |
| F-34 | There is no project format. Annotations cannot be changed individually after closing. | replaced by F-80 (was ✅ approved) | M4 |
| F-35 | Nothing is deleted automatically. Exceptions, both triggered by the user: "Cancel" in the Steps control window (F-18), and moving a capture to the system trash from the strip (F-72, version 1.6) or the image (F-81, version 1.11). | ✅ approved | M1 |
| F-36 | Unsaved annotations are saved silently as `…_edited.png` (F-32) on every change of image (a new capture, a click in the strip F-26) and when the editor window is closed; no question is asked. An image without annotations produces no `…_edited.png`. | ✅ approved | M4 |

### 3.5 Shortcuts and background operation

| No. | Requirement | Status | Note |
|---|---|---|---|
| F-40 | A separate global shortcut per capture mode. Defaults: `Ctrl+Alt+R` region, `Ctrl+Alt+W` window, `Ctrl+Alt+F` fullscreen, `Ctrl+Alt+S` steps. | ✅ approved | region and fullscreen in M1, window and steps in M3 |
| F-41 | The shortcuts can be changed in the settings dialog. | ✅ approved for Linux and macOS on 2026-12-20 | M5 |
| F-42 | The shortcuts are reserved with the system. If a combination is already taken, an error message appears. | ✅ approved | M1 |
| F-43 | The program keeps running as a tray icon when the editor is closed. The menu there offers all capture modes, the settings, the version number and Quit. | ✅ approved for Linux and macOS on 2026-12-20 | M5; tray with region, fullscreen, version and Quit approved in M1, window and steps in M3 |
| F-44 | Autostart is an option, off by default. | ✅ approved for Linux and macOS on 2026-12-20 | M5 |
| F-45 | A left click on the tray icon starts the region capture; the right click opens the menu. Fixed to region, no setting. During a Steps recording the click is ignored like the other modes. Double and middle click have no function of their own. On macOS too since 1.17.0 (changed on 2026-12-29 at the client's request; before: every click opened the menu there); `Ctrl`+click opens the menu there as well. | ✅ approved for Linux on 2026-12-20; 🔧 macOS (changed in 1.17.0) | M5, added 2026-12-18 |

### 3.6 Settings and operation

| No. | Requirement | Status | Note |
|---|---|---|---|
| F-50 | Settings live in the user profile (Linux: `~/.config/screenshot/`), not next to the program, and survive an update. | ✅ approved | M1 |
| F-51 | Settings dialog: capture folder, shortcuts, click mark and number for Steps, autostart. | ✅ approved for Linux and macOS on 2026-12-20 | M5 |
| F-52 | A log file in the settings folder records start, captures and all errors with the full error message. | ✅ approved | M1 |
| F-53 | The version number is in the file `VERSION` and in the tray menu. | ✅ approved | M1 |

### 3.7 Editor: opening, zoom and keyboard (version 1.2)

Agreed with the client on 2026-12-19. On macOS `Cmd` stands in for `Ctrl` in the editor keys.

| No. | Requirement | Status | Note |
|---|---|---|---|
| F-60 | **Open editor:** a tray menu entry "Open editor" and a global shortcut (default `Ctrl+Alt+E`, changeable in the settings dialog like the others, F-41/F-42) open the editor with the latest capture of the capture folder (a Steps recording at its first image); with an empty folder the window opens without an image. If the editor is already open, it only comes to the front and keeps its image and annotations. The focus is in the image. During a selection or a Steps recording the command is ignored and logged. The left click on the tray icon still starts region (F-45). | ✅ approved | M6, `0be27e4`; approved for Linux on 2026-12-19 |
| F-61 | **Zoom in the image:** `Ctrl`+wheel zooms at the pointer; `Ctrl`+`+` / `Ctrl`+`-` zoom in steps; `Ctrl`+`0` fits the image into the window; `Ctrl`+`1` shows 100 %. Range: from fitted to 800 %. No toolbar buttons. The zoom is shown in the window title behind the file name (e.g. "– 200 %"), nothing when fitted. Moving the zoomed image: wheel vertical, `Shift`+wheel horizontal, scroll bars, dragging with the middle mouse button; the left button stays with the tools. Every change of image fits again (F-28); paging within a Steps recording keeps zoom and position. | ✅ approved | M6, `0be27e4`; approved for Linux on 2026-12-19 |
| F-62 | **Larger strip:** the strip (F-26) has four sizes, thumbnails 120×72, 180×108, 240×144 and 300×180, one row, the strip as high as needed. The window keeps its size (F-28); a size is only available while the strip takes at most half the window height, and when the window shrinks the strip falls back to the largest size that fits. `Ctrl`+wheel over the strip changes the size; with the focus in the strip `Ctrl`+`+` / `Ctrl`+`-` do the same (with the focus in the image they zoom the image, F-61). The size is remembered in the settings file. | ✅ approved | M6, `0be27e4`; approved for Linux on 2026-12-19 |
| F-63 | **Keyboard:** `F6` moves the focus between image and strip; `Esc` in the strip returns to the image; after Enter the focus stays in the strip (F-29). Steps: `PageUp`/`PageDown` as before, new `Home` for the first and `End` for the last image, with the focus in the image. The tools keep the letter keys they have had since M4 (`V` select, `R` frame, `A` arrow, `T` text, `N` number, `B` blur, `C` crop); no further tool keys were added (corrected on 2026-12-19: the first wording "the tools stay mouse-operated" overlooked these keys). The arrow keys in the image: see F-64 (changed on 2026-12-19; before: no meaning of their own). | ✅ approved | M6, `0be27e4`, arrow keys changed by F-64 in `a4c072b`; approved for Linux on 2026-12-19 |
| F-64 | **Focus and paging with the arrow keys:** `Down` in the image moves the focus to the strip, `Up` in the strip moves it to the image; a mouse click into the image or the strip sets the focus too; `F6` and `Esc` stay (F-63). The area with the focus shows a blue frame of 2 pixels, the other none. `Left`/`Right` in the image open the previous/next capture in the order of the strip at once, the mark in the strip follows; nothing happens at either end; F-36 applies. In the strip the arrows still only move the mark and Enter opens (F-29). `Ctrl`+`Left` / `Ctrl`+`Right` page to the previous/next image within a Steps recording, with the focus in the image or in the strip. The arrow keys no longer scroll a zoomed image (wheel, `Shift`+wheel and the middle button remain, F-61). While a caption is edited, the arrows move the text cursor and trigger nothing. | ✅ approved | M6, added 2026-12-19, `a4c072b`; approved for Linux on 2026-12-19 |
| F-65 | **Key help:** `F1` shows a small window listing all keys of the editor and the global shortcuts with their current values; `F1`, `Esc` or a click closes it. A "?" button at the end of the toolbar opens it too. | ✅ approved | M6, added 2026-12-19, `a4c072b`; approved for Linux on 2026-12-19 |
| F-66 | **Focus on showing, green frame for Steps (version 1.2.1):** whenever the editor is brought to the front (after a region, window or fullscreen capture, after the end of a Steps recording, by "Open editor", also when it was already open with the focus in the strip), the focus is in the image. While the image has the focus and shows an image of a Steps recording, its frame (F-64) is green instead of blue: light green `#5fd35f` for the first and the last image (also for a recording with one image), dark green `#1e7d32` for the images in between; 2 pixels as before. The strip's frame stays blue; without focus the image has no frame. | ✅ approved for Linux on 2026-12-19 | added 2026-12-19, `3df0150` (1.2.1, Claude Opus 5.5). Client's test on 2026-12-19: the colour did not change when the shown image changed; cause: the frame was not repainted after the change, fixed in `2ceb953` (1.3.0) |
| F-67 | **Esc closes the editor (version 1.3):** `Esc` works in stages, each press triggers only the first that applies: 1. the key help is open: close it; 2. a caption is being edited: end the editing; 3. a tool other than "Select" is active: back to "Select"; 4. otherwise close the editor window exactly like the close button of the window (including its handling of unsaved changes); the program keeps running in the tray. This holds with the focus in the image and in the strip; `Esc` in the strip no longer returns to the image (`Up` and `F6` do, F-63/F-64). | ✅ approved for Linux on 2026-12-19 | added 2026-12-19, `2ceb953` (1.3.0, Claude Opus 5.5); changes F-63 |
| F-68 | **Toolbar icons (version 1.3):** every entry of the toolbar (the seven tools, Undo, Redo, Delete, Copy, Save, Save as, Prev, Next, Always on top, key help) is a button with an icon and no text; the tooltip gives name and key (e.g. "Frame (R)"). The icons are drawn in code (no icon files, no system icons), 24 pixels, in the text colour of the system so they are readable in light and dark themes, identical on Linux, Windows and macOS. Colour and size selection and the page display stay as they are. | ✅ approved for Linux on 2026-12-19 | added 2026-12-19, `2ceb953` (1.3.0, Claude Opus 5.5) |
| F-69 | **Paging in the strip (version 1.3):** the strip (F-26) shows the captures in pages of 20, newest first; the last page shows the rest. If there are older captures, the last entry of the strip is a triangle pointing right, as large as a thumbnail (it grows with the strip sizes, F-62); from the second page on the first entry is a triangle pointing left for the newer captures. A click on a triangle, or Enter on it (it is reached with the arrow keys like any entry), replaces the strip's content with that page; tooltips "Older captures" / "Newer captures"; no extra key, one line in the key help. After paging the image shown stays as it is; the strip is at the start of the new page with the mark on its first capture (going back: at the end, mark on the last). `Left`/`Right` in the image (F-64) continue across the page boundary: `Right` on the last capture of a page loads the next page and opens its first capture, `Left` on the first accordingly; the triangles are skipped; nothing happens only at the very first and very last capture. A new capture and "Open editor" always return the strip to page one. **Addition of 2026-12-19:** in the strip the space bar does everything Enter does (open the marked capture with the focus staying in the strip, F-29; page on a triangle). With the mark on the right triangle `Right` pages to the older captures, on the left triangle `Left` pages to the newer ones; the mark is then on the first/last capture of the new page, so a held arrow key runs through all pages. After Enter, space or a mouse click on a triangle the mark instead stays on the triangle of the same direction, so repeated presses page on; if the new page has no such triangle, the mark is on its last capture (going older) or first capture (going newer). This replaces the mark rule above for Enter, space and click. | ✅ approved for Linux on 2026-12-19 | added 2026-12-19, `3e00b57`, addition `e638ac9` (1.3.0, Claude Opus 5.5); changes F-26, F-29 and F-64 |

### 3.8 Text recognition (versions 1.4 and 1.5)

Agreed with the client on 2026-12-20.

| No. | Requirement | Status | Note |
|---|---|---|---|
| F-70 | **Copy text (OCR, German and English):** a toolbar button "Copy text" next to "Copy" (own icon, key `Ctrl+T`, line in the key help) recognises the text of the image shown and puts it into the clipboard as plain text; no result window, no selectable text in the image. Recognised is the capture without annotations: the whole image, or only the crop if one is set; for a Steps recording only the image shown. Engine: the Tesseract program of the system, found on the search path and started as a separate process (no new Python dependency), always with German and English together (`deu+eng`), no setting. The image is enlarged to twice its size before recognition if a test image with small text shows a benefit. The recognition runs in the background: the status bar shows "Recognising text…", the button is disabled meanwhile, the editor stays usable; if the image is changed meanwhile, the text of the original image is still copied; after 30 seconds it is aborted with a message. Result: line breaks as in the image, only empty lines at the start and the end are removed; the status bar gives the number of characters copied. If no text is found, the message says so and the clipboard stays unchanged. Without Tesseract (or without both languages) the button is disabled and its tooltip says "Tesseract is not installed"; if one language is missing, recognition runs with the other and the status bar names the missing one. This is checked once when the editor opens; everything is logged. The README describes how to install Tesseract on Linux, macOS and Windows. | ✅ approved for Linux on 2026-12-20 | added 2026-12-20, `9757ee9` (1.4.0, Claude Opus 5.5); decisions under "M6: state and deviations"; engine, availability check, missing-language message and README install section changed by F-71; since 1.8.0 areas under Blur and Redact are left out (F-76) |
| F-71 | **Tesseract in the packages (version 1.5):** Tesseract comes with screenshot in all three packages (AppImage, macOS zip, Windows zip), each usable on its own, so F-70 works without an installation. Engine: the Python package `tesserocr` (Tesseract 5.5.4 with Leptonica and its image libraries), a locked dependency, so it is present when run from source too. Language data: only German and English from `tessdata_fast` 4.1.0 (Apache-2.0), kept in the repository under `screenshot/tessdata/`, origin and checksums in `THIRD-PARTY-NOTICES.txt`. The system Tesseract is no longer used: no search on the search path, no language check, no install section in the README. The recognition runs in a second process of screenshot itself (argument `--ocr IMAGE RESULT`), so the flow of F-70 stays: background, abort after 30 seconds, stop on Quit. The button is disabled only if the bundled Tesseract cannot be loaded or a language file is missing; the reason is logged. At start the log names the Tesseract version, that it is the bundled one, and the folder of the language data; no change in the UI. The licence texts are in a file inside the package (`THIRD-PARTY-NOTICES.txt`), the README mentions it. At most 50 MB more per package. No release unless the built package of each platform recognises a test image with German and English text (smoke test of the build). macOS from version 15, because `tesserocr` exists for the Mac only from there. | ✅ approved for Linux and macOS on 2026-12-20 | added 2026-12-20, `fa58a76` (1.5.0, Claude Opus 5.5); changes F-70; decisions under "M6: state and deviations"; open point O-8 |

### 3.9 Deleting from the strip (version 1.6)

Agreed with the client on 2026-12-20.

| No. | Requirement | Status | Note |
|---|---|---|---|
| F-72 | **Move a capture to the trash with `Delete`:** only while the strip of the editor has the focus, `Delete` and `Backspace` move the entry marked in the strip to the system trash (Linux, macOS, Windows; Qt's own trash function, no new dependency). With a capture its edited version (`…_edited.png`) goes too; a Steps recording goes as its whole folder. In the image both keys keep deleting only the selected annotations. No confirmation: the status bar says "Moved to the trash: <name>", the log records it. Where there is no trash (network drive, USB stick, …) nothing is deleted, a message says so and the log has the details. Afterwards the mark is on the next older entry (at the end of the list: the newer one) and the focus stays in the strip. If the editor showed the deleted entry, it opens the newly marked one; unsaved annotations of the deleted one are discarded without asking. If it was the last capture, the editor shows no image. One line in the key help. Not included: several entries at once, undo with `Ctrl+Z` (restore from the trash), a toolbar button. Changes F-35. Since F-80 the `…_edited.json` goes too. `Delete` in the image and the toolbar button: see F-81. | ✅ approved for Linux on 2026-12-20 | added 2026-12-20 (1.6.0, Claude Opus 5.5) |

### 3.10 Scrolling capture (version 1.7)

Agreed with the client on 2026-12-21.

| No. | Requirement | Status | Note |
|---|---|---|---|
| F-73 | **Scrolling capture:** a new global shortcut `Ctrl+Alt+L` (changeable in the settings dialog, listed in the key help) and a tray entry "Scrolling". The user drags a rectangle as for Region, covering only the scrolling content; a rectangle lower than 50 pixels is refused with a message. The capture starts from what is visible: the program moves the mouse pointer to the middle of the rectangle and scrolls down with synthesized mouse wheel steps, waits 300 ms after each step and joins the images where they overlap. The step size is measured after the first step so that two images overlap by at least a third of the rectangle. Afterwards the pointer goes back where it was. During the capture a thin red frame lies outside the rectangle with the hint "Scrolling… Esc or click stops"; nothing covers the rectangle. The capture ends when the image no longer changes, at 20,000 pixels height, with `Esc` or with any mouse button (the click also reaches the application; the capture stops before its next image); what was captured so far is kept. Moving the mouse does not stop it: before each wheel step the pointer is put back into the middle (changed in 1.7.1; agreed first: a move of more than 20, then 100 pixels stopped). macOS without Input Monitoring: only a log line, a click cannot stop then. If two images do not overlap (video, animation), the capture stops there, keeps what matched, says so and writes the details to the log; nothing is joined unchecked. Result: `YYYY-MM-DD_HH-MM-SS_scroll.png` in the capture folder, in the clipboard, opened in the editor and listed in the strip; no single images, no mouse pointer. While Steps records, the shortcut is ignored like the other capture shortcuts. Linux (X11), macOS, Windows; macOS without the Accessibility permission: a message, and only the visible rectangle is saved. | ✅ Linux (1.7.1, approved by the client on 2026-12-21); macOS and Windows open | added 2026-12-21 (1.7.0, Claude Opus 5.5) |

### 3.11 Extensions of version 1.8

Agreed with the client on 2026-12-22 (/grill-me, Q1 to Q19). For all five: the tray order is
Region, Delayed region, Repeat last region, Region as text, Window, Fullscreen, Steps,
Scrolling, Open editor, without a submenu; the left click on the tray icon stays Region
(F-45). The three new global shortcuts can be changed in the settings dialog (F-41) and are
ignored during Steps and Scrolling like the other capture shortcuts. Redact and Paste each get
an icon of their own and a line in the key help.

| No. | Requirement | Status | Note |
|---|---|---|---|
| F-74 | **Region as text** (`Ctrl+Alt+O`): the user drags a region as for F-01; its recognised text (F-70, F-71) goes to the clipboard. No image is saved and no editor opens; an editor that was open before comes back. A tray message gives the number of characters. No text, an error or the 30-second limit: only a message, the clipboard stays unchanged. The temporary image is deleted right after the recognition; the text is never logged. | ✅ Linux (1.8.0, approved by the client on 2026-12-22) and Windows (2026-12-23); macOS open | added 2026-12-22 (Claude Opus 5.6); decisions under "M6: state and deviations" |
| F-75 | **Delayed region** (`Ctrl+Alt+D`): the user drags a region as for F-01, then a countdown runs, then this area is captured as it looks at that moment, so open menus and tooltips can be captured (order changed by the client on 2026-12-22; agreed first: countdown, then the selection in the frozen screen). Whole seconds from 1 to 30, default 5, in the settings dialog. A small countdown stands at the bottom right of the screen with the pointer; a red frame shows the area; both take no focus, let clicks through and are not in the image. The editor is hidden from the selection to the capture. Other capture shortcuts are ignored until the end; the same shortcut cancels (not `Esc`, which would close the menu) and brings the editor back. | ✅ Linux (1.8.0, approved by the client on 2026-12-22) and Windows (2026-12-23); macOS open | added 2026-12-22 (Claude Opus 5.6); decisions under "M6: state and deviations" |
| F-76 | **Redact** (`X`): a tool of its own next to Blur that covers an area with opaque black, without colour or size, movable, resizable and deletable. "Copy text" leaves out what lies under Redact and Blur (changes F-70). Blur is for looks, Redact for confidential content (corrects F-21: pixelated text can sometimes be reconstructed). The README says that the original in the folder and in the clipboard stays unredacted: pass on only `…_edited.png`, or press "Copy" first. | ✅ Linux (1.8.0, approved by the client on 2026-12-22) and Windows (2026-12-23); macOS open | added 2026-12-22 (Claude Opus 5.6); decisions under "M6: state and deviations" |
| F-77 | **Repeat last region** (`Ctrl+Alt+G`): captures the same area again at once, then like Region (`…_region.png`, clipboard, editor). The area is stored in the settings file and survives a restart; only Region and Delayed region are remembered. If there is none yet or it no longer fits its screen: a message, then the normal selection. | ✅ Linux (1.8.0, approved by the client on 2026-12-22) and Windows (2026-12-23); macOS open | added 2026-12-22 (Claude Opus 5.6); decisions under "M6: state and deviations" |
| F-78 | **Paste** (`Ctrl+V` or the toolbar button "Paste" next to "Copy"): opens an image from the clipboard, or an image file copied in the file manager, as a new capture `YYYY-MM-DD_HH-MM-SS_paste.png` that the strip lists. Open annotations are saved first (F-36); the clipboard stays unchanged. Without an image: only a message in the status bar. While a caption is edited, `Ctrl+V` pastes text into it. No dialog for opening files. | ✅ Linux (1.8.0, approved by the client on 2026-12-22) and Windows (2026-12-23); macOS open | added 2026-12-22 (Claude Opus 5.6); decisions under "M6: state and deviations" |

Agreed with the client on 2026-12-22 for version 1.9 (macOS only):

| No. | Requirement | Status | Note |
|---|---|---|---|
| F-79 | **All macOS permissions at the start:** if Screen Recording, Accessibility or Input Monitoring is missing, one window at the start lists all three with their purpose and state. "Allow..." next to a missing one shows the system prompt and opens its page in System Settings; one restart at the end, with a "Quit screenshot" button. Nothing appears if all are allowed. Without Screen Recording the window comes at every start; if only the others are missing, until "Later" is clicked, then again with the next version. The messages of Steps and Scrolling stay. | 🔧 implemented (1.9.0) | added 2026-12-22 (Claude Opus 5.6); decisions under "M6: state and deviations" |

Agreed with the client on 2026-12-22 for version 1.10:

| No. | Requirement | Status | Note |
|---|---|---|---|
| F-80 | **Annotations stay editable:** saving (`Ctrl+S` and the silent save, F-36) also writes `…_edited.json` next to `…_edited.png`: all annotations, the crop and a checksum of the PNG; for Steps one per image. Opening the capture again shows the original with the annotations as movable, changeable, deletable objects, redacted areas included; the undo history starts empty. If the JSON is missing, damaged or does not match the PNG, the PNG opens with the annotations merged in, as before; damaged or not matching: also a status bar message and a log entry. A button "Reset crop" shows the whole image again and can be undone. If all annotations are deleted, both files are overwritten, not removed. `Delete` in the strip takes the JSON along (F-72). If only the JSON cannot be written: message and log, the image counts as saved. "Save as" and Copy write no JSON. Always on, no setting. | ✅ Windows (approved by the client on 2026-12-23); 🔧 Linux and macOS | added 2026-12-22 (Claude Opus 5.6); replaces F-34; decisions under "M6: state and deviations" |

Agreed with the client on 2026-12-22 for version 1.11:

| No. | Requirement | Status | Note |
|---|---|---|---|
| F-81 | **Delete the image shown:** the toolbar button "Delete" and the key `Delete` in the image remove the selected annotations; with nothing selected they move the image shown to the system trash, with its `…_edited.png` and `…_edited.json`, without asking, and the next one is shown. Of a Steps recording only the image shown goes, the others keep their numbers; with its last image the whole folder goes. `Backspace` in the image only deletes annotations. In the strip nothing changes (F-72). Unsaved annotations of the deleted image are dropped. | ✅ Windows and, for the trash button, macOS (approved by the client on 2026-12-23); 🔧 Linux | added 2026-12-22 (Claude Opus 5.6); changes F-35 and F-72; decisions under "M6: state and deviations" |

Agreed with the client on 2026-12-23 for version 1.12:

| No. | Requirement | Status | Note |
|---|---|---|---|
| F-82 | **Record shortcuts by pressing the keys:** in the settings dialog a click into a shortcut field (or `Tab`) starts the recording; the first complete combination counts, `Esc` cancels. Readable display (`Ctrl+Alt+S`), a button "Reset to default" per field. Letters, digits and signs only with Ctrl, Alt or Cmd/Win/Super (Shift alone is not enough); `F1` to `F12` and the Print key also alone or with Shift; no Print key on macOS. Refused with a hint below the field: Ctrl/Cmd+C, X, V, on Linux also Ctrl+Shift+C and V, and a shortcut another field already has. All shortcuts pause while the dialog is open, also the one that stops Steps (tray menu instead); Save applies the new ones, Cancel starts the old ones again. If a new one cannot be registered, the old ones apply again and a message appears. The dialog can be open only once. Stored shortcuts stay valid, also hand-written ones such as `Ctrl+Space`. The system's key code is stored in addition to the text. macOS: the event handler is installed only once. | 🔧 Linux, macOS and Windows | added 2026-12-23 (1.12.0, fixes 1.12.1 and 1.12.2, Claude Opus 5.6); extends F-41 and F-51; decisions under "M6: state and deviations" |

Agreed with the client on 2026-12-23 for version 1.13:

| No. | Requirement | Status | Note |
|---|---|---|---|
| F-83 | **Suggest redactions:** a button next to "Redact" and the key `Shift+X` find e-mail addresses, IBANs and phone numbers in the image shown by text recognition and cover them at once with ordinary Redact areas (F-76); each can be moved and deleted, `Ctrl+Z` removes all together. Rather too much than too little: an IBAN with a wrong checksum counts too. Names and passwords are not looked for. The status bar gives the number and asks to check the image. | 🔧 Linux, macOS and Windows | added 2026-12-23 (1.13.0, Claude Opus 5.6); decisions under "M6: state and deviations" |
| F-84 | **Drag from the strip:** an entry of the strip can be dragged into another program, always as a copy. The edited version goes out if there is one, else the original; unsaved annotations are saved first, and if that fails nothing is dragged. A Steps recording hands over all its images as single files, each in its edited version if there is one. | 🔧 Linux, macOS and Windows | added 2026-12-23 (1.13.0, Claude Opus 5.6); decisions under "M6: state and deviations" |
| F-85 | **Changed monitors:** all capture modes work on all monitors after monitors were plugged in or unplugged, without a manual restart. On Linux the screens Qt knows are compared with the X server's monitors every 5 seconds; if they differ at two checks in a row, screenshot restarts itself, at most once per arrangement, and never during a selection, countdown, Steps or Scroll recording or with the settings or the editor open. With the editor open, a capture shows a hint to close it. The log records plugged, unplugged and changed screens (all platforms) and the reason of every self-restart. | 🔧 Linux; Windows and macOS log only | added 2026-12-25 (1.14.0, Claude Opus 5.6); decisions under "M6: state and deviations" |
| F-86 | **Click mark during the recording:** the Steps control window (F-18) has two icons with tooltips that show and switch the ring around the click and the step number (F-14). A change counts from the next image on, images already taken stay as they are; it is saved at once and also applies to later recordings. The number always equals the number of the image. The two options saved in the settings dialog during a recording apply to it too, and the icons follow. No shortcuts or tray entries for them. | 🔧 Linux, macOS and Windows | added 2026-12-28 (1.15.0, Claude Opus 5.6); decisions under "M6: state and deviations" |
| F-87 | **Installation on macOS with one command:** `install-mac.sh`, run with `curl … \| bash`, installs or updates `/Applications/screenshot.app` (without write access there: `~/Applications/screenshot.app`, added 2026-12-29) from the latest release, without the Gatekeeper block at the first start, without `sudo` and without switching Gatekeeper off. It checks signature, bundle identifier and version before it replaces anything; if a step fails, the installed version stays. A running screenshot is quit normally, never killed. After an update it resets the three macOS permissions. Settings and captures are never touched. A broken download of the script runs nothing. | 🔧 macOS | added 2026-12-28 (1.16.0, Claude Opus 5.6); decisions under "M6: state and deviations" |
| F-88 | **Video of a region:** a tray entry "Video" and a global shortcut (default `Ctrl+Alt+V`, changeable in the settings dialog) record a dragged region as a video, at up to 30 images per second and full resolution, with the mouse pointer. The recording waits until "Start", the shortcut or the tray entry starts it (changed in 1.18.1 at the client's request; before: at once); the shortcut or the tray entry stops it. As for Steps (F-18), a small window outside the region, without the keyboard focus, shows the running time and "Pause"/"Resume", "Stop" and "Cancel" (asks first, then discards the video). Pauses are missing in the video. Without room for the window the shortcut and the tray entry remain. Result: `YYYY-MM-DD_HH-MM-SS_video.mp4` (H.264) in the capture folder; a message names it and the editor shows it (F-90; until 1.18.1 the folder opened). A slow computer lowers the number of images, never the running time. Other captures are blocked meanwhile; Quit completes the video. No editing. | ✅ Linux (1.20.0, approved by the client on 2026-12-29); macOS and Windows open | added 2026-12-29 (1.18.0, Claude Opus 5.6); replaces "Video" under the later ideas; decisions under "M6: state and deviations" |
| F-89 | **Sound for the video:** two icons with tooltips in the window of F-88 switch the microphone and the sound of the system on and off during the recording, both off at the start; both are mixed and stay in step with the images. The standard devices of the system are used. If a device fails or a permission is missing, the video goes on without it and a message says so. | ✅ Linux (1.20.0, approved by the client on 2026-12-29); macOS and Windows open | added 2026-12-29 (1.19.0, Claude Opus 5.6); decisions under "M6: state and deviations" |
| F-90 | **Videos in the editor:** a finished video opens in the editor instead of the folder, and videos are in the strip (F-26), each as its first image with a play sign. A double-click on the image or on the entry in the strip, the button "Play" or `P` plays it in the system's video player. Drag and delete work as for images; drawing, copying and saving are off for a video. | ✅ Linux (1.20.0, approved by the client on 2026-12-29); macOS and Windows open | added 2026-12-29 at the client's request (1.19.0, Claude Opus 5.6) |
| F-91 | **Choice and test of the microphone:** the settings list all connected microphones, "System default" first; the choice counts from the next video on. The button "Test" records 5 seconds with a level bar, says whether the microphone is too loud or almost nothing arrives, plays the recording and deletes it. If the chosen microphone is missing during a video, it stays off, a message says so and the video goes on. No test for the system sound, no change of the level. | 🔧 implemented | added 2026-12-29 at the client's request (1.20.0, Claude Opus 5.6) |

### 3.12 README pictures

| No. | Requirement | Status | Note |
|---|---|---|---|
| D-01 | **Pictures in the README** that show what the program looks like, without real data: the editor with annotations and the strip, an image of a Steps recording, the settings dialog. They come from the real windows filled with a made-up dashboard, rendered by `tools/readme-screenshots.py` (Qt offscreen) into `docs/images/`, so they can be rendered again after a UI change; no path of the machine appears in them. | ✅ approved by the client on 2026-12-22 (`02017c8`) | added 2026-12-21 (Claude Opus 5.5) |

## 4. Not part of version 1

Planned for later, order not decided yet:

- **Scrolling capture, manual mode:** the user scrolls, the program joins (fallback for F-73).
- File name scheme in the settings.
- Export of a Steps recording as instructions (PDF, Word, HTML), with a short text per image;
  proposed first step: one HTML file with the images inside. (Confirmed for the list on 2026-12-23.)
- **Text search over all captures:** find a capture by the text in it, using the built-in
  recognition (F-71). (Added on 2026-12-23.)
- Regions across several screens.

Explicitly not planned: webcam, video editing, highlighter, magnifier, image effects,
templates, cloud upload, free colour choice, fonts, Wayland.

## 5. Technology

| Item | Decision |
|---|---|
| Language | Python 3.12 or newer (until 1.17.0: 3.11; raised by F-88, PyAV needs it) |
| UI | Qt6 via PySide6 (LGPL, allows redistribution) |
| Licence | screenshot itself: GPL-3.0-or-later (since 1.5.0, O-8), because the Linux package bundles jbigkit (GPL-2.0-or-later); all other bundled parts (LGPL, MIT, BSD, Apache-2.0) are compatible with it |
| Click capture for Steps | `pynput` |
| Shortcuts | real reservation per platform: X11 `XGrabKey`, Windows `RegisterHotKey`, macOS see O-3 |
| Packaging | PyInstaller, one folder per platform |
| Source code | Git, private GitHub repository; the client does the uploading |
| Build | GitHub Actions: a version tag (`vX.Y.Z`) builds an AppImage for Linux, a disk image for macOS (until 1.15.0 a zip) and a zip for Windows and stores them as a release |
| Tests | automatic tests for the logic without a display (file names, coordinates, drawing, cropping); capture and shortcuts are checked by hand |

The prototype `prototype.py` is throwaway code and is not developed further. Its proven
solutions are carried over: region selection on a frozen screen image, and the frame as a
separate window outside the region.

## 6. Milestones

| No. | Content | Acceptance |
|---|---|---|
| M1 | Skeleton on Linux: tray, reserved shortcuts, region, fullscreen, automatic saving, log file, settings file | client tests under Cinnamon/X11 |
| M2 | GitHub build for all three platforms with the state of M1 | client starts the zips on Mac and Windows, one of them a company-managed Windows machine; capture and shortcuts work |
| M3 | Window mode and Steps | as M1, then Mac and Windows |
| M4 | Editor with all tools, saving, strip of latest captures | as M3 |
| M5 | Settings dialog, autostart, README, version 1.0.0 | handover to colleagues |
| M6 | Editor: open command, zoom, larger strip, keyboard (F-60 to F-63), version 1.2.0 | as M1 |

M2 deliberately comes before the editor: Mac and Windows carry the largest unchecked risks,
and they should become visible before the largest share of the work is done.

## 7. Implementation

All milestones are implemented with the model **Claude Opus 5.5** (the client's instruction
of 2026-12-18). The session that produced the alignment, the prototype and this specification
(Claude Fable 5.2) commissions Opus 5.5 per milestone, checks the result against this
document and hands over the acceptance test. Implementation commits carry
`Co-Authored-By: Claude Opus 5.5`. Versions 1.8 to 1.10 (F-74 to F-80) are implemented by
**Claude Opus 5.6**, after the client switched the model on 2026-12-22.

| No. | Implemented by | Status | Version | Commit | Client acceptance |
|---|---|---|---|---|---|
| M1 | Claude Opus 5.5 | ✅ approved | 0.1.0 | `90c2485`, `9dba6b3` (F-03 new) | 2026-12-18 |
| M2 | Claude Opus 5.5 | 🔧 implemented | 0.2.0 | `95f5a9a`, `d7d3def` (bundle ID), `6002e8e` (workflow: the variable `ZIP` had the name of `zip`'s options variable, the Linux job did not find its archive) | pending: tests on Windows and macOS |
| M3 | Claude Opus 5.5 | 🔧 implemented | 0.3.0 | `e8607fd` | Linux: 2026-12-18; pending: Windows and macOS |
| M4 | Claude Opus 5.5 | 🔧 implemented | 0.4.0 | `8d56d5e` | Linux: 2026-12-18; pending: Windows and macOS |
| M5 | Claude Opus 5.5 | 🔧 implemented | 1.0.0 | `7e8c478`, `85c5d0f` (F-18, F-29, F-45), `176efbd` (F-18 changed), `a67e871` (Linux delivery as AppImage, 2026-12-19; 168 automatic tests green, AppImage built and start-tested in the manual GitHub run 50409888759), `257245b` (tests independent of the platform after that run failed in the tests on macOS and Windows; cancel message names the folder readably) | Linux and macOS: 2026-12-20; pending: Windows |
| M6 | Claude Opus 5.5 | 🔧 implemented | 1.2.0 | `0be27e4` (F-60 to F-63, 2026-12-19), `a4c072b` (F-64, F-65, 2026-12-19) | Linux: F-60 to F-69 on 2026-12-19 (F-66 to F-69 with 1.3.0, one screen, two strip pages); pending: Windows and macOS |

A milestone starts only when the client has approved the previous one. Deviations of the
implementation from this specification are recorded here per milestone.

Exception, decided by the client on 2026-12-18: M3 starts before M2 is approved, because the
Windows test happens later. M3 is developed and accepted on Linux first. Accepted risk: an
error found later on Windows or macOS may also affect the M3 code and need rework there.

### M1: state and deviations

Checked: 38 automatic tests green (`uv run pytest`), code reviewed by Fable 5.2. Not checked,
because the development environment has no screen: real reservation of the shortcuts, tray
menu, real capture, clipboard, several screens, HiDPI. The client's acceptance test covers
that.

| Requirement | Deviation | Resolved in |
|---|---|---|
| F-40 | The shortcut fires when the key is released, not when it is pressed; holding it down fires repeatedly. Reason: while the key is down, the reservation holds the keyboard, and the region selection would not receive Esc. | stays, unless it bothers |
| F-05 | A plain preview window opens instead of the editor. | M4 |
| F-43 | Tray menu without a "Settings" entry, default icon instead of an own one. | M5 |
| Technology | `PySide6-Essentials` instead of the full PySide6 (about 300 MB smaller, same licence). | stays |
| Technology | The version number is only in `VERSION`; this file has to go into the package in M2. | M2 (done) |
| Log | The log file grows without limit, no rotation. | open, if needed |

### M2: state and deviations

Checked: 60 automatic tests green; the Linux version built with PyInstaller starts without a
screen and reports version 0.2.0 (folder 143 MB, zip about 87 MB); workflow and the shortcut
modules for Windows and macOS reviewed by Fable 5.2. Not checked: everything on Windows and
macOS (shortcuts, selection overlay, capture, releasing unsigned programs). The client's
acceptance test covers that.

Addendum 2026-12-18: the workflow ran on GitHub for the tag `v0.2.0` with all four jobs
green (as reported by the client), and the release with the three zips exists. The first
attempt failed in the Linux job, see `6002e8e`. Still open: the tests on Windows and macOS.

| Requirement | Deviation | Resolved in |
|---|---|---|
| O-3 | macOS shortcuts with real reservation via Carbon `RegisterEventHotKey`, without the Accessibility permission. Only shortcuts that another program has reserved exclusively are detected; system shortcuts are not. Since macOS 15, shortcuts with only Option or only Option+Shift are not allowed. | confirmation in the acceptance test |
| Platform | The Mac version runs only on Apple Silicon from macOS 15 (until 1.4: macOS 14; raised by F-71 on 2026-12-20). Intel Macs would need a second build. | decision after O-1 |
| Platform | The Linux version is built on Ubuntu 22.04 and needs glibc 2.35 or newer. | stays |
| F-40 | On Windows and macOS the shortcut fires on press, on Linux on release. | stays |
| F-41 | On the Mac, letters denote key positions of the US layout (`Y` is the Z key on a German keyboard). | open, if needed |
| Build | In addition to the tag there is a manual run that stores the zips without a release. Before every build the tests and a start test of the built version run. | stays |

### M3: state and deviations

Checked: 89 automatic tests green; the PyInstaller build on Linux and the start test of the
built version ran (as reported by Opus 5.5); `windowlist.py` reviewed by Fable 5.2. Not
checked, because the development environment has no screen: the window list of the real
window manager, the click listener, the recording frame, mixed scaling, and everything on
Windows and macOS. The client's acceptance test covers that.

Addendum 2026-12-18: the client accepted M3 on Linux (Cinnamon/X11, one screen 1920x1080,
scaling 1.0). The log of the run shows all four modes saving, 27 images for a Steps recording
with 26 clicks, and 6 to 10 ms between click and image (F-13, O-6). The grab diagnosis
reported "1 colours in 16 samples" although the images were correct: a false alarm, the line
is only a hint. Still open: the tests on Windows and macOS, and the preview window error below.

| Requirement | Deviation | Resolved in |
|---|---|---|
| F-17 | After stopping, a tray message names the folder and the number of images, and the preview window shows the final image. Step images do not go to the clipboard. | M4 |
| F-02 | A click where no window lies keeps the selection open. A window spanning two screens is cut to the clicked screen. On X11, desktop and panel windows can be picked too. | stays, unless it bothers |
| F-13 | The image is taken when the click signal reaches the main thread; the delay per image is in the log. An application that reacts on press faster than that can already look changed (see O-6). | test in the acceptance test |
| F-15 | Quitting the program during a recording produces no final image. | stays |
| Operation | While a recording runs, the other capture modes are ignored with a log line and a tray message; only the Steps shortcut stops it. | stays |
| Technology | New dependency `pynput` as planned; on macOS it brings `pyobjc`, which the window list uses. On Linux it needs `evdev`, which is compiled during the build. | stays |
| O-2 | On macOS, Steps needs the Accessibility / Input Monitoring permission; a missing permission is logged about 1.5 s after the start. | test on macOS |
| F-05 | Reported by the client on 2026-12-18 (Cinnamon/X11): a right click on the title bar of the preview window makes the window disappear. Cause not known yet. | the preview window is replaced by the editor in M4; M4 was accepted without the error being reported again, the cause was never found |

### M4: state and deviations

Checked: 119 automatic tests green (run by Opus 5.5 and again by Fable 5.2); the PyInstaller
build on Linux and the start test of the built version ran (as reported by Opus 5.5); the
saving, loading and pixelation code in `editor.py` reviewed by Fable 5.2. Not checked,
because the development environment has no screen: every interaction with the editor (drawing,
moving, handles, text input), the clipboard, "Always on top" in the window manager, hiding
before a capture, and everything on Windows and macOS. The client's acceptance test covers
that.

Addendum 2026-12-18: the client accepted M4 on Linux (Cinnamon/X11) and raised no objection
to the deviations below; they stay as described. Still open: the tests on Windows and macOS.

| Requirement | Deviation | Resolved in |
|---|---|---|
| F-22 | Frame, arrow and blur have handles at two opposite corners only. Caption and number change size through the size list, not by dragging. | stays, unless it bothers |
| F-24 | Six fixed colours and three sizes per tool. Sizes are in image pixels and look thinner on scaled screens. | stays, unless it bothers |
| F-21 | Blocks are fixed at 16 px; very large text (above about 40 px) could stay guessable. Blur pixelates the capture only; an annotation below it is covered, not pixelated. | open, if needed |
| F-34, F-26 | A capture that is opened again shows its `…_edited.png`; the annotations are then part of the image, and the editor does not offer the unedited original any more (it stays in the folder). | changed by F-80 (accepted 2026-12-18; still so without a usable `…_edited.json`) |
| F-36 | If the silent save fails, the editor stays on the image and reports the error; a second attempt to leave discards the annotations. Undoing everything back to the start writes no file. "Save as" does not count as saved: `…_edited.png` is still written on leaving. | stays |
| F-06 | The capture starts 200 ms after hiding the editor; after a cancelled capture the editor comes back. On macOS the window animation may need longer. | test on macOS |
| F-17 | The editor opens on the first image of the recording, not on the final one. Paging with `< Prev` / `Next >` or PageUp / PageDown. | stays, unless it bothers |
| F-26 | The strip shows the latest 20 captures. | stays |
| F-27 | Switching "Always on top" makes the window flicker once, because Qt recreates it. | stays |
| F-05 | On Windows the system may keep the editor from taking the focus; it then only flashes in the taskbar. | test on Windows |
| Display | Small images are shown at 100 % at most; there is no zoom. | open, if needed |

### M5: state and deviations

Checked: 139 automatic tests green (run by Opus 5.5 and again by Fable 5.2); the PyInstaller
build on Linux and the start test of the built version ran (as reported by Opus 5.5);
`autostart.py` reviewed by Fable 5.2. Not checked, because the development environment has no
screen: the look of the dialog, the folder chooser, real release and reservation of shortcuts,
the icon in a real tray, a real login with autostart, and everything on Windows and macOS.
Autostart can only be tested with the built zip, not from source. The client's acceptance
test covers that.

Addendum 2026-12-18: F-18, F-29 and F-45 were added to M5 at the client's request and built in
`85c5d0f` and `176efbd`; 167 automatic tests green (run by Opus 5.5 and again by Fable 5.2), the folder
deletion for "Cancel" reviewed by Fable 5.2. They change the accepted Steps flow, so the Steps
test is repeated in the acceptance test of M5.

| Requirement | Deviation | Resolved in |
|---|---|---|
| F-41 | Shortcuts are typed as text (`Ctrl+Alt+R`), not recorded by pressing the keys: a combination screenshot has reserved never reaches a recording field, and on macOS Qt names Cmd "Ctrl". | resolved by F-82 (version 1.12) |
| F-41, F-42 | If one new shortcut cannot be reserved, all previous shortcuts are restored, not only the failing one. Between release and new reservation there is a short gap in which another program could take a combination. | stays |
| F-44 | Autostart is not stored in the settings file; the entry itself (Linux `~/.config/autostart/screenshot.desktop`, Windows `HKCU\…\Run`, macOS LaunchAgent `one.mqc.screenshot`) is the only record. Run from source, the option is disabled. | stays |
| F-44 | Linux AppImage: the entry points at the AppImage file (environment variable `APPIMAGE`), not at the program inside its temporary mount. | stays |
| F-44 | The entry holds the path of the program. After moving the portable folder the dialog shows that the entry points elsewhere; saving repairs it. Disabling the entry in the system's own startup settings is not detected. | stays |
| F-44 | macOS: the LaunchAgent takes effect at the next login and shows a "Background Items Added" notice; autostart is refused while the app runs from macOS's temporary copy (App Translocation). Whether the privacy permissions cover a start by the LaunchAgent is untested. | test on macOS |
| F-51 | A broken settings file is never overwritten: the change applies until Quit, and a message asks to fix or delete the file. Keys the dialog does not know are kept. | stays |
| F-51 | A capture triggered while the settings dialog is open shows the dialog in the image. Since F-82 only possible from the tray menu. | stays, unless it bothers |
| F-14 | A running Steps recording keeps the mark settings it started with. | replaced by F-86 (1.15.0) |
| F-43 | The icon is drawn in code (blue square, white corners, red dot); there is no icon file. | stays, unless it bothers |
| Log | Still no rotation; the README says how to delete the log. | open, if needed |
| F-18 | The first build (`85c5d0f`) could show the control window in the images; changed in `176efbd` to the current F-18. Remaining limit: if the window manager itself moves the window (e.g. Alt+drag on Linux), it can end up over the region and is then in the images; clicks on it still give no image. Dragging may go right up to the frame. | stays, unless it bothers |
| F-18 | Without room on a single screen the window exists but stays hidden; the tray message names the current Steps shortcut. Screens with different scaling are untested for the placement. | stays; test with O-7 |
| F-18 | "Cancel" deletes only the step images (`001.png` …) and then the empty folder. A foreign file in the folder makes the deletion fail with a message; nothing else is lost. A stop by shortcut while the question is open keeps the folder. | stays |
| F-18 | On Windows and macOS a click on a button might take the keyboard focus from the recorded application. | test on Windows and macOS |
| F-45 | The left click starts the selection after the same 0.4 s delay as the menu entries. | stays |

### M6: state and deviations

Checked: 192 automatic tests green (run by Opus 5.5 and again by Fable 5.2); `show_editor`,
`open_latest`, the wheel handling and `fit_strip` reviewed by Fable 5.2. Not checked, because the
development environment has no screen: the real reservation of `Ctrl+Alt+E`, zooming at the
pointer, touchpads, panning with the middle button, `Ctrl`+`+` on German and US keyboards, the
strip while the window is resized, and everything on Windows and macOS. The client's acceptance
test covers Linux.

Acceptance on 2026-12-19 (Linux, one screen, from source): the client reports that everything
fits. The log of the run shows all five shortcuts reserved, the open command, the four strip
sizes and twelve changes of image including a Steps recording. It shows no test of the command
during a selection or recording, of changing the shortcut in the dialog, or of the strip size
after a restart; zoom and keyboard are not logged.

| Requirement | Deviation | Resolved in |
|---|---|---|
| F-60 | "Already open" means visible. A closed or hidden editor opens the latest capture; closing saved silently before (F-36), so annotations then appear as part of the image. | stays |
| F-60 | An ignored command only writes a log line, no tray message. It is also ignored in the about 200 ms in which the editor is hidden before a capture starts. | stays |
| F-60 | Windows: `Ctrl+Alt+E` equals `AltGr+E`, the euro sign on a German keyboard; typing € in other programs would probably open the editor. | open: check on Windows, change the default there if needed |
| F-61 | "Fitted" never enlarges, as before: for an image smaller than the window fitted and 100 % are the same, `Ctrl`+`1` shows no change and no zoom appears in the title. | stays |
| F-61 | One step (key or wheel notch) is a factor of 1.25. Zoom changes are not logged. | stays |
| F-61 | The handles of a selected annotation are sized in image pixels and grow with the zoom. Pinch zoom is not built. | stays, unless it bothers |
| F-62 | The remembered size (`editor.strip`, the thumbnail width) is the wish: a smaller window only reduces the size shown, and it returns when there is room. If no size fits, the smallest stays. Enlarging beyond half the window height is refused silently. | stays |
| F-62 | The minimum window height depends on the strip, so on small screens the fallback only applies down to that height. | stays |
| F-63 | `Home`/`End` move the text cursor while a caption is edited. `Esc` in the strip leaves the tool unchanged; in the image it selects "Select" as before. | stays |
| F-64 | `Left`/`Right` in the image start from the entry shown, not from the mark in the strip. An image that is not in the strip (unsaved capture, no image, a capture from an earlier folder) counts as standing before the first entry: `Right` opens the newest capture, `Left` does nothing. If the silent save fails (F-36), the mark stays on the old entry. | stays |
| F-64 | With a selected annotation the arrows also mean focus and paging; the selection stays (arrows never moved annotations). `Up`, `Shift`/`Alt`+arrow and `Ctrl`+`Up`/`Down` in the image do nothing. `Down` in the strip keeps Qt's behaviour and shows no effect in a single row. | stays |
| F-65 | A click into the help window closes it, a click beside it does not: a real popup would hold keyboard and mouse and probably block the global shortcuts on X11. `Esc` in the editor closes an open help first and leaves the tool unchanged. Switching "Always on top" while the help is open closes it. | stays |
| F-65 | The help lists keys only; mouse operation (`Ctrl`+wheel, middle button) is in the README. For undo, redo, delete, copy and save it shows the first system key only. The global shortcuts appear as stored text, the editor keys in the platform's form (⌘ on macOS). | stays |
| F-66 | Version 1.2.1, `3df0150` (Claude Opus 5.5); 205 automatic tests green (run by Opus 5.5 and again by Fable 5.2), diff of `editor.py` reviewed by Fable 5.2. A click or Enter in the strip keeps the focus in the strip (F-29, F-64): opening an entry restores the focus it found. The editor coming back after a cancelled capture or Steps recording also gets the focus in the image. A Steps image is recognised by the open entry being a folder. Not checked without a screen: visibility of both greens, whether the window manager really hands the focus to the editor after a capture, Windows and macOS. | client's test |
| F-66 | Defect after the client's test of 1.2.1: only the image inside the frame was repainted on a change of image, the 2 px frame kept its old colour until the focus changed. Fixed in `2ceb953` by repainting the view; reproduced and checked offscreen by reading what was really painted (the old test forced a repaint and so missed it). Not checked on the real X11 desktop. | client's test |
| F-67, F-68 | Version 1.3.0, `2ceb953` (Claude Opus 5.5); 208 automatic tests green (run by Opus 5.5 and again by Fable 5.2); `escape()` and a rendering of the toolbar in a light and a dark palette reviewed by Fable 5.2. While a caption is edited the Text tool is active, so `Esc` takes three presses there: end editing, back to "Select", close. Tooltips read "Previous image (PgUp)", "Next image (PgDown)", "Key help (F1)"; "Always on top" has no key. The letters in the icons are drawn from lines, not with a font. Known limit: after a change of the system theme at run time the icons keep their colour until the restart. Not checked: real themes, HiDPI, Windows, macOS, where the focus goes after closing with `Esc`. | client's test |
| F-69 | Version 1.3.0, `3e00b57` (Claude Opus 5.5); 213 automatic tests green (run by Opus 5.5 and again by Fable 5.2); `page_strip()` and a rendering of a middle page reviewed by Fable 5.2. Decisions: `Left`/`Right` in the image start from the image shown even if the strip shows another page, and the strip then jumps to the page of the opened image; opening any image shows its page; an image outside the folder leads to page one. "Open editor" with the window already open keeps the image (F-60) and only returns the strip to page one. After paging the mark does not follow the image shown, even if it lies on that page. Addition `e638ac9` (214 tests green, diff reviewed by Fable 5.2): the space bar is bound to the same action as Enter; an event filter on the strip takes only `Right` on "Older captures" and `Left` on "Newer captures" (without modifier), every other arrow key just moves the mark; key repeat stays on, so held Enter/space on a triangle pages on quickly. A changed capture folder starts at page one. The folder is read once per refresh or page change; `Left`/`Right` use that list, so it can be as stale as the thumbnails already were. Page changes are logged ("editor: strip page N of M"). Not checked: real screen, HiDPI, dark themes, Windows, macOS. | client's test |
| F-70 | Version 1.4.0, `9757ee9` (Claude Opus 5.5); 221 automatic tests green (run by Opus 5.5 and again by Fable 5.2; three of them need Tesseract and are skipped without it); the recognition code reviewed by Fable 5.2. The enlargement to twice the size stays: measured on rendered text of 8 to 11 pt in three fonts it was never worse and clearly better at 8 pt (hit rate 0.78 to 0.94 without, 0.98 with). Decisions: the tooltip without Tesseract reads "Tesseract is not installed (Ctrl+T)"; on macOS Tesseract is also looked for in `/opt/homebrew/bin` and `/usr/local/bin`, because a program started from the Finder does not have them on its search path; a missing language is named in the result message ("Copied 72 characters (German is not installed for Tesseract)"); closing the window lets a running recognition finish, only Quit aborts it and deletes the temporary image; the check at the start waits at most 10 s, and after installing Tesseract the program must be restarted. Because the capture is read without annotations, text under a blur is recognised and copied too. Not checked: real screen, real screenshots with coloured backgrounds or dark themes, Windows (a console window flashing up), macOS, `Ctrl+T` while a caption is edited. | client's test; blur decided 2026-12-21: stays as it is, text under a blur is recognised too; changed on 2026-12-22 by F-76: it is left out |
| F-71 | Version 1.5.0, `fa58a76` (Claude Opus 5.5); 222 automatic tests green on Linux, none skipped any more; the built Linux package (`dist/screenshot`) recognised the test image exactly ("Größe der Straße" / "Hello world"), its log names "Tesseract 5.5.4 (bundled), deu+eng" and the language folder inside the package. The language files are byte-identical to those of Debian 13 (`tesseract-ocr-deu`/`-eng`). Decisions: the second process writes the text to a file `<image>.txt` instead of standard output, because the Windows program has no console; the image is read by Qt in the second process and handed to Tesseract as pixels, so paths with umlauts work on Windows; the licence file `THIRD-PARTY-NOTICES.txt` sits next to the program files (`_internal`); the build's smoke test runs on all three platforms and also inside the AppImage. Found: the Linux package of `tesserocr` contains `libjbig` (jbigkit, GPL-2.0-or-later), which `libtiff` needs, see O-8. CI trial run 50629750462 (`a82d5a9`) green on all three platforms: tests and the smoke test of each built package, which recognises German and English text. On the way the Windows tests drew boxes instead of letters (Qt's offscreen platform found no fonts); the tests now point it to the Windows fonts, the program itself was not affected; the test that calls the recognition directly stays. Not checked: the size of the packages after compression, real screen, the full licence texts of libjpeg-turbo, libpng, libtiff, libwebp and jbigkit (only named with a link). | O-8 decided (GPL-3.0-or-later); client's test |
| F-72 | Version 1.6.0 (Claude Opus 5.5); 228 automatic tests green on Linux, with a stand-in for the trash (the real one was not touched). Decisions: the keys are taken in an event filter on the strip, which claims them before the toolbar's Delete; the capture goes first, then its `_edited.png`; if the second fails, the message names it and the capture stays deleted. If the deleted entry was shown, the editor first shows no image and then opens the next one, so no `_edited.png` is written next to a deleted capture. A triangle marked: nothing happens. Commit `52476fd`; CI trial run 50635319484 green on Linux, macOS and Windows (tests and the smoke test of each built package). Not checked: the real system trash on Linux, macOS and Windows, a drive without a trash, real screen. | approved for Linux on 2026-12-20 by the client; macOS and Windows open |
| F-73 | Version 1.7.0 (Claude Opus 5.5); 242 automatic tests green on Linux, 14 of them for Scrolling: joining synthetic images (overlap without a seam, uneven steps, no overlap, fixed bars, the height limit, HiDPI) and the flow with a faked mouse wheel, pointer and `Esc` listener. No numpy: rows are compared by their bytes. Decisions: the wheel step is not the same unit on X11, macOS and Windows, so the first step tries 1, 4 and 16 units until the content moves and sizes the following steps from that; images are joined only where the rows match exactly, at least a quarter of the rectangle; bars that stay in place across the full width at the top or bottom appear once; elements that stay in place but are narrower (sticky side bar, chat button) end the capture with the no-overlap message, documented under Known limits; `Ctrl+Alt+L` again also stops; "Open editor" is ignored during the capture; the hint is left out if there is no room for it next to the rectangle. Not checked: real scrolling on X11, macOS and Windows (browser, PDF viewer, smooth scrolling, fractional scaling), the real `Esc` listener, the macOS Accessibility check. Also in 1.7.0: on macOS the Steps warning "cannot see your clicks" came although clicks were recorded (reported by the client on 2026-12-21, the first image had its marker); the check used pynput's Accessibility flag, which a listen-only click listener does not need. It now asks for Input Monitoring (`CGPreflightListenEventAccess`) and stays silent once a click has made an image; 245 tests green. Not checked on the Mac. CI trial run 50746422974 (`d26e0a7`) green on Linux, macOS and Windows (tests and the smoke test of each built package). | approved for Linux on 2026-12-21 by the client; macOS (Scrolling and the Steps warning) and Windows open. Then with 1.7.0 on a second screen (X11, DVI-I-2-2) every capture stopped after the first wheel step as "mouse moved", without the mouse being touched: Qt reported the pointer at another spot than it had been set to. Version 1.7.1 (Claude Opus 5.5): a later move is compared with the spot Qt reports after setting it; the log names both spots and, on a stop, where the pointer went; 246 tests green, one of them for this case. Not checked: the real second screen; to be tested again on Linux. The client's test with that build showed the real cause: Qt reported the pointer correctly, but it really moved 30 to 70 pixels in the first half second, the hand settling after the drag; the threshold is now 100 pixels instead of 20. The same test twice ended with "two images did not overlap" (no fixed rows); cause open: the log now names the closest offset and how many rows matched there, and keeps the two images next to the log as `scroll-no-overlap-1.png`/`-2.png`; 247 tests green. The client's two images (a terminal, 1913x1001) showed the cause: the content moved exactly 128 rows, only narrow strips at the sides changed (a border column, line marks at x 13–16, the scrollbar thumb at x 1892–1901). Rows are now compared without up to 32 pixels at each side; those two images join at 128; 248 tests green, one of them with a moving thumb and mark. The retest in a browser (GitHub page, 2309x1317) still stopped: the browser shades the top 20 rows once the page is scrolled and the file row under the pointer is highlighted. When no offset matches exactly, rows that occur once in the previous image now vote for an offset, taken with at least half of them (those two images: 114, 599 of 670); 249 tests green, one of them with a shadow and a hover band. Retest: the browser worked (16,013 pixels, every step joined by the vote); the terminal on the laptop screen (eDP) stopped twice 0.35 s after the start as "mouse moved" (330 and 100 pixels, probably a finger lifted from the touchpad). Agreed with the client: in the first second a move puts the pointer back into the middle and is logged instead of stopping; 250 tests green, one of them with a 330-pixel jump. Then agreed with the client (/grill-me): mouse movement no longer stops at all; any mouse button stops instead (pynput click listener, a release alone does not), the pointer is put back into the middle before each wheel step, the hint reads "Scrolling… Esc or click stops", the README recommends `Esc` because the click reaches the application; the grace second and the 100-pixel threshold are gone. Tests for moves (9, 330 and 400 pixels: every wheel step at the middle) and the click stop; 249 tests green (the settling and jump tests became one). 1.7.1 (`537a39e`) approved for Linux on 2026-12-21 by the client (terminal, browser, stop by click); macOS (Scrolling and the Steps warning) and Windows open. |
| F-64, F-65 | Built in `a4c072b` (Claude Opus 5.5); 203 automatic tests green (run by Opus 5.5 and again by Fable 5.2), key handling reviewed by Fable 5.2. Not checked without a screen: whether the blue frame is clearly visible, whether the help stays in front of the editor and where it appears, and everything on Windows and macOS. | approved for Linux on 2026-12-19 ("Alles passt" to the nine test points). The run log of 10:46 shows paging through the captures in both directions, across both Steps entries, and within a Steps capture from 001 to 006 and back; focus frame, `Up`/`Down`, zoom, caption editing and the help are not logged, and no `_edited` file was written in that run (paging with an unsaved annotation is covered by the client's statement only). Open: a Qt warning after quitting, "QPixmap: Must construct a QGuiApplication before a QPixmap", cause not examined. |
| F-74 | Version 1.8.0, `c35a13e` (Claude Opus 5.6). Uses the recognition process of "Copy text" (F-70, F-71), also on the image enlarged to twice its size. Found on the way and fixed in `7e180a7`: recognised text could have reached the log if the recognition process died after writing its result. Not checked: real desktop, Windows, macOS. | client's test |
| F-75 | Version 1.8.0, `3591f2d`, order changed in `7f5a427` (Claude Opus 5.6): the client found the countdown before the selection the wrong way round. With the selection first, an open menu can no longer block it, so the detection of a blocked mouse and the fallback to the whole screen are gone. The setting is called `delay`. Decisions: the countdown follows the pointer to its screen every second; the red frame is the one of Steps and Scrolling; both are hidden 200 ms before the grab; "Open editor" is ignored during the countdown; if the screen is unplugged meanwhile, only a message appears. 263 automatic tests green on Linux after the change. Not checked: a real open menu on X11 (also whether the cancel shortcut arrives while it is open), focus and click-through of the countdown on a real desktop, Windows, macOS. | client's test, with an open menu |
| F-76 | Version 1.8.0, `785b63f` (Claude Opus 5.6). Frames, arrows, texts and numbers are drawn above a redacted area. Not checked: real desktop, Windows, macOS. | client's test |
| F-77 | Version 1.8.0, `7e180a7` (Claude Opus 5.6). The area is stored as `last_region` with the screen's name. Not checked: real desktop, a screen really unplugged, Windows, macOS. | client's test |
| F-78 | Version 1.8.0, `37c1b34` (Claude Opus 5.6). Of several copied files the first one is opened; transparent areas turn white. Not checked: pasting from real programs and file managers, Windows, macOS. | client's test |
| F-74 to F-78 | 264 automatic tests green on Linux with all five; README pictures rendered again (new toolbar icons, new fields of the settings dialog). No CI run yet. Accepted by the client on Linux on 2026-12-22 ("passt", without a report on single points), on Windows on 2026-12-23 (with F-80 and F-81, likewise). | macOS |
| F-79 | Version 1.9.0 (Claude Opus 5.6). Only the "Later" button counts as an answer (stored as `permissions_asked`), not closing the window: macOS offers to restart the program after Screen Recording was allowed, and the window must then come back for the other two. The window stays on top, because a tray program has no Dock icon to find it again. It replaces the former warning about Screen Recording. Not checked: the real prompts and pages of System Settings on macOS. | client's test on macOS |
| F-80 | Version 1.10.0 (Claude Opus 5.6). A file of its own instead of data inside the PNG: a PNG passed on carries nothing hidden. The JSON holds coordinates, styles and the typed texts, no image content. The checksum also covers a PNG edited with an older version. An image opened with merged annotations gets no JSON on saving, because the new annotations alone would be drawn on the original without the older ones. No own release 1.9.0: F-79 and F-80 are tested together on macOS with 1.10.0. Accepted by the client on Windows on 2026-12-23. Not checked: Linux on a real screen, macOS. | client's test on Linux and macOS |
| F-81 | Version 1.11.0 (Claude Opus 5.6). Reported by the client: the trash button and `Delete` did nothing in the image. The button always acts on the image shown, also while another entry is marked in the strip. A held key deletes only once; while a caption is edited or a shape is drawn, the image is never deleted. An unsaved capture has no file: only a status bar message. Known risk: a second `Delete` after deleting an annotation takes the image; it can be restored from the trash. Trash button accepted by the client on macOS on 2026-12-23 (after release 1.11.1); the key `Delete` was not mentioned. Accepted on Windows on 2026-12-23. Not checked: Linux on a real screen. | client's test on Linux |
| F-10, F-73 | Fix in version 1.11.1 (Claude Opus 5.6). Reported by the client on 2026-12-23: on a Mac with several screens Steps always showed the same screen. Cause (Qt source): on macOS `grabWindow` takes a rectangle as global, not relative to the screen. Steps and Scroll now grab the whole screen there and cut the region out, which can take a little longer per image; the log shows the time. Linux and Windows are unchanged. Steps accepted by the client on macOS on 2026-12-23 (`979e1d7`). Not checked: Scroll on a real Mac. | client's test of Scroll on macOS with several screens |
| F-73 | Fix in version 1.16.1 (Claude Opus 5.6). Reported by the client on 2026-12-29: on the Mac Scrolling ended the whole program without a message. Very probable cause (pynput's source and the same crash in other projects, no crash report seen): pynput's keyboard listener, used only here for `Esc`, asks for the keyboard layout in its own thread, which recent macOS answers by ending the program. The listener now compares the key code only and never asks for the layout. Linux and Windows are unchanged. Not checked: Scrolling on a real Mac. | client's test of Scroll on macOS, stopping with `Esc` too |
| F-45 | Version 1.17.0 (Claude Opus 5.6). On macOS the menu is no longer attached to the icon, because macOS then opens it on every click; screenshot opens it itself at the pointer. It is therefore drawn by Qt and can look a little different from the menus of the system. Not checked: a real Mac (look and place of the menu, closing it with a click elsewhere). | client's test on macOS |
| F-88 | Version 1.18.0 (Claude Opus 5.6). Encoder: PyAV 19.1.0 with FFmpeg and x264, chosen by the client on 2026-12-29 after a trial run: Qt's own multimedia package has no H.264 without a suitable graphics card. So the format is the same everywhere, and the agreed fallback to another format is not needed. Measured in the development environment (12 cores, no screen, constantly scrolling text), encoding only: 85 images per second at 1920x1080, 47 at 2560x1440; at 3840x2160 46 with the fastest setting, which is used above 2560x1440. Decisions: no B-frames, because they delayed the start of the video; Python's garbage collection is kept out of the encoder thread, because it deleted Qt windows there and hung the program (found by the tests); the recording pauses during the question of "Cancel"; the pointer is always drawn as an arrow; after a crash the file is playable up to about the last two seconds. Version 1.18.1: the recording waits for "Start"; "Stop" and "Cancel" before that end without a question and without a file. The client's log of 2026-12-29 (Linux, 1.18.0) shows 29.8 images per second at 2312x1264 and the folder opening. Accepted by the client on Linux on 2026-12-29, see F-89. Not checked: macOS (it grabs the whole screen for each image) and Windows, and the packages for both. | client's test on macOS and Windows |
| F-89 | Package `capture-system-or-process-audio` 1.4.2 examined on 2026-12-29 by reading only (Claude Opus 5.6): nothing malicious found, licence fits (MIT or Apache-2.0); but five weeks old, one developer, no proof on real hardware. Usable with conditions: pinned by hash, behind a small module of its own, tested on all three systems (long recording, unplugged device, denied permission). Version 1.19.0 (Claude Opus 5.6): installation approved by the client on 2026-12-29, pinned in `uv.lock`, used only by `screenshot/sound.py`. Decisions: every video has an AAC track, silent while nothing is switched on, because a track cannot be added later; a device is open only while its switch is on; on a change the new stream opens before the old one closes; a lost device is reopened once (the new standard device), then switched off with a message; the place of the sound follows the clock of the recording, corrected from 50 ms on. Not checked: any real sound device, because the development environment has no sound server; macOS and Windows; a refused system sound permission on macOS may show itself as silence only. Version 1.19.1 (Claude Opus 5.6): the client heard only noise on Linux with a 16 bit microphone. Cause: the package asks PipeWire for 24 bit in 32 (`0x107`) where it means 16 bit (`0x103`) and never checks the answer; its values for 24 and 32 bit are wrong too, only 32 bit float is right. On Linux both sources therefore use the package's PulseAudio way, which PipeWire desktops serve too. Measured by the client on 2026-12-29 (Linux, built-in microphone): the same as the system's own recorder, for the microphone and a test tone of the system sound; the microphone was overdriven in both, because the system amplified it by 60 dB (led to F-91). Accepted by the client on Linux on 2026-12-29 with 1.20.0, `24da9f3` ("passt", without a report on single points; F-88 to F-90): the log shows a video of 18.4 s from source at 29.6 images per second with the built-in microphone and the system sound, opened in the editor and played. Not checked: the client's USB microphone, which had shown the noise; a long recording, an unplugged device, a refused permission; the AppImage. | client's test on macOS and Windows |
| F-90 | Version 1.19.0 (Claude Opus 5.6). Assumption: "start" means the video player of the system, not playback inside the editor. Accepted by the client on Linux on 2026-12-29, see F-89. Not checked: a real player opening from the AppImage, macOS and Windows. | client's test on macOS and Windows |
| F-91 | Version 1.20.0 (Claude Opus 5.6). Decisions: the test uses the microphone shown, also before Save; it plays with what the system brings (Linux `paplay`, `pw-play` or `aplay`, macOS `afplay`, Windows `winsound`), otherwise the recording opens in the system's player; the level is judged without the first second, because the client's microphone began at the limit; too loud means more than 0.1 % of the values at the limit, almost nothing means below -50 dB. A video start ends a running test. Not checked: real devices and real playback on any system. | client's test on Linux, macOS and Windows |
| F-82 | Version 1.12.0 (Claude Opus 5.6). Behaviour taken from the client's module `hotkey_recorder.py` (Clipboard), written anew for PySide6 and the native shortcuts, without `pynput`; the cases of its self-test are automatic tests here. The key code matters for signs and for Y/Z on a German Mac keyboard; on Linux the name of a letter stays decisive. Refused in addition: number pad, `AltGr` on Linux, space and special keys (`Home`, `Return`, …). Swapping two shortcuts needs a third one in between. After a failed Save the dialog stays open and the shortcuts stay paused until it closes. The dialog grows with its texts; before, the autostart text could be cut off. Known: on Windows `AltGr` counts as Ctrl+Alt, so the default `Ctrl+Alt+E` also fires on `€` on a German keyboard (README). Not checked: real key presses on all platforms, the key codes Qt delivers on macOS and Windows, the Print key on Windows. Fixes in version 1.12.1 (Claude Opus 5.6), found in a code review, not on a real device: on Linux a sign typed with Shift (`Ctrl+Shift+(`) is reserved on the key that was pressed; on Windows Print keeps modifiers released up to 0.5 s before it; the warning about a taken shortcut is not repeated on every Cancel; the message after a failed Save says that the shortcuts stay paused; a hint disappears when the field is left. Fixes in version 1.12.2 (Claude Opus 5.6), from a second code review, not on a real device: an unchanged shortcut that another program holds no longer stops Save; on Linux with two keyboard layouts the active one decides which key is reserved; the message after a refused shortcut no longer says that the previous ones are in use while they are paused, and Cancel does not repeat its conflicts; an outdated hint disappears when another shortcut changes. Known: after a refused shortcut the other values are saved all the same (README); on Windows a modifier released on purpose less than 0.5 s before Print still counts, and `AltGr+Print` may lose Alt if AltGr is released first (both wait for a test on a real keyboard). | client's test on Linux, macOS and Windows |
| F-83 | Version 1.13.0 (Claude Opus 5.6). Measured on Linux with 252 made-up values (three fonts, 11, 13 and 16 px, light and dark): 2 missed, both e-mail addresses whose @ was read as a letter; no false hit on 14 harmless texts (dates, amounts, IP addresses) in each of the 18 combinations. What lies under a blur is searched too, because a blur can sometimes be read. The new areas are not selected, so that `Delete` does not remove them all. If another image is opened during the recognition, nothing is redacted. Known: a value wrapped onto the next line is found only in part or not at all; only the crop is searched. Not checked: real screenshots, macOS and Windows. | client's test on Linux, macOS and Windows |
| F-84 | Version 1.13.0 (Claude Opus 5.6). Copy is the only action offered, so a program cannot move the capture out of the folder. Not checked: dropping into real programs (Outlook, Teams, Finder, Explorer, a Linux file manager). | client's test on Linux, macOS and Windows |
| F-85 | Version 1.14.0 (Claude Opus 5.6). Reported by the client: no region could be drawn on the third monitor after screenshot had run for a while and the laptop had been undocked; a manual restart helped. The client's log shows that the running process never captured the third monitor, while the new process knew it at once. Probable cause, not proven: Qt misses an output that is not fully set up when the X server announces it. Therefore a restart instead of a repair inside Qt. It happens without a message; if it does not help or is impossible (AppImage with `--appimage-extract-and-run`), the program keeps running and asks once for a manual restart. Mirrored monitors count once. A failing question to the X server is only logged. Known: as after Quit, an image in the clipboard may get lost, depending on the desktop. Not checked: real monitors, a real self-restart of the AppImage. | client's test on Linux with docking and undocking |
| F-86 | Version 1.15.0 (Claude Opus 5.6). If the settings dialog is open meanwhile, its Save wins. If saving fails, the switch applies until screenshot quits, with a tray message. Tooltips are shown although the window is never the active one, and close at once when the pointer leaves it, so that they do not get into an image. Without room for the control window (F-18) only the settings dialog remains. Not checked: a real screen, tooltips on real desktops, macOS and Windows. | client's test on Linux, macOS and Windows |
| F-87 | Version 1.16.0 (Claude Opus 5.6). Built after the client's description and a summary of the client's script for Clipboard, not its text. Decided by the client: the release has a disk image instead of the zip; screenshot is quit with `osascript` instead of `pkill`, because a kill loses unsaved annotations (a running Steps recording still loses its final image). Works from release 1.16.0 on. The signature check only proves that the app is intact, not who made it: that rests on GitHub and HTTPS. 2026-12-29: the client's account may not write to `/Applications`, so the script uses `~/Applications` then; an app already installed is updated where it is, and beside a copy in `/Applications` that the account may not change nothing is installed. No other folder is looked at. Tested on Linux with stand-ins for the macOS commands; the release build runs it on a Mac with the real tools, except `curl`, `open` and quitting a running app. Not checked: a real Mac with the published release, the first start without a block, the permissions after an update, App Management. | client's test on macOS: first installation and update |

## 8. Open points and risks

| No. | Point | Clarification |
|---|---|---|
| O-1 | The macOS versions of the client and the colleagues are unknown. For macOS 26 there is a report of captures without window content. | 2026-12-21: the client uses macOS 26; the captures there are to be watched for missing window content |
| O-2 | macOS asks again every month for the Screen Recording permission; Steps also needs the Accessibility permission; permissions can lapse with a new build. | accepted; M2 shows the extent. 2026-12-21: confirmed with 1.6.0 (the switch stays on, but belongs to the old build); `tools/macos-reset-permissions.sh` resets the three permissions and starts the app again; run by the client on the Mac on 2026-12-21, the permissions work again |
| O-3 | Reserving shortcuts on macOS from Python is unchecked. Fallback: listening with `pynput`, then without conflict detection on the Mac. | M2 |
| O-4 | Company-managed machines can block unsigned programs. | M2 on such a device; if blocked, a decision about certificates |
| O-5 | Mac and Windows cannot be tested from the development machine; only the client finds errors there. | log file with full error messages (F-52) |
| O-6 | F-13 with very large regions: the delay between click and image grows with the area (measured up to 19 ms at 1411×876). | test in M3 on the largest available screen; if needed, a continuously refreshed image of the region |
| O-7 | Scaled screens and several monitors with different scaling are untested. | test in M1, if such a setup exists; 2026-12-21: works for the client ("passt") |
| O-8 | F-71: the Linux package of `tesserocr` brings `libjbig` (jbigkit) under GPL-2.0-or-later. Passing the AppImage on then means the GPL duties (licence text, source offer, a GPL-compatible licence for the whole program). Unknown whether the macOS and Windows packages contain it too. Options: accept the GPL; use the system Tesseract on Linux only; build Tesseract without jbig. | decided 2026-12-20 by the client: GPL accepted, screenshot is licensed GPL-3.0-or-later (`LICENSE`); the GPL-2 text (`LICENSE-GPL-2.0.txt`) and a written offer for the jbigkit source (in `THIRD-PARTY-NOTICES.txt`) go into every package |
