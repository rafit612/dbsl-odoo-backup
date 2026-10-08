import { Component, proxy, signal, t, useProps } from "@odoo/owl";

import { _t } from "@web/core/l10n/translation";

import { detectCountry, withCountryCode } from "../core/countries";

const KEYS = [
    ["1", ""], ["2", "ABC"], ["3", "DEF"],
    ["4", "GHI"], ["5", "JKL"], ["6", "MNO"],
    ["7", "PQRS"], ["8", "TUV"], ["9", "WXYZ"],
    ["*", ""], ["0", "+"], ["#", ""],
];

export class DotbdVoipKeypad extends Component {
    static template = "dotbd_voip.Keypad";
    props = useProps({
        onDigit: t.function().optional(),
        onCall: t.function().optional(),
        showInput: t.boolean().optional(true),
        initialValue: t.string().optional(""),
        callLabel: t.string().optional(),
        onInputChange: t.function().optional(),
        countries: t.array().optional(),
        defaultCountry: t.string().optional(),
    });
    input = signal.ref();

    setup() {
        this.keys = KEYS;
        this.defaultCallLabel = _t("Call");
        this.state = proxy({ value: this.props.initialValue, picking: false, countrySearch: "" });
    }

    get country() {
        const countries = this.props.countries || [];
        return detectCountry(this.state.value, countries, this.props.defaultCountry)
            || countries.find((c) => c.code === this.props.defaultCountry) || null;
    }

    get countryList() {
        const q = this.state.countrySearch.trim().toLowerCase();
        const all = this.props.countries || [];
        return (q ? all.filter((c) => c.name.toLowerCase().includes(q) || c.dial.startsWith(q.replace("+", ""))) : all)
            .slice(0, 60);
    }

    pickCountry(country) {
        this.state.value = withCountryCode(this.state.value, country, this.props.countries);
        this.state.picking = false;
        this.state.countrySearch = "";
        this._changed();
        this.input()?.focus();
    }

    _changed() {
        this.props.onInputChange?.(this.state.value);
    }

    press(digit) {
        this.state.value += digit;
        this._changed();
        this.props.onDigit?.(digit);
        this.input()?.focus();
    }

    backspace() {
        this.state.value = this.state.value.slice(0, -1);
        this._changed();
    }

    onKeydown(ev) {
        if (ev.key === "Enter" && this.props.onCall && this.state.value) {
            this.props.onCall(this.state.value);
        }
    }

    onInput(ev) {
        const previous = this.state.value;
        this.state.value = ev.target.value;
        this._changed();
        // Typed DTMF digits must reach the call too, not only clicked ones.
        if (this.props.onDigit && this.state.value.length > previous.length) {
            for (const digit of this.state.value.slice(previous.length)) {
                if (/[0-9*#]/.test(digit)) {
                    this.props.onDigit(digit);
                }
            }
        }
    }

    call() {
        if (this.state.value) {
            this.props.onCall?.(this.state.value);
        }
    }
}
