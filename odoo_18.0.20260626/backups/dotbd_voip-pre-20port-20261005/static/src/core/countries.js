/**
 * Country of a phone number from its international dialing code, using the
 * list Odoo sends ({ code, name, dial, flag }). National numbers (no + or
 * 00) are taken to be in the company's country.
 */
export function detectCountry(number, countries, defaultCode) {
    const byCode = (code) => countries.find((country) => country.code === code) || null;
    const clean = (number || "").replace(/[^0-9+]/g, "");
    let digits;
    if (clean.startsWith("+")) {
        digits = clean.slice(1);
    } else if (clean.startsWith("00")) {
        digits = clean.slice(2);
    } else {
        // Short numbers are internal extensions (600, 1001): no country.
        return clean.length >= 7 ? byCode(defaultCode) : null;
    }
    // Longest dialing code first; several countries share "1" or "7", so
    // prefer the company's country when it matches.
    for (let length = 4; length >= 1; length--) {
        const prefix = digits.slice(0, length);
        const matches = countries.filter((country) => country.dial === prefix);
        if (matches.length) {
            return matches.find((country) => country.code === defaultCode) || matches[0];
        }
    }
    return null;
}

/** Put the country's code in front of a number, replacing any code it had. */
export function withCountryCode(number, country, countries) {
    const current = detectCountry(number, countries, null);
    let rest = (number || "").replace(/[^0-9*#]/g, "");
    if ((number || "").trim().match(/^(\+|00)/) && current) {
        rest = rest.replace(/^00/, "").slice(current.dial.length);
    } else {
        rest = rest.replace(/^0+/, ""); // national trunk prefix
    }
    return `+${country.dial}${rest}`;
}
