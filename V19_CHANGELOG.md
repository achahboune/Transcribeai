# TranscribeAI V19

## Mobile zoom and layout correction
- Set all form controls, including the authentication modal fields, to a minimum 16px font size after component-specific CSS.
- Removed automatic email-field focus on touch devices when opening the login/signup modal, preventing the browser from opening the keyboard and zooming the page automatically.
- Tightened mobile widths for the shell, URL field row, platform buttons, language selector and authentication modal.
- Kept desktop autofocus behavior unchanged.

## Release boundary
- Based on the supplied TranscribeAI V18 archive.
- No GitHub push, Oracle deployment, production secret change or live-site modification was performed.
- Real-device Android/Brave validation is still required after deployment.
