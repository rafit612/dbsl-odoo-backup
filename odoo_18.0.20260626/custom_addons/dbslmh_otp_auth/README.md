# Secure Mobile & Email OTP 2FA

**Version:** 19.0.1.0.0  
**Category:** Website/Authentication  
**License:** LGPL-3  

## Overview
A comprehensive security solution for Odoo that enables robust Two-Factor Authentication (2FA) via both **SMS** and **Email**. Designed for flexibility and user convenience, this module secures your portal and backend access without compromising the user experience.

---

## 🚀 Key Features

### 🛡️ Dual-Channel Authentication
*   **Smart Delivery**: Automatically detects how the user logged in.
    *   Login via **Mobile Number** → OTP sent via **SMS**.
    *   Login via **Email** → OTP sent via **Email**.
*   **Dual Delivery for Fresh Signups**: For new accounts (created < 2 mins ago), OTP is sent to **BOTH** SMS and Email to ensure immediate access verification.

### 📱 Enhanced Signup Experience
*   **Integrated Phone Field**: Adds a dedicated Mobile/Phone field to the signup form.
*   **Auto-Contact Saving**: Automatically syncs the signup phone number to the user's contact record.
*   **Immediate Verification**: Redirects users strictly to the OTP verification page upon successful signup.

### ⚡ User-Centric Interface
*   **Manual OTP Request**: Users can manually request an OTP via SMS or Email from the verification page if they don't receive it automatically.
*   **60-Second Cooldown**: Built-in protection to prevent spamming OTP requests (visual countdown timer).
*   **Clear Instructions**: Dynamic UI messages tell the user exactly where the code was sent (e.g., "sent via SMS to ...881").

### 🔐 Security & Compliance
*   **Global Enforcement**: Can limit OTP requirement to Portal Users or applied globally.
*   **Rate Limiting**: Prevents abuse of the SMS gateway.
*   **Standard Integration**: Built on top of Odoo's native `auth_totp` and `sms` modules, ensuring compatibility with any SMS gateway (IAP, Mutho SMS, Twilio, etc.).

---

## 🏢 Credits

**Developed by:** Dot BD Solutions Limited  
**Lead Developer:** Rafiur Rahman Rafit  
*Innovating Odoo Solutions*
