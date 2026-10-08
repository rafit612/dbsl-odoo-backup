import { registry } from "@web/core/registry";

const LONG = 25000;

function dial(number) {
    return [
        { trigger: ".o_dotbd_softphone_tabs button[title='Keypad']", run: "click" },
        { trigger: ".o_dotbd_keypad_input", run: `edit ${number}` },
        { trigger: ".o_dotbd_keypad_call", run: "click" },
        // Real SIP + WebRTC: the timer only starts once Asterisk answered and
        // the DTLS-SRTP media is up.
        { trigger: ".o_dotbd_call_status:contains(00:0)", timeout: LONG },
    ];
}

const closeSummary = [
    { trigger: ".o_dotbd_call_status:contains(Call ended), .o_dotbd_call_status:contains(Call cancelled)", timeout: LONG },
    { trigger: ".o_dotbd_call_view button:contains(Close)", run: "click" },
    { trigger: ".o_dotbd_softphone_tabs" },
];

/** Every softphone feature against a real Asterisk (see test_live_pbx.py). */
registry.category("web_tour.tours").add("dotbd_voip_live_pbx", {
    steps: () => [
        {
            // Headless Chrome has no microphone: feed a 440 Hz tone instead.
            trigger: "body",
            run: () => {
                localStorage.setItem("dotbd_voip.debug", "1");
                const context = new AudioContext();
                navigator.mediaDevices.getUserMedia = async () => {
                    const oscillator = context.createOscillator();
                    const destination = context.createMediaStreamDestination();
                    oscillator.connect(destination);
                    oscillator.start();
                    return destination.stream;
                };
            },
        },
        { trigger: ".o_dotbd_voip_systray button", run: "click" },
        { trigger: ".o_dotbd_softphone .badge:contains(Online)", timeout: LONG },

        // 1. Call, record, hold/resume, keypad tones, hang up.
        ...dial("600"),
        { trigger: ".o_dotbd_record_btn", run: "click" },
        { trigger: ".o_dotbd_call_view .text-danger:contains(Recording)" },
        { trigger: ".o_dotbd_call_view button[title='Hold']", run: "click" },
        { trigger: ".o_dotbd_call_view button[title='Resume']", timeout: LONG, run: "click" },
        { trigger: ".o_dotbd_call_view button[title='Hold']", timeout: LONG },
        { trigger: ".o_dotbd_call_view button[title='Keypad']", run: "click" },
        { trigger: ".o_dotbd_call_view .o_dotbd_key:contains(5)", run: "click" },
        // Not "#": Asterisk's Echo() test ends the call on "#" (which also
        // proved the tones really reach the PBX).
        { trigger: ".o_dotbd_call_view .o_dotbd_key:contains(*)", run: "click" },
        // Let the call last a moment so its duration is not rounded to zero.
        { trigger: ".o_dotbd_call_status:contains(00:02)", timeout: LONG },
        { trigger: ".o_dotbd_call_view button[title='Hang up']", run: "click" },
        ...closeSummary,

        // 2. Conference: 600 + 601.
        ...dial("600"),
        { trigger: ".o_dotbd_add_call_btn", run: "click" },
        { trigger: ".o_dotbd_transfer .o_dotbd_keypad_input", run: "edit 601" },
        { trigger: ".o_dotbd_add_call_go:enabled", run: "click" },
        { trigger: ".o_dotbd_consult_status:contains(Talking to 601)", timeout: LONG },
        { trigger: ".o_dotbd_merge:enabled", run: "click" },
        { trigger: ".o_dotbd_conference:contains(Conference with)" },
        { trigger: ".o_dotbd_call_view button[title='Hang up']", run: "click" },
        ...closeSummary,

        // 3. Ask-first transfer to 601, completed.
        ...dial("600"),
        { trigger: ".o_dotbd_call_view button[title='Transfer']", run: "click" },
        { trigger: ".o_dotbd_transfer .o_dotbd_keypad_input", run: "edit 601" },
        { trigger: ".o_dotbd_transfer_ask:enabled", run: "click" },
        { trigger: ".o_dotbd_consult_status:contains(Talking to 601)", timeout: LONG },
        { trigger: ".o_dotbd_consult_complete:enabled", run: "click" },
        { trigger: ".o_notification:contains(Call transferred to 601)" },
        ...closeSummary,

        // 4. Direct transfer to 601.
        ...dial("600"),
        { trigger: ".o_dotbd_call_view button[title='Transfer']", run: "click" },
        { trigger: ".o_dotbd_transfer .o_dotbd_keypad_input", run: "edit 601" },
        { trigger: ".o_dotbd_transfer_direct:enabled", run: "click" },
        { trigger: ".o_notification:contains(Call transferred to 601)" },
        ...closeSummary,

        // 5. Join the support queue (*45).
        { trigger: ".o_dotbd_queue_toggle", run: "click" },
        { trigger: ".o_notification:contains(You joined the call queue)" },

        // 6. Incoming call: 700 hangs up and Asterisk calls back.
        { trigger: ".o_dotbd_softphone_tabs button[title='Keypad']", run: "click" },
        { trigger: ".o_dotbd_keypad_input", run: "edit 700" },
        { trigger: ".o_dotbd_keypad_call", run: "click" },
        ...closeSummary,
        { trigger: ".o_dotbd_call_status:contains(Incoming call)", timeout: LONG },
        { trigger: ".o_dotbd_call_view button[title='Answer']", run: "click" },
        { trigger: ".o_dotbd_call_status:contains(00:0)", timeout: LONG },
        { trigger: ".o_dotbd_call_view button[title='Hang up']", run: "click" },
        { trigger: ".o_dotbd_call_status:contains(Call ended)", timeout: LONG },
    ],
});
