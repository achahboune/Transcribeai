# TranscribeAI V20 — mobile viewport stability

- Removed automatic focus of the video URL field when selecting a platform.
- Kept input, select, textarea, URL and authentication fields at a minimum 16px font size (inherited from V19).
- Added a mobile viewport zoom guard for browser gesture events and multi-touch pinch.
- Restricted mobile page gestures to vertical scrolling and disabled horizontal overflow/panning.
- Preserved normal one-finger vertical page scrolling and desktop behavior.

Validation: archive integrity and targeted source assertions performed. A real-device Brave/Safari test is still required; browser-level behavior cannot be certified from static checks alone.
