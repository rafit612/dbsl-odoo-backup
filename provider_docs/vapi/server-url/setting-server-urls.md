<!-- source: https://docs.vapi.ai/server-url/setting-server-urls.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Setting server URLs

> Set Vapi server URLs at multiple levels to handle call events, and learn how priority decides which URL receives a given event.

![](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/d130f1e334f1c790986f1a438df84a428612ef2718a90a89b977ed0d63839ab0/static/images/server-url/settings-server-urls/server-url-priority.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T094508Z&X-Amz-Expires=604800&X-Amz-Signature=24061e41755168476c413b9e1a849aab76c64168c335c9c4e260f5f1f994040a&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

Server URLs can be set in multiple places in Vapi. Each level has a different priority.

The server URL with the highest priority for a relevant event will be the one that Vapi uses to send the event to.

Server URLs can be set at **4 levels** in Vapi:

* **Account-wide:** you can set a server URL for your broader account
* **Phone Number:** server URLs can be attached to phone numbers themselves
* **Assistant:** assistants can be configured with a server URL
* **Function tool:** Function tools can have their own server URL

## Setting Server URLs

Here's a breakdown of where you can set server URLs in Vapi:

#### Organization

If your server requires authentication, create a [custom credential](/server-url/server-authentication) before configuring the server URL.

#### Open General Settings

Open the [Dashboard](https://dashboard.vapi.ai/settings/organization). Select **General Settings**.

#### Configure the server URL

Enter your endpoint in **Server URL**, then set the request **Timeout**.

#### Choose a credential

Expand **Authorization**, then choose the **Credential** you created. If your server does not require authentication, keep **No authentication** selected.

#### Add HTTP headers

If your server requires additional headers, select **Add Header** under **HTTP Headers**, then enter the required header.

#### Save the server settings

Select **Save**.

![](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/d17cbcb7995923de3e0a7b0b6b5a8a42641a6e7b0a7570970497f34cc16b451d/static/images/server-url/settings-server-urls/org-settings-server-urls.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T094508Z&X-Amz-Expires=604800&X-Amz-Signature=bfbd489aae0d91d0b1085fcf89bf77e4f98ea1e366d3afbae9dd78551966ccc5&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

If no other server URL is set, Vapi will use this one.

#### Phone Number

Phone numbers can have a server URL attached to them in the Dashboard or via the [phone number API](/api-reference/phone-numbers).

#### In the Dashboard

If your server requires authentication, create a [custom credential](/server-url/server-authentication) before configuring the server URL.

#### Select a phone number

Open the [Dashboard](https://dashboard.vapi.ai/phone-numbers). Select **Phone Numbers**, then select the phone number you want to configure.

#### Configure the server URL

Under **Server URL**, enter your endpoint and set the request **Timeout**.

#### Choose a credential

Expand **Authorization**, then choose the **Credential** you created. If your server does not require authentication, keep **No authentication** selected.

#### Add HTTP headers

If your server requires additional headers, select **Add Header** under **HTTP Headers**, then enter the required header.

#### Save the phone number

Select **Save**.

![](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/3c4b49aabe695f1c27e913e6771325048de1df72d36f5ee529044362eaf85b5d/static/images/server-url/settings-server-urls/phone-number-server-url-dashboard.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T094508Z&X-Amz-Expires=604800&X-Amz-Signature=858f455a4f779aa261fd51484f0ec84506a7109bd51fdade5a1b53fba0368084&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

#### Via the API

The server URL for phone numbers can be set **3 ways**:

* **At Time of Creation:** when you [create a free number](/api-reference/phone-numbers/create) through Vapi
* **At Import:** when you [import from Twilio](/api-reference/phone-numbers/import-twilio-number) or create a [Vonage phone number](/api-reference/phone-numbers/create)
* **Via Update:** you can [update a number](/api-reference/phone-numbers/update-phone-number) already in your account

The phone number's server configuration includes both the URL and optional authentication:

* `phoneNumber.server.url`: The webhook endpoint URL
* `phoneNumber.server.credentialId`: Authentication credential ID (optional)

> **Tip**
>
> For secured webhooks, create [Custom Credentials](./server-authentication) and reference them using `credentialId`.

#### Assistant

Assistants themselves can have a server URL attached to them.

There are **2 ways** this can be done:

#### In the Dashboard

If your server requires authentication, create a [custom credential](/server-url/server-authentication) before configuring the server URL.

#### Select an assistant

Open the [Dashboard](https://dashboard.vapi.ai/assistants). Select **Assistants**, then select the assistant you want to configure.

#### Open Webhook Server settings

Select the **Advanced** tab, then locate **Webhook Server**.

#### Configure the server URL

Enter your endpoint in **Server URL**, then set the request **Timeout**.

#### Choose a credential

Under **Authorization**, choose the **Credential** you created. If your server does not require authentication, keep **No authentication** selected.

#### Add HTTP headers

If your server requires additional headers, select **Add Header** under **HTTP Headers**, then enter the required header.

#### Publish the assistant

Select **publish** in the unsaved-changes message to apply the update.

![](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/cbef9fa2107c4710ed0bae1c774d9b6f4aebc489f6656179e06dd5b55de16984/static/images/server-url/settings-server-urls/assistant-server-url-dashboard.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T094508Z&X-Amz-Expires=604800&X-Amz-Signature=4afb58c079a9921d14dec81fcfdfee68fa07554666f6579175d0e2e78df08530&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

#### Via the API

At [assistant creation](/api-reference/assistants/create-assistant) (or via an [update](/api-reference/assistants/update-assistant)) you can set the assistant's server configuration.

The assistant's server configuration includes:

* `assistant.server.url`: The webhook endpoint URL
* `assistant.server.credentialId`: Authentication credential ID (optional)

> **Note**
>
> For secured webhooks, use [Custom Credentials](./server-authentication) with `credentialId` instead of inline authentication.

#### Function tool

The most granular server URL can be set on a Function tool. This can be done either in the Dashboard or via code.

#### In the Dashboard

If your server requires authentication, create a [custom credential](/server-url/server-authentication) before configuring the server URL.

#### Create a Function tool

Open the [Dashboard](https://dashboard.vapi.ai/tools). Select **Tools**, select **Create Tool**, then select **Function tool**.

#### Configure the server URL

Under **Server Settings**, enter your endpoint in **Server URL**, then set the request **Timeout**.

#### Choose a credential

Under **Authorization**, choose the **Credential** you created. If your server does not require authentication, keep **No authentication** selected.

#### Add HTTP headers

If your server requires additional headers, select **Add Header** under **HTTP Headers**, then enter the required header.

#### Save the Function tool

Select the **Saved** control at the top of the tool editor to save the configuration.

![](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/1ee444092a44a6fb1ce6348091dfbb901eb5ab78a6c6cea8a0074fb33db040b9/static/images/server-url/settings-server-urls/function-call-server-url-dashboard.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T094508Z&X-Amz-Expires=604800&X-Amz-Signature=185aa5499a2f9a015a011d5e87d0f323bd9124b3180be00c3a6b19c0693583d9&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

#### Via the API

Function tools can be configured with server endpoints via the [tools API](/api-reference/tools) or within assistant configurations.

The server configuration for Function tools includes:

* `tool.server.url`: The function endpoint URL
* `tool.server.credentialId`: Authentication credential ID (optional)

You can configure server settings for Function tools during [tool creation](/api-reference/tools/create), [assistant creation](/api-reference/assistants/create-assistant), or updates.

> **Tip**
>
> Use [Custom Credentials](./server-authentication) to secure your function endpoints with `credentialId`.

## URL Priority

Events are only sent/assigned to 1 server URL in the priority stack. Here's the order of priority:

1. **Function tool:** if a Function tool has a server URL, the tool request will be sent to that URL
2. **Assistant:** assistant server URLs are the next highest priority
3. **Phone Number:** if a phone number has a server URL, it will be used over the account-wide URL
4. **Account-wide:** Default / "lowest" importance. It will be used if no other server URL is set.

You will most commonly set a server URL on your account, and/or on specific assistants.
