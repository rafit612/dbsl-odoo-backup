<!-- source: https://docs.vapi.ai/server-url/server-authentication.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Server authentication

> Authenticate Vapi webhooks to your server with custom credentials referenced by credentialId, reusing them across assistants, phone numbers, and tools.

When configuring webhooks for your assistant, you can authenticate your server endpoints by creating **Custom Credentials** and referencing them using a `credentialId`. This approach provides better security, reusability, and centralized management of your authentication credentials.

## Overview

Vapi now uses a **credential-based authentication system** where you:

1. **Create Custom Credentials** through the dashboard
2. **Reference credentials by ID** in your server configurations
3. **Reuse credentials** across multiple assistants, phone numbers, and tools

This replaces the previous inline authentication approach and provides better security and management capabilities.

## Quick start

#### Open Server Configuration

Open the [Dashboard](https://dashboard.vapi.ai/settings/integrations). Select **Integrations**, then select the **Server Configuration** integration.

#### Add a Custom Credential

Select **Add Custom Credential**. Choose **Bearer Token** from **Authentication Type**, then configure:

* **Credential Name**: Enter a descriptive name, such as `Production API Auth`
* **Token**: Enter your API token
* **Header Name**: Keep `Authorization` or enter the header required by your server
* **Include Bearer Prefix**: Keep this enabled when your server expects the `Bearer` prefix

Select **Save**.

#### Use the credential in your assistant

Reference the credential when configuring server webhooks:

```json
{
  "name": "Support Assistant",
  "server": {
    "url": "https://api.yourcompany.com/webhook",
    "credentialId": "cred_abc123"
  },
  "model": {
    "provider": "openai",
    "model": "gpt-4"
  }
}
```

#### Test your webhook

Make a test call - Vapi will now authenticate requests to your webhook using the configured credential.

> **Warning**
>
> Vapi attaches your org's credential only when the server URL also comes from your org configuration: a saved assistant, phone number, tool, or **Server Configuration**. When the server URL comes from the API request itself, Vapi sends the webhook **without** that credential. See [When credentials are not attached](#when-credentials-are-not-attached).

## Creating Custom Credentials

### Dashboard Management

Custom Credentials are managed through the Vapi dashboard. Navigate to your organization settings to create and manage authentication credentials.

![](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/8e1dea3ce65da755d20410e4019690c6960cabe9f00c1a451baf24cd4881c433/static/images/server-url/authentication/custom-credentials-dashboard.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T053809Z&X-Amz-Expires=604800&X-Amz-Signature=c4efe31e900f491ec01bd74dcaea6589d388643ef3bf3f58b1ee86ced691d55e&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

You can create different types of authentication credentials:

* **Bearer Token**: Simple token-based authentication
* **OAuth 2.0**: OAuth 2.0 client credentials flow
* **HMAC**: HMAC signature-based authentication

## Authentication Types

### Bearer Token Authentication

The most common authentication method using a bearer token in the Authorization header.

#### Create Bearer Token Credential

In the dashboard, select "Bearer Token" as the authentication type and configure:

* **Credential Name**: A descriptive name for the credential
* **Token**: Your API token or secret
* **Header Name**: The header to send the token in (default: `Authorization`)
* **Include Bearer Prefix**: Whether to prefix the token with "Bearer "

#### Use credential in server configuration

Reference the credential by its ID in your server configuration:

```json
{
  "server": {
    "url": "https://your-server.com/webhook",
    "credentialId": "cred_abc123"
  }
}
```

![](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/05626f3209cf8a01afb3aebea037ab152829a1518414507c60f9638457cab91d/static/images/server-url/authentication/bearer-token-credential.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T053809Z&X-Amz-Expires=604800&X-Amz-Signature=337abdf2a926ed777354e4b7e17a11c0be54ce91406e169cc8103814755f9df7&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

#### Standard Authorization Header

The most common Bearer Token configuration uses the standard `Authorization` header with the Bearer prefix:

#### Create standard Bearer Token credential

Configure a Bearer Token credential with:

* **Header Name**: `Authorization` (default)
* **Include Bearer Prefix**: Enabled (toggle on)
* **Token**: Your API token or secret key

#### Use in server configuration

Reference this credential in your server setup - Vapi will send your token as `Authorization: Bearer your-token`.

```json
{
  "server": {
    "url": "https://api.example.com/webhook",
    "credentialId": "cred_bearer_standard_123"
  }
}
```

#### Handle authentication in your server

Your server will receive the standard Authorization header:

```http
POST /webhook HTTP/1.1
Host: api.example.com
Authorization: Bearer your-api-token-here
Content-Type: application/json
```

This is the recommended approach for modern API authentication and works with most authentication frameworks and libraries.

#### Legacy X-Vapi-Secret Support

For backward compatibility with existing implementations, you can configure a Bearer Token credential to use the `X-Vapi-Secret` header (matching the previous inline `secret` field behavior):

#### Create X-Vapi-Secret credential

Configure a Bearer Token credential with:

* **Header Name**: `X-Vapi-Secret` (instead of `Authorization`)
* **Include Bearer Prefix**: Disabled (toggle off)
* **Token**: Your secret token value

#### Use in server configuration

Reference this credential in your server setup - Vapi will send your token in the `X-Vapi-Secret` header exactly like the previous inline behavior.

![](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/7699b8a386213d8fb7997fd9f697c457f5e436c027787cc33498635c7ae7fd04/static/images/server-url/authentication/x-vapi-secret-credential.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T053809Z&X-Amz-Expires=604800&X-Amz-Signature=76fe7bfb30a4ca14336976bf026adbcbfb917e0ba5eff1465400d921d64d5cb2&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

### OAuth 2.0 Authentication

For OAuth 2.0 protected endpoints, configure client credentials flow with automatic token refresh.

#### Create OAuth 2.0 Credential

Select "OAuth 2.0" as the authentication type and configure:

* **Credential Name**: A descriptive name for the credential
* **Token URL**: Your OAuth token endpoint
* **Client ID**: OAuth client identifier
* **Client Secret**: OAuth client secret
* **Scope**: Optional scopes to request

#### Reference in server configuration

Use the credential ID in your server setup:

```json
{
  "server": {
    "url": "https://your-server.com/webhook", 
    "credentialId": "cred_oauth_xyz789"
  }
}
```

![](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/24419853a6abb311d0787417233dd6d9e33566ad0d10c0e462d7b65ba74d0c1b/static/images/server-url/authentication/oauth2-credential.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T053809Z&X-Amz-Expires=604800&X-Amz-Signature=adc1f27e34f72c049d6d8b8193776facb2d4cff077f2c1cce28978ea27c6b47b&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

#### OAuth 2.0 Flow

1. Vapi makes a token request to your OAuth endpoint with client credentials
2. Your server validates the credentials and returns an access token
3. Vapi includes the access token in the Authorization header for webhook requests
4. When tokens expire, Vapi automatically requests new ones

#### Token Response Format

Your OAuth server should return:

```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "Bearer", 
  "expires_in": 3600
}
```

### HMAC Authentication

For maximum security, use HMAC signature-based authentication to verify request integrity.

#### Create HMAC Credential

Select "HMAC" as the authentication type and configure:

* **Credential Name**: A descriptive name for the credential
* **Secret Key**: Your HMAC secret key
* **Algorithm**: Hash algorithm (SHA256, SHA1, etc.)
* **Signature Header**: Header name for the signature (e.g., `x-signature`)
* **Timestamp Header**: Optional timestamp header for replay protection
* **Payload Format**: How to format the payload for signing

#### Use credential in server configuration

Reference the HMAC credential:

```json
{
  "server": {
    "url": "https://your-server.com/webhook",
    "credentialId": "cred_hmac_456"
  }
}
```

![](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/40c7be5ecfc47df7bc2de2479f20ac56ab27b657652e423578b429d412bafd3c/static/images/server-url/authentication/hmac-credential.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T053809Z&X-Amz-Expires=604800&X-Amz-Signature=6f2b0c5156bb3e8d6d17609b71b558338fe2665f5cd08d8050f71b5ecf5ff040&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

## Using Credentials

### In Assistant Configuration

Reference credentials in your assistant's server configuration:

**`Assistant server configuration`**

```json title="Assistant server configuration"
{
  "server": {
    "url": "https://api.example.com/webhook",
    "credentialId": "cred_bearer_auth_123"
  }
}
```

**`TypeScript SDK`**

```typescript title="TypeScript SDK" 
import { VapiClient } from "@vapi-ai/server-sdk";

const client = new VapiClient({ token: process.env.VAPI_API_KEY });

const assistant = await client.assistants.create({
  server: {
    url: "https://api.example.com/webhook",
    credentialId: "cred_bearer_auth_123"
  },
  // ... other assistant config
});
```

**`Python SDK`**

```python title="Python SDK"
from vapi import Vapi

client = Vapi(token=os.getenv("VAPI_API_KEY"))

assistant = client.assistants.create(
    server={
        "url": "https://api.example.com/webhook",
        "credentialId": "cred_bearer_auth_123"
    }
    # ... other assistant config
)
```

![](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/e97dc431275fd68260ae44ffd7dc93dfadd4049598a668b6bc12eaa0326bd2bb/static/images/server-url/authentication/credential-selection-assistant-server.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T053809Z&X-Amz-Expires=604800&X-Amz-Signature=6fb74a02ed83acffbf382319aa3a1644ef940147575d07854afc8efd11e764a1&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

### In Phone Number Configuration

Assign credentials to phone numbers for incoming call authentication:

**`Phone number server configuration`**

```json title="Phone number server configuration"
{
  "phoneNumber": "+1234567890",
  "server": {
    "url": "https://api.example.com/calls",
    "credentialId": "cred_oauth_456"
  }
}
```

**`TypeScript SDK`**

```typescript title="TypeScript SDK"
const phoneNumber = await client.phoneNumbers.create({
  phoneNumber: "+1234567890",
  server: {
    url: "https://api.example.com/calls", 
    credentialId: "cred_oauth_456"
  }
});
```

![](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/5cf812ed63a112af278265ae67659780961c6eb533b48bcafb9250d171d95833/static/images/server-url/authentication/credential-selection-phone-number-server.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T053809Z&X-Amz-Expires=604800&X-Amz-Signature=5cf49794a4b5b6142d0f448b180183e71a8b1277e14f66eff32fa9292479da51&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

### In Tool Configuration

Secure your Function tool endpoints with credentials:

**`Function tool configuration`**

```json title="Function tool configuration"
{
  "type": "function",
  "function": {
    "name": "get_weather",
    "description": "Get current weather",
    "parameters": {
      "type": "object",
      "properties": {
        "location": { "type": "string" }
      }
    }
  },
  "server": {
    "url": "https://api.example.com/weather",
    "credentialId": "cred_hmac_789"
  }
}
```

**`TypeScript SDK`**

```typescript title="TypeScript SDK"
const tool = await client.tools.create({
  type: "function",
  function: {
    name: "get_weather",
    description: "Get current weather", 
    parameters: {
      type: "object",
      properties: {
        location: { type: "string" }
      }
    }
  },
  server: {
    url: "https://api.example.com/weather",
    credentialId: "cred_hmac_789" 
  }
});
```

### When credentials are not attached

Vapi attaches your org's credential only to webhook server URLs **in your org configuration**. When the server URL comes from the API request itself, Vapi sends the webhook without your org credential: no `credentialId` lookup, no `X-Vapi-Secret` header, no `Authorization` header.

This applies when the server URL in the API request comes from:

* a transient `assistant` passed inline to `POST /call`, `POST /chat`, or `POST /session`
* `assistantOverrides` on a call, chat, or session

It does **not** apply to a saved assistant, phone number, tool, or your org's **Server Configuration**. Those keep their credentials.

> **Note**
>
> These rules apply to organizations created on or after 2026-09-23 (UTC). Vapi is rolling the change out in phases to limit disruption to organizations created before that date. Until the rollout reaches your organization, Vapi still includes your credential with server URLs supplied in the request.

> **Warning**
>
> If you supply the server URL in your API request, your endpoint must authenticate the request itself. Either include the credential in the request's `server.headers` field, or configure the URL on a saved resource so Vapi can attach your org credential.

For webhooks sent to a server URL supplied in the API request, Vapi also strips credential fields from the payload. Any `apiKey`, `secret`, `password`, `authToken`, or similar field on the embedded `assistant`, `session`, or `chat` object arrives as the string `"[REDACTED]"` rather than its real value. The rest of the payload is unchanged.

#### Confirming a withheld send in your logs

When Vapi withholds credentials, it also writes an entry to the call's webhook logs:

```text
Assistant credentials withheld from <messageType>: this server url came from an
assistant this request supplied, not from your org configuration
```

The entry is written **once per message type, not once per send**. Vapi suppresses it for high-volume message types: `model-output`, `speech-update`, `status-update`, `transcript`, `transcript[transcriptType="final"]`, `voice-input`, and `voice-request`.

> **Warning**
>
> A missing log entry on a suppressed type does **not** mean credentials were sent. Credential withholding always happens on this path; only the log entry is suppressed. Check `end-of-call-report`, `call.artifact.upload`, or the session and chat webhooks. At least one of these is logged on every affected call.

## Credential Management

### Dashboard Features

The Custom Credentials dashboard provides:

* **Credential Creation**: Create new authentication credentials
* **Credential Editing**: Modify existing credential configurations
* **Credential Deletion**: Remove unused credentials
* **Usage Tracking**: See where credentials are being used

![](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/840d3acf5cd3b6f707c7398750d812d21a1fe843b3a23691290688278c96a1ed/static/images/server-url/authentication/credential-selection.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T053809Z&X-Amz-Expires=604800&X-Amz-Signature=3a7eaaa00e709ff364997555713914fb007a966459a20dc953e85ab9f6c124a8&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

### Best Practices

> **Tip**
>
> **Credential Naming**: Use descriptive names like "Production API Key" or "Staging OAuth" to easily identify credentials.

> **Tip**
>
> **Credential Rotation**: Regularly rotate credentials for enhanced security. Update the credential in the dashboard without changing your configurations.

> **Warning**
>
> **Credential Security**: Store credential secrets securely. Once created, secrets are encrypted and cannot be viewed in the dashboard.

### Migration from Inline Authentication

If you're currently using inline authentication, migrate to the credential system:

#### Create equivalent credentials

For each inline authentication configuration, create a matching Custom Credential in the dashboard:

* **For `secret` field**: Create a Bearer Token credential with header `X-Vapi-Secret` and no Bearer prefix (see [Legacy X-Vapi-Secret Support](#legacy-x-vapi-secret-support))
* **For `headers` field**: Create a Bearer Token credential with the appropriate header name
* **For OAuth configurations**: Create an OAuth 2.0 credential

#### Update configurations

Replace inline authentication with `credentialId` references:

**Before (inline secret):**

```json
{
  "server": {
    "url": "https://api.example.com/webhook",
    "secret": "your-secret-token"
  }
}
```

**After (credential reference):**

```json
{
  "server": {
    "url": "https://api.example.com/webhook", 
    "credentialId": "cred_x_vapi_secret_123"
  }
}
```

Your server will continue receiving the same `X-Vapi-Secret` header with identical behavior.

#### Test and deploy

Verify that your webhooks continue working with the new credential system. The authentication behavior should be identical to your previous inline configuration.

## Common Use Cases

### Single Credential for Multiple Resources

Reuse the same credential across different components:

**`Shared Credential Usage`**

```json title="Shared Credential Usage"
{
  "assistant": {
    "server": {
      "url": "https://api.yourcompany.com/assistant-webhook",
      "credentialId": "cred_production_api_123"
    }
  },
  "phoneNumber": {
    "server": {
      "url": "https://api.yourcompany.com/call-webhook", 
      "credentialId": "cred_production_api_123"
    }
  },
  "tools": [
    {
      "type": "function",
      "function": {
        "name": "get_user_info"
      },
      "server": {
        "url": "https://api.yourcompany.com/user-info",
        "credentialId": "cred_production_api_123"
      }
    }
  ]
}
```

### Environment-Specific Credentials

Use different credentials for staging and production:

**`Staging Environment`**

```json title="Staging Environment"
{
  "server": {
    "url": "https://staging-api.yourcompany.com/webhook",
    "credentialId": "cred_staging_api_456"
  }
}
```

**`Production Environment`**

```json title="Production Environment" 
{
  "server": {
    "url": "https://api.yourcompany.com/webhook",
    "credentialId": "cred_production_api_123"
  }
}
```

### Service-Specific Credentials

Use different credentials for different services:

**`Multiple Service Credentials`**

```json title="Multiple Service Credentials"
{
  "assistant": {
    "server": {
      "url": "https://auth.yourcompany.com/webhook",
      "credentialId": "cred_auth_service_789"
    }
  },
  "tools": [
    {
      "type": "function", 
      "function": {
        "name": "payment_processing"
      },
      "server": {
        "url": "https://payments.yourcompany.com/process",
        "credentialId": "cred_payment_service_321"
      }
    },
    {
      "type": "function",
      "function": {
        "name": "user_management"
      },
      "server": {
        "url": "https://users.yourcompany.com/manage", 
        "credentialId": "cred_user_service_654"
      }
    }
  ]
}
```

## Next steps

Now that you have authentication configured:

* **[Setting server URLs](./setting-server-urls):** Learn where server URLs can be configured
* **[Server events](./events):** Understand what webhook events Vapi sends
* **[Local development](./developing-locally):** Set up local webhook testing
