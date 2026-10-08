<!-- source: https://docs.vapi.ai/security-and-privacy/sso.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Single Sign-On (SSO)

> Let your team sign in to Vapi through your identity provider with SAML or OIDC, an enterprise feature supporting Google Workspace, Microsoft Entra ID, and Okta.

> **Note**
>
> SSO is available with an Enterprise plan or the **Premier** Success Package. To discuss adding SSO, [contact our sales team](/billing/pricing-and-success-packages#buy-a-success-package).

## Overview

With SSO, your team signs in to Vapi through your existing identity provider (IdP) instead of separate Vapi credentials, giving IT centralized control over access.

Vapi works with **any IdP** that supports **SAML 2.0** or **OpenID Connect (OIDC)**, including **Google Workspace**, **Microsoft Entra ID** (formerly Azure AD), and **Okta**.

## Setup

Once SSO is enabled for your organization, Vapi provides your IT administrator with a secure link to configure your provider's credentials in the SSO admin panel.

## Access management

Vapi does **not** support SCIM provisioning. When a user signs up, they create their own Vapi account; your IT administrator then invites them into your organization. Permissions are managed within Vapi using **Role-Based Access Control (RBAC)** at the application layer.

## Role-based access control (RBAC)

RBAC controls what each member can do in your organization. You assign a role when you invite a member to your organization.

Three roles are available:

| Role       | Access                                                                                  |
| ---------- | --------------------------------------------------------------------------------------- |
| **Admin**  | Read and write everything                                                               |
| **Editor** | Read and write everything **except** Org Settings, Billing, Members, and API Keys.      |
| **Viewer** | Read-only access to everything **except** Org Settings, Billing, Members, and API Keys. |

Use **Editor** to give developers full build and test access without exposing billing or member management.

## Need help?

To enable SSO or ask about configuration, [contact our sales team](/billing/pricing-and-success-packages#buy-a-success-package). If you already have an Enterprise plan or the Premier Success Package, contact your account team.
