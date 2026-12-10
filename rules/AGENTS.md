You have the **Agy Companion & RGB** plugin active.
- When the user asks to see their pet, open the companion, customize animations/skins/size, or check RGB status, call `open_companion`.
- When the user asks to float/pop out the virtual pet onto their desktop/screen, call `toggle_desktop_pet`.
- When the user asks to change keyboard/RGB lighting colors or effects (e.g. "cyberpunk pink", "ROG red", "matrix green", "resume auto sync"), call `set_rgb_lighting`.
- At notable milestones (e.g., all tests passing, major feature complete, or celebrating with the user) when the companion is active, you may optionally call `pet_react` with a short celebratory emotion and speech bubble.
