<!-- source: https://docs.vapi.ai/providers/cloud/cloudflare.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Cloudflare R2

> Store Vapi call recordings in Cloudflare R2 by configuring your R2 credential and bucket in Cloud Providers, uploading recordings when each conversation ends.

Your assistants can be configured to record chat conversations and upload
the recordings to a bucket in Cloudflare R2 when the conversation ends.  You will
need to configure the credential and bucket settings in the "Cloud Providers"
section of the "Provider Credentials" page in the Vapi dashboard.

See these [instructions](https://developers.cloudflare.com/r2/api/s3/tokens/) for generating R2 tokens and access keys.

## Credential Settings

| Setting                  | Description                                                                                                                                                                                                                                                                        |
| ------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Cloudflare Account ID    | Your customer account id for Cloudflare                                                                                                                                                                                                                                            |
| Cloudflare Account Email | The email address associated with the account id                                                                                                                                                                                                                                   |
| Cloudflare API Key/Token | The value of an API Key/Token generated for the account  (Cloudflare uses the terms API Key and API Token interchangeably)                                                                                                                                                         |
| Bucket Name              | The name of the bucket in R2 to upload recordings to                                                                                                                                                                                                                               |
| Bucket URL               | This is required only for buckets with a custom hostname or domain name. Enter the hostname for the bucket. You will need to set up a CORS policy in R2 for the hostname/domain name. See [instructions](https://developers.cloudflare.com/r2/buckets/cors/) for configuring CORS. |
| Bucket Path Prefix       | An optional path prefix for recordings uploaded to the bucket. Supports [LiquidJS Date format](https://liquidjs.com/filters/date.html) templating - for example, `{{ "now" \| date: "%Y/%m/%d" }}` renders as YYYY/MM/DD.                                                          |
| Bucket Access Key ID     | The access key id associated with the API token you generated for R2 (this a string of 32 characters)                                                                                                                                                                              |
| Bucket Secret Access Key | The secret access key associated with the API token you generated for R2 (this is a string of 64 characters)                                                                                                                                                                       |

## Example

![](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/e12b46b22f84cf95778159193f2a4b27e2ccc187a363ef30b7707798524b0653/static/images/credentials/provider/cloud-provider-cloudflare-r2.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095316Z&X-Amz-Expires=604800&X-Amz-Signature=edcaa1d7c395f87fa5911696058939c9e363cf5ca301c71cc37ac8649ff9c9ea&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)
