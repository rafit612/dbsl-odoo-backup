# Communication UI refresh

The shared theme uses cool neutral surfaces, softer 20px cards, red Kormi actions, and short fade/slide navigation. Existing brand identity and business flows remain in place.

- Calls: navy stage, labelled controls, selected states, participant shortcut, responsive meeting grids, speaking feedback, and scrollable participant sheets.
- Android incoming calls: matching navy background and a clear Answer action. iOS uses the system CallKit interface.
- App lock: clearer privacy message, animated biometric emblem, and existing authentication/retry handling.
- Messaging: distinct incoming/outgoing surfaces, readable author names, roomier conversation cards, and a floating composer.
- Meetings: introduction, meeting cards with status and separate join actions, and scheduling guidance.
- Motion: reduced-motion support for route transitions and call animations; native platform route defaults are preserved on Apple platforms.

Validation includes narrow phone and landscape call layouts, large text, light/dark collaboration components, existing UI tests, chat model tests, static analysis, and an Android debug build. Real incoming lock-screen calls, biometric hardware, and multi-device media require device acceptance testing.

Device review: place/answer/decline a voice and video call with the phone locked; toggle mic, camera and audio route; join a group; open participants and chat; share a screen; rotate; background/resume; reconnect after losing network; send messages and attachments; schedule and join a meeting. Confirm controls remain usable with increased system text size.
