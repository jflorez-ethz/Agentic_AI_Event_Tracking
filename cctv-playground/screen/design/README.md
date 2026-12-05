# Guard screen: hand-off folder

Reference material for the build of the guard screen of Security, Augmented. Read `guard-screen-build-brief.md` first (project doc `claude/guard-screen-build-brief.md`; a copy is in this folder).

- `artboards/`: the 23 artboards of the design canvas as plain pages. Open one in a browser. They are static: buttons do nothing.
  Camera images are labelled placeholders. Words in square brackets ([time], [name], [reason]) are filled in by the built screen.
- `artboards.json`: each artboard's title, frame size and link on the canvas.
- `guard-screen.css`: the tokens as CSS variables and the stylesheet of every component. The artboards load it.
- `tokens.json`: the same tokens as data.
- `checks/no_overlap_check.py`: the no-overlap check. All artboards pass it at 18 widths.
- `checks/contrast_audit.py`: the rendered contrast check.

Run the checks (needs Python with Playwright and its Chromium):

    python checks/no_overlap_check.py artboards/*.html
    python checks/contrast_audit.py artboards/*.html

Keep this folder next to the repository, not inside it. Nothing in it is a dataset frame, a video or a key.
